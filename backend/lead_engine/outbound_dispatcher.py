"""Human-Approved Enterprise Outbound AI Dialing Dispatcher with DNC, Window & Cap Enforcement."""

import asyncio
import json
import logging
import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import VoiceOsRedisClient, voice_os_redis
from app.voice_os.core.supabase_client import SupabaseRestClient, get_service_supabase_client
from app.voice_os.services.livekit_service import LiveKitService, livekit_service

logger = logging.getLogger("voice_os.outbound_dispatcher")
SEMAPHORE_KEY = "vos:outbound:active_calls"


def _parse_hhmmss(raw: str, default_t: time) -> time:
    try:
        parts = [int(p) for p in str(raw).split(":")]
        return time(parts[0], parts[1], parts[2] if len(parts) > 2 else 0)
    except Exception:
        return default_t


class OutboundDispatcher:
    """Dispatches outbound AI lead calls ONLY for human-approved campaigns and approved leads."""

    async def _is_on_dnc(self, db: SupabaseRestClient, tenant_id: str, phone_e164: str) -> bool:
        try:
            res = await db.rpc("vos_is_phone_on_dnc", {"p_tenant_id": tenant_id, "p_phone_e164": phone_e164})
            if isinstance(res, bool):
                return res
        except Exception:
            pass
        rows = await db.select("vos_dnc_registry", filters={"phone_e164": phone_e164}, limit=20)
        return any(r.get("tenant_id") in (None, tenant_id) for r in rows)

    async def _acquire_semaphore(self, rds: VoiceOsRedisClient, max_concurrent: int) -> bool:
        client = await rds._get_client()
        if client is None:
            return True
        current = await client.incr(SEMAPHORE_KEY)
        if current == 1:
            await client.expire(SEMAPHORE_KEY, 900)
        if int(current) > max_concurrent:
            await client.decr(SEMAPHORE_KEY)
            return False
        return True

    async def _release_semaphore(self, rds: VoiceOsRedisClient) -> None:
        client = await rds._get_client()
        if client is not None:
            val = await client.decr(SEMAPHORE_KEY)
            if int(val) < 0:
                await client.set(SEMAPHORE_KEY, 0)

    async def run_once(
        self,
        *,
        service_db: Optional[SupabaseRestClient] = None,
        lk_service: Optional[LiveKitService] = None,
        redis_client: Optional[VoiceOsRedisClient] = None,
        now_utc: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Evaluate running approved campaigns and dispatch up to cap/concurrency limits."""
        db = service_db or get_service_supabase_client()
        lk = lk_service or livekit_service
        rds = redis_client or voice_os_redis
        cfg = get_voice_os_settings()
        current_utc = now_utc or datetime.now(timezone.utc)

        running_campaigns = await db.select(
            "vos_outreach_campaigns",
            filters={"status": "running"},
            limit=50,
        )
        results: List[Dict[str, Any]] = []

        for camp in running_campaigns:
            camp_id = str(camp["id"])
            tenant_id = str(camp["tenant_id"])

            # Mandatory human approval gate
            if not camp.get("approved_by_user_id") or not camp.get("approved_at"):
                results.append({"campaign_id": camp_id, "skipped": "missing_human_approval"})
                continue

            tenant_cfg = await db.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
            if (
                not tenant_cfg
                or tenant_cfg.get("status") != "active"
                or not bool(tenant_cfg.get("lead_gen_enabled"))
            ):
                results.append({"campaign_id": camp_id, "skipped": "tenant_ineligible"})
                continue

            if int(tenant_cfg.get("monthly_minute_limit") or 0) > 0 and float(tenant_cfg.get("minutes_used") or 0) >= int(tenant_cfg["monthly_minute_limit"]):
                results.append({"campaign_id": camp_id, "skipped": "monthly_minute_limit_reached"})
                continue

            # Calling window enforcement in campaign timezone
            tz = ZoneInfo(str(camp.get("timezone") or "America/New_York"))
            local_now = current_utc.astimezone(tz)
            win_start = _parse_hhmmss(str(camp.get("calling_window_start", "09:00:00")), time(9, 0))
            win_end = _parse_hhmmss(str(camp.get("calling_window_end", "17:30:00")), time(17, 30))
            if not (win_start <= local_now.time() <= win_end):
                results.append({"campaign_id": camp_id, "skipped": "outside_calling_window"})
                continue

            # Daily call cap rollover check
            local_today = local_now.date().isoformat()
            calls_today = int(camp.get("calls_placed_today") or 0)
            if str(camp.get("calls_placed_date") or "") != local_today:
                calls_today = 0
                await db.update(
                    "vos_outreach_campaigns",
                    {"calls_placed_today": 0, "calls_placed_date": local_today},
                    filters={"id": camp_id, "tenant_id": tenant_id},
                )
            if calls_today >= int(camp.get("daily_call_cap") or 50):
                results.append({"campaign_id": camp_id, "skipped": "daily_call_cap_reached"})
                continue

            # Fetch explicitly human-approved non-DNC leads for this campaign
            leads = await db.select(
                "vos_leads",
                filters={"tenant_id": tenant_id, "campaign_id": camp_id, "status": "approved_for_call"},
                limit=50,
            )
            max_attempts = int(camp.get("max_attempts_per_lead") or 2)
            cooldown_hours = int(camp.get("cooldown_hours_between_attempts") or 24)

            eligible_lead: Optional[Dict[str, Any]] = None
            for cand in leads:
                if bool(cand.get("dnc_flag")) or not cand.get("phone_e164"):
                    continue
                if int(cand.get("attempt_count") or 0) >= max_attempts:
                    continue
                next_at = cand.get("next_eligible_call_at")
                if next_at:
                    next_dt = datetime.fromisoformat(str(next_at).replace("Z", "+00:00"))
                    if next_dt.tzinfo is None:
                        next_dt = next_dt.replace(tzinfo=timezone.utc)
                    if next_dt > current_utc:
                        continue
                if await self._is_on_dnc(db, tenant_id, str(cand["phone_e164"])):
                    await db.update(
                        "vos_leads",
                        {"dnc_flag": True, "status": "do_not_call", "call_outcome": "dnc"},
                        filters={"id": str(cand["id"]), "tenant_id": tenant_id},
                    )
                    continue
                eligible_lead = cand
                break

            if not eligible_lead:
                results.append({"campaign_id": camp_id, "skipped": "no_eligible_approved_leads"})
                continue

            if not await self._acquire_semaphore(rds, cfg.max_concurrent_outbound_calls):
                results.append({"campaign_id": camp_id, "skipped": "concurrency_cap_reached"})
                break

            lead_id = str(eligible_lead["id"])
            room_name = f"lead-{tenant_id[:8]}-{lead_id[:8]}-{uuid.uuid4().hex[:6]}"
            did_row = await db.select_one(
                "vos_phone_numbers",
                filters={"routing_purpose": "lead_outreach", "is_active": "true"},
            )
            caller_did = (did_row or {}).get("e164_number") or cfg.lead_outreach_did or cfg.telnyx_outbound_caller_id

            await db.update(
                "vos_leads",
                {
                    "status": "calling",
                    "attempt_count": int(eligible_lead.get("attempt_count") or 0) + 1,
                    "last_called_at": current_utc.isoformat(),
                },
                filters={"id": lead_id, "tenant_id": tenant_id},
            )
            await db.update(
                "vos_outreach_campaigns",
                {"calls_placed_today": calls_today + 1, "calls_placed_date": local_today},
                filters={"id": camp_id, "tenant_id": tenant_id},
            )
            call_row = await db.insert(
                "vos_calls",
                {
                    "tenant_id": tenant_id,
                    "phone_number_id": (did_row or {}).get("id"),
                    "voice_provider": "open_source",
                    "direction": "outbound_lead",
                    "caller_e164": caller_did,
                    "callee_e164": str(eligible_lead["phone_e164"]),
                    "handled_by": "ai_agent",
                    "livekit_room_name": room_name,
                    "status": "ringing",
                },
            )

            try:
                room_metadata = {
                    "call_type": "outbound_lead",
                    "tenant_id": tenant_id,
                    "campaign_id": camp_id,
                    "lead_id": lead_id,
                    "call_id": str(call_row.get("id") or ""),
                    "livekit_room_name": room_name,
                    "business_name": str(tenant_cfg.get("business_name") or "TeloxTech"),
                    "lead_business_name": str(eligible_lead.get("business_name") or "Prospect"),
                    "lead_category": str(eligible_lead.get("category") or camp.get("niche_keyword") or ""),
                    "lead_city": str(eligible_lead.get("city") or camp.get("location_query") or ""),
                    "lead_phone_e164": str(eligible_lead.get("phone_e164") or ""),
                    "lead_website_summary": str(eligible_lead.get("website_summary") or ""),
                    "lead_notes": str(eligible_lead.get("notes") or ""),
                    "campaign_script_prompt": str(camp.get("script_prompt") or ""),
                    "allow_in_call_payment_link": bool(camp.get("allow_in_call_payment_link", False)),
                    "payment_links_enabled": bool(tenant_cfg.get("payment_links_enabled", False)),
                    "transfer_hot_leads_to_human": bool(camp.get("transfer_hot_leads_to_human", True)),
                }
                if hasattr(lk, "create_room"):
                    await lk.create_room(name=room_name, metadata=json.dumps(room_metadata))
                await lk.create_sip_participant(
                    sip_trunk_id=cfg.telnyx_sip_trunk_id or "telnyx-outbound",
                    sip_call_to=str(eligible_lead["phone_e164"]),
                    room_name=room_name,
                    participant_identity=f"lead_{lead_id[:8]}",
                    participant_name=str(eligible_lead["business_name"]),
                    play_ringtone=True,
                )
                results.append(
                    {
                        "dispatched": True,
                        "campaign_id": camp_id,
                        "lead_id": lead_id,
                        "call_id": call_row.get("id"),
                        "room_name": room_name,
                    }
                )
            except Exception as exc:
                await self._release_semaphore(rds)
                attempts_now = int(eligible_lead.get("attempt_count") or 0) + 1
                await db.update(
                    "vos_leads",
                    {
                        "status": "approved_for_call" if attempts_now < max_attempts else "not_interested",
                        "call_outcome": "no_answer",
                        "next_eligible_call_at": (current_utc + timedelta(hours=cooldown_hours)).isoformat(),
                    },
                    filters={"id": lead_id, "tenant_id": tenant_id},
                )
                results.append({"dispatched": False, "campaign_id": camp_id, "lead_id": lead_id, "error": str(exc)})

        return results

    async def run_forever(self, interval_seconds: int = 15) -> None:
        """Continuously poll approved running campaigns every 15 seconds."""
        while True:
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("OutboundDispatcher cycle error", extra={"error": str(exc)})
            await asyncio.sleep(interval_seconds)


outbound_dispatcher = OutboundDispatcher()
