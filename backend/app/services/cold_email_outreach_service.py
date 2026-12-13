"""Native Cold Email Outreach Queue, Rate Limiter, Retry & Unsubscribe Guard.

Enforces:
- Strict HITL rule: background worker ONLY picks up `channel='email'` records in `status='queued'`
  explicitly approved by a human (`approved_by` set).
- Per-tenant daily send cap (`settings.daily_email_limit`, default 20).
- Per-tenant pacing jitter (`settings.email_send_min_delay_seconds`..`max_delay_seconds`, default 120-300s).
- Max 2 retries with exponential backoff on transient errors; permanent errors marked `failed`.
- `ri_suppression` + `HunterLead.do_not_disturb` check + HMAC-SHA256 1-click unsubscribe footer & headers.
"""

import base64
import hashlib
import hmac
import json
import random
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from app.config import settings
from app.core.exceptions import ResourceNotFoundError, TaloxException
from app.core.logging import logger
from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import RiEmailSendLog, RiOutreachItem, RiSuppression
from app.database.supabase import get_session_factory
from app.integrations.email.email_sender import get_email_sender
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

_MAX_RETRIES = 2
_NEXT_ALLOWED_SEND_AT: Dict[str, datetime] = {}


def _utc_day_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _signing_key() -> bytes:
    secret = (settings.app_secret_key or settings.jwt_secret_key or "talox-dev-unsub-key").encode("utf-8")
    return secret


def generate_unsubscribe_token(tenant_id: uuid.UUID, lead_id: Optional[uuid.UUID], email: str) -> str:
    payload = {
        "t": str(tenant_id),
        "l": str(lead_id) if lead_id else "",
        "e": email.strip().lower(),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_signing_key(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_unsubscribe_token(token: str) -> Optional[Dict[str, str]]:
    try:
        parts = (token or "").strip().split(".", 1)
        if len(parts) != 2:
            return None
        b64, sig = parts
        expected = hmac.new(_signing_key(), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if not data.get("t") or not data.get("e"):
            return None
        return data
    except Exception:
        return None


def build_unsubscribe_url(tenant_id: uuid.UUID, lead_id: Optional[uuid.UUID], email: str) -> str:
    token = generate_unsubscribe_token(tenant_id, lead_id, email)
    base = (settings.backend_url or settings.frontend_url or "https://teloxtech.stream").rstrip("/")
    return f"{base}/api/v1/revenue-intelligence/outreach/unsubscribe?token={urllib.parse.quote(token)}"


class ColdEmailOutreachService:
    """Manages HITL Approve & Queue, daily limits, pacing, retries, and 1-click unsubscribe."""

    async def is_suppressed(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        email: str,
        lead_id: Optional[uuid.UUID] = None,
    ) -> bool:
        norm_email = (email or "").strip().lower()
        if not norm_email or "@" not in norm_email:
            return True

        domain = norm_email.split("@", 1)[1]
        sup_stmt = select(RiSuppression.id).where(
            RiSuppression.tenant_id == tenant_id,
            RiSuppression.status == "suppressed",
            or_(
                and_(RiSuppression.channel.in_(["email", "any"]), RiSuppression.value_normalized == norm_email),
                and_(RiSuppression.channel == "domain", RiSuppression.value_normalized == domain),
            ),
        ).limit(1)
        if (await session.execute(sup_stmt)).scalar_one_or_none():
            return True

        if lead_id is not None:
            lead = (
                await session.execute(
                    select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == tenant_id)
                )
            ).scalar_one_or_none()
            if lead and lead.do_not_disturb:
                return True

        return False

    async def count_sent_today(self, session: AsyncSession, tenant_id: uuid.UUID) -> int:
        day_start = _utc_day_start()
        stmt = select(func.count(RiOutreachItem.id)).where(
            RiOutreachItem.tenant_id == tenant_id,
            RiOutreachItem.channel == "email",
            RiOutreachItem.status == "sent",
            RiOutreachItem.sent_at.is_not(None),
            RiOutreachItem.sent_at >= day_start,
        )
        return int((await session.execute(stmt)).scalar() or 0)

    async def get_outreach_stats(self, session: AsyncSession, tenant_id: uuid.UUID) -> Dict[str, Any]:
        sent_today = await self.count_sent_today(session, tenant_id)
        daily_limit = max(1, int(settings.daily_email_limit or 20))
        rows = (
            await session.execute(
                select(RiOutreachItem.status, func.count(RiOutreachItem.id))
                .where(RiOutreachItem.tenant_id == tenant_id, RiOutreachItem.channel == "email")
                .group_by(RiOutreachItem.status)
            )
        ).all()
        counts = {str(st): int(cnt or 0) for st, cnt in rows}
        return {
            "sent_today": sent_today,
            "daily_limit": daily_limit,
            "remaining_today": max(0, daily_limit - sent_today),
            "dry_run": bool(settings.email_dry_run),
            "email_provider": (settings.email_provider or "resend").strip().lower(),
            "from_address": (settings.email_from_address or settings.resend_from_email).strip(),
            "counts_by_status": counts,
        }

    async def approve_and_queue_outreach(
        self,
        session: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        item_ids: Sequence[uuid.UUID],
        actor_id: uuid.UUID,
        scheduled_for: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Explicitly approve and queue human-reviewed email drafts (strictly tenant-scoped)."""
        if not item_ids:
            raise TaloxException("At least one outreach item_id is required.", code="EMPTY_SELECTION", status_code=400)

        items = list(
            (
                await session.execute(
                    select(RiOutreachItem).where(
                        RiOutreachItem.tenant_id == tenant_id,
                        RiOutreachItem.id.in_(list(item_ids)),
                    )
                )
            ).scalars().all()
        )
        if not items:
            raise ResourceNotFoundError("RiOutreachItem", str(item_ids[0]))

        now = datetime.now(timezone.utc)
        queued_ids: List[str] = []
        opted_out_ids: List[str] = []
        skipped_ids: List[str] = []

        for item in items:
            if item.channel != "email" or "@" not in (item.recipient or ""):
                skipped_ids.append(str(item.id))
                continue
            if item.status in ("sent", "sending"):
                skipped_ids.append(str(item.id))
                continue
            if await self.is_suppressed(session, tenant_id, item.recipient, item.lead_id):
                item.status = "opted_out"
                item.error_message = "Recipient is on the suppression / Do-Not-Contact list."
                item.history = [
                    *(item.history or []),
                    {"event": "opted_out_on_queue", "actor_id": str(actor_id), "timestamp": now.isoformat()},
                ]
                opted_out_ids.append(str(item.id))
                continue

            item.status = "queued"
            item.approved_by = actor_id
            item.reviewer_id = actor_id
            item.approved_at = now
            item.reviewed_at = now
            item.scheduled_for = scheduled_for or item.scheduled_for or now
            item.next_retry_at = None
            item.error_message = None
            item.history = [
                *(item.history or []),
                {"event": "approved_and_queued", "actor_id": str(actor_id), "timestamp": now.isoformat()},
            ]
            queued_ids.append(str(item.id))

        await session.commit()
        return {
            "queued_ids": queued_ids,
            "opted_out_ids": opted_out_ids,
            "skipped_ids": skipped_ids,
            "queued_count": len(queued_ids),
        }

    async def recover_stale_sending_items(self, session: AsyncSession, stale_minutes: int = 5) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)
        stale = list(
            (
                await session.execute(
                    select(RiOutreachItem).where(
                        RiOutreachItem.channel == "email",
                        RiOutreachItem.status == "sending",
                        or_(RiOutreachItem.last_attempt_at.is_(None), RiOutreachItem.last_attempt_at < cutoff),
                    )
                )
            ).scalars().all()
        )
        for item in stale:
            item.status = "queued"
            item.error_message = "Recovered from stale sending state after worker restart."
        if stale:
            await session.commit()
        return len(stale)

    async def process_queued_emails(
        self,
        session: Optional[AsyncSession] = None,
        *,
        tenant_id: Optional[uuid.UUID] = None,
        ignore_jitter: bool = False,
        max_tenants_per_tick: int = 10,
    ) -> Dict[str, Any]:
        """Process at most 1 queued email per eligible tenant per tick with daily cap & jitter."""
        if session is None:
            factory = get_session_factory()
            async with factory() as owned_session:
                return await self._process_with_session(
                    owned_session,
                    tenant_id=tenant_id,
                    ignore_jitter=ignore_jitter,
                    max_tenants_per_tick=max_tenants_per_tick,
                )
        return await self._process_with_session(
            session,
            tenant_id=tenant_id,
            ignore_jitter=ignore_jitter,
            max_tenants_per_tick=max_tenants_per_tick,
        )

    async def _process_with_session(
        self,
        session: AsyncSession,
        *,
        tenant_id: Optional[uuid.UUID],
        ignore_jitter: bool,
        max_tenants_per_tick: int,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        recovered = await self.recover_stale_sending_items(session)

        # Strictly select ONLY human-approved queued email records
        stmt = (
            select(RiOutreachItem)
            .where(
                RiOutreachItem.channel == "email",
                RiOutreachItem.status == "queued",
                or_(RiOutreachItem.approved_by.is_not(None), RiOutreachItem.reviewer_id.is_not(None)),
                or_(RiOutreachItem.scheduled_for.is_(None), RiOutreachItem.scheduled_for <= now),
                or_(RiOutreachItem.next_retry_at.is_(None), RiOutreachItem.next_retry_at <= now),
            )
            .order_by(RiOutreachItem.scheduled_for.asc(), RiOutreachItem.created_at.asc())
            .limit(100)
        )
        if tenant_id is not None:
            stmt = stmt.where(RiOutreachItem.tenant_id == tenant_id)

        candidates = list((await session.execute(stmt)).scalars().all())
        processed_tenants: set[str] = set()
        sent_count = 0
        dry_run_count = 0
        failed_count = 0
        opted_out_count = 0
        deferred_count = 0

        daily_limit = max(1, int(settings.daily_email_limit or 20))
        min_delay = max(0, int(settings.email_send_min_delay_seconds or 120))
        max_delay = max(min_delay, int(settings.email_send_max_delay_seconds or 300))

        for item in candidates:
            t_key = str(item.tenant_id)
            if t_key in processed_tenants:
                continue
            if len(processed_tenants) >= max_tenants_per_tick:
                break

            if not ignore_jitter:
                next_allowed = _NEXT_ALLOWED_SEND_AT.get(t_key)
                if next_allowed and now < next_allowed:
                    deferred_count += 1
                    continue

            if await self.count_sent_today(session, item.tenant_id) >= daily_limit:
                deferred_count += 1
                continue

            processed_tenants.add(t_key)

            # Suppression / unsubscribe guard
            if await self.is_suppressed(session, item.tenant_id, item.recipient, item.lead_id):
                item.status = "opted_out"
                item.error_message = "Skipped: recipient opted out or suppressed."
                session.add(
                    RiEmailSendLog(
                        tenant_id=item.tenant_id,
                        outreach_item_id=item.id,
                        lead_id=item.lead_id,
                        recipient=item.recipient,
                        provider=(settings.email_provider or "resend").lower(),
                        dry_run=bool(settings.email_dry_run),
                        attempt_number=item.retry_count + 1,
                        outcome="opted_out",
                        error_message=item.error_message,
                    )
                )
                opted_out_count += 1
                await session.commit()
                continue

            # Claim record for sending
            item.status = "sending"
            item.last_attempt_at = now
            await session.commit()

            unsub_url = build_unsubscribe_url(item.tenant_id, item.lead_id, item.recipient)
            footer = (
                "\n\n---\n"
                f"To opt out of future emails, reply STOP or unsubscribe here: {unsub_url}"
            )
            final_body = item.body if "unsubscribe?token=" in (item.body or "") else f"{item.body}{footer}"
            headers = {
                "List-Unsubscribe": f"<{unsub_url}>",
                "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
            }

            sender = get_email_sender()
            res = await sender.send_email(
                to_email=item.recipient,
                subject=item.subject or "Quick question for your team",
                text_body=final_body,
                headers=headers,
            )

            attempt_num = item.retry_count + 1
            if res.ok:
                item.status = "sent"
                item.sent_at = datetime.now(timezone.utc)
                item.provider_message_id = res.message_id
                item.is_dry_run = res.dry_run
                item.error_message = None
                item.execution_result = {
                    **(item.execution_result or {}),
                    "provider": res.provider,
                    "dry_run": res.dry_run,
                    "provider_message_id": res.message_id,
                }
                item.history = [
                    *(item.history or []),
                    {
                        "event": "dry_run_sent" if res.dry_run else "sent",
                        "provider": res.provider,
                        "message_id": res.message_id,
                        "timestamp": item.sent_at.isoformat(),
                    },
                ]
                session.add(
                    RiEmailSendLog(
                        tenant_id=item.tenant_id,
                        outreach_item_id=item.id,
                        lead_id=item.lead_id,
                        recipient=item.recipient,
                        provider=res.provider,
                        dry_run=res.dry_run,
                        attempt_number=attempt_num,
                        outcome="dry_run" if res.dry_run else "sent",
                        provider_message_id=res.message_id,
                    )
                )
                sent_count += 1
                if res.dry_run:
                    dry_run_count += 1

                if not ignore_jitter and max_delay > 0:
                    jitter_sec = random.randint(min_delay, max_delay)
                    _NEXT_ALLOWED_SEND_AT[t_key] = datetime.now(timezone.utc) + timedelta(seconds=jitter_sec)
            else:
                item.retry_count = attempt_num
                item.error_message = res.error_message
                can_retry = res.transient_error and attempt_num <= _MAX_RETRIES
                if can_retry:
                    backoff_minutes = 2 ** attempt_num
                    item.status = "queued"
                    item.next_retry_at = datetime.now(timezone.utc) + timedelta(minutes=backoff_minutes)
                    outcome = "transient_error"
                else:
                    item.status = "failed"
                    outcome = "permanent_error"
                    failed_count += 1

                item.history = [
                    *(item.history or []),
                    {
                        "event": outcome,
                        "attempt": attempt_num,
                        "error_code": res.error_code,
                        "error": res.error_message,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                ]
                session.add(
                    RiEmailSendLog(
                        tenant_id=item.tenant_id,
                        outreach_item_id=item.id,
                        lead_id=item.lead_id,
                        recipient=item.recipient,
                        provider=res.provider,
                        dry_run=res.dry_run,
                        attempt_number=attempt_num,
                        outcome=outcome,
                        error_code=res.error_code,
                        error_message=res.error_message,
                    )
                )

            await session.commit()

        return {
            "recovered_stale": recovered,
            "sent": sent_count,
            "dry_run_sent": dry_run_count,
            "failed": failed_count,
            "opted_out": opted_out_count,
            "deferred": deferred_count,
        }

    async def handle_unsubscribe(self, session: AsyncSession, token: str) -> Dict[str, Any]:
        data = verify_unsubscribe_token(token)
        if not data:
            raise TaloxException("Invalid or expired unsubscribe link.", code="INVALID_UNSUBSCRIBE_TOKEN", status_code=400)

        tenant_id = uuid.UUID(data["t"])
        email = data["e"].strip().lower()
        lead_id = uuid.UUID(data["l"]) if data.get("l") else None
        now = datetime.now(timezone.utc)

        existing = (
            await session.execute(
                select(RiSuppression).where(
                    RiSuppression.tenant_id == tenant_id,
                    RiSuppression.channel == "email",
                    RiSuppression.value_normalized == email,
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.status = "suppressed"
            existing.reason = "one_click_unsubscribe"
        else:
            session.add(
                RiSuppression(
                    tenant_id=tenant_id,
                    channel="email",
                    value_normalized=email,
                    status="suppressed",
                    reason="one_click_unsubscribe",
                    source="email_unsubscribe_link",
                )
            )

        if lead_id is not None:
            lead = (
                await session.execute(
                    select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == tenant_id)
                )
            ).scalar_one_or_none()
            if lead:
                lead.do_not_disturb = True

        # Cancel any remaining queued/draft items for this email in the same tenant
        pending_items = list(
            (
                await session.execute(
                    select(RiOutreachItem).where(
                        RiOutreachItem.tenant_id == tenant_id,
                        RiOutreachItem.channel == "email",
                        func.lower(RiOutreachItem.recipient) == email,
                        RiOutreachItem.status.in_(["draft", "pending_approval", "approved", "queued", "scheduled"]),
                    )
                )
            ).scalars().all()
        )
        for item in pending_items:
            item.status = "opted_out"
            item.error_message = "Unsubscribed via 1-click link."
            item.history = [
                *(item.history or []),
                {"event": "one_click_unsubscribe", "timestamp": now.isoformat()},
            ]

        await session.commit()
        logger.info("Processed 1-click email unsubscribe", tenant_id=str(tenant_id), cancelled=len(pending_items))
        return {"unsubscribed": True, "email": email, "cancelled_count": len(pending_items)}


cold_email_outreach_service = ColdEmailOutreachService()
