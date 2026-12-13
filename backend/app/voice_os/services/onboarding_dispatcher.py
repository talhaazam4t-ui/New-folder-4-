"""Reliable Redis outbound AI onboarding call dispatcher with anti-spam retry caps."""

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import VoiceOsRedisClient, voice_os_redis
from app.voice_os.core.supabase_client import SupabaseRestClient, get_service_supabase_client
from app.voice_os.services.livekit_service import LiveKitService, livekit_service

logger = logging.getLogger("voice_os.onboarding_dispatcher")
_E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")


class OnboardingDispatcher:
    """Consumes queue:onboarding_calls, enforces consent/retry limits, and dials via LiveKit SIP."""

    QUEUE_KEY = "queue:onboarding_calls"
    PROCESSING_KEY = "queue:onboarding_calls:processing"
    DLQ_KEY = "queue:onboarding_calls:dlq"

    async def _escalate_to_human(
        self,
        *,
        db: SupabaseRestClient,
        rds: VoiceOsRedisClient,
        tenant_id: str,
        session_id: str,
        target_phone_e164: str,
        reason: str,
        livekit_room_name: Optional[str] = None,
        call_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        await db.update(
            "vos_onboarding_sessions",
            {
                "status": "awaiting_review",
                "human_handoff_requested": True,
                "handoff_reason": reason,
            },
            filters={"id": session_id},
        )
        queue_row = await db.insert(
            "vos_human_handoff_queue",
            {
                "tenant_id": tenant_id,
                "onboarding_session_id": session_id,
                "call_id": call_id,
                "request_type": "onboarding_human_call",
                "priority": "urgent",
                "status": "pending",
                "target_phone_e164": target_phone_e164,
                "livekit_room_name": livekit_room_name,
                "context_summary": reason,
            },
        )
        await rds.publish(
            "events:human_handoff",
            {
                "event": "handoff_queued",
                "queue_item_id": queue_row.get("id"),
                "tenant_id": tenant_id,
                "onboarding_session_id": session_id,
                "priority": "urgent",
                "reason": reason,
            },
        )
        return queue_row

    async def process_job(
        self,
        job_payload: Dict[str, Any],
        *,
        service_db: Optional[SupabaseRestClient] = None,
        lk_service: Optional[LiveKitService] = None,
        redis_client: Optional[VoiceOsRedisClient] = None,
        now_utc: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Validate consent & retry limits, allocate DID, create call/room, and trigger SIP dial."""
        db = service_db or get_service_supabase_client()
        lk = lk_service or livekit_service
        rds = redis_client or voice_os_redis
        cfg = get_voice_os_settings()
        current_time = now_utc or datetime.now(timezone.utc)

        session_id = str(job_payload.get("session_id") or "").strip()
        if not session_id:
            return {"dispatched": False, "reason": "missing_session_id"}

        session = await db.select_one("vos_onboarding_sessions", filters={"id": session_id})
        if not session:
            return {"dispatched": False, "reason": "session_not_found"}

        if session.get("requested_mode") != "ai_call":
            return {"dispatched": False, "reason": "not_ai_call_mode"}
        if session.get("status") != "scheduled":
            return {"dispatched": False, "reason": f"invalid_status_{session.get('status')}"}

        tenant_id = str(session["tenant_id"])
        target_phone = str(session.get("target_phone_e164") or "").strip()
        if not _E164_RE.match(target_phone):
            return {"dispatched": False, "reason": "invalid_e164_phone"}

        attempt_count = int(session.get("attempt_count") or 0)
        max_attempts = int(session.get("max_attempts") or 2)
        if attempt_count >= max_attempts:
            await self._escalate_to_human(
                db=db,
                rds=rds,
                tenant_id=tenant_id,
                session_id=session_id,
                target_phone_e164=target_phone,
                reason=f"Exceeded max outbound onboarding attempts ({attempt_count}/{max_attempts})",
            )
            return {"dispatched": False, "reason": "max_attempts_reached", "escalated": True}

        last_attempt_raw = session.get("last_attempt_at")
        if last_attempt_raw:
            last_dt = datetime.fromisoformat(str(last_attempt_raw).replace("Z", "+00:00"))
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            if (current_time - last_dt) < timedelta(seconds=cfg.onboarding_retry_delay_seconds):
                return {"dispatched": False, "reason": "retry_cooldown_active"}

        # Resolve outbound caller DID (Telnyx primary)
        outbound_did_row = await db.select_one(
            "vos_phone_numbers",
            filters={"routing_purpose": "onboarding_outbound", "is_active": "true"},
        )
        caller_did = (
            (outbound_did_row or {}).get("e164_number")
            or cfg.onboarding_outbound_did
            or cfg.telnyx_outbound_caller_id
        )

        room_name = f"onboarding-{tenant_id[:8]}-{session_id[:8]}"
        new_attempts = attempt_count + 1

        await db.update(
            "vos_onboarding_sessions",
            {
                "attempt_count": new_attempts,
                "last_attempt_at": current_time.isoformat(),
                "status": "in_progress",
                "livekit_room_name": room_name,
            },
            filters={"id": session_id},
        )
        await db.update(
            "vos_tenant_configs",
            {"onboarding_status": "ai_calling"},
            filters={"tenant_id": tenant_id},
        )

        call_row = await db.insert(
            "vos_calls",
            {
                "tenant_id": tenant_id,
                "phone_number_id": (outbound_did_row or {}).get("id"),
                "voice_provider": "open_source",
                "direction": "outbound_onboarding",
                "caller_e164": caller_did,
                "callee_e164": target_phone,
                "handled_by": "ai_agent",
                "livekit_room_name": room_name,
                "status": "ringing",
            },
        )

        try:
            if hasattr(lk, "create_room"):
                await lk.create_room(
                    name=room_name,
                    metadata=json.dumps(
                        {
                            "call_type": "outbound_onboarding",
                            "tenant_id": tenant_id,
                            "session_id": session_id,
                            "call_id": call_row.get("id"),
                            "livekit_room_name": room_name,
                            "target_phone_e164": target_phone,
                            "existing_extracted_data": session.get("extracted_data") or {},
                        }
                    ),
                )
            sip_res = await lk.create_sip_participant(
                sip_trunk_id=cfg.telnyx_sip_trunk_id or "telnyx-outbound",
                sip_call_to=target_phone,
                room_name=room_name,
                participant_identity=f"onboarding_client_{tenant_id[:8]}",
                participant_name="Onboarding Client",
                play_ringtone=True,
            )
            await log_vos_audit_event(
                action="vos_onboarding_call_dispatched",
                target_table="vos_onboarding_sessions",
                target_id=session_id,
                tenant_id=tenant_id,
                details={"attempt": new_attempts, "room_name": room_name, "call_id": call_row.get("id")},
                service_db=db,
            )
            return {
                "dispatched": True,
                "session_id": session_id,
                "call_id": call_row.get("id"),
                "room_name": room_name,
                "sip_response": sip_res,
            }
        except Exception as exc:
            logger.warning("SIP dial failed for onboarding session", extra={"session_id": session_id, "error": str(exc)})
            if new_attempts < max_attempts:
                await db.update(
                    "vos_onboarding_sessions",
                    {"status": "scheduled"},
                    filters={"id": session_id},
                )
                return {"dispatched": False, "reason": "sip_dial_failed_retry_later", "error": str(exc)}

            await self._escalate_to_human(
                db=db,
                rds=rds,
                tenant_id=tenant_id,
                session_id=session_id,
                target_phone_e164=target_phone,
                reason=f"SIP dial failed after {new_attempts} attempts: {exc}",
                livekit_room_name=room_name,
                call_id=str(call_row.get("id") or "") or None,
            )
            return {"dispatched": False, "reason": "sip_dial_failed_escalated", "escalated": True}

    async def run_forever(self, poll_timeout: int = 5) -> None:
        """Continuously drain queue:onboarding_calls using atomic Redis BLMOVE."""
        logger.info("Starting Voice OS OnboardingDispatcher worker loop...")
        while True:
            client = await voice_os_redis._get_client()
            if client is None:
                await asyncio.sleep(poll_timeout)
                continue
            raw_job = None
            try:
                raw_job = await client.blmove(
                    self.QUEUE_KEY,
                    self.PROCESSING_KEY,
                    timeout=poll_timeout,
                    src="LEFT",
                    dest="RIGHT",
                )
                if not raw_job:
                    continue
                payload = json.loads(raw_job)
                await self.process_job(payload)
                await client.lrem(self.PROCESSING_KEY, 1, raw_job)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("OnboardingDispatcher job error", extra={"error": str(exc)})
                if raw_job:
                    await client.lrem(self.PROCESSING_KEY, 1, raw_job)
                    await client.rpush(self.DLQ_KEY, raw_job)
                await asyncio.sleep(2)


onboarding_dispatcher = OnboardingDispatcher()

if __name__ == "__main__":
    asyncio.run(onboarding_dispatcher.run_forever())
