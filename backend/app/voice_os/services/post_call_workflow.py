"""Within-60s HITL Post-Call Workflow: Drafts (pending_approval), Cal.com Reminder Stubs & Telegram Cue."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx


def build_post_call_drafts(
    *,
    tenant_id: str,
    call_id: str,
    disposition: str,
    lead_business_name: str,
    recipient_email: Optional[str] = None,
    recipient_phone: Optional[str] = None,
    preferred_slot: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build HITL email/WhatsApp drafts strictly with status='pending_approval' (never auto-sent)."""
    drafts: List[Dict[str, Any]] = []
    biz = (lead_business_name or "there").strip()
    slot_note = f" for {preferred_slot}" if preferred_slot else ""

    if recipient_email and disposition in ("booked", "follow_up", "callback"):
        drafts.append(
            {
                "tenant_id": tenant_id,
                "call_id": call_id,
                "channel": "email",
                "recipient": recipient_email.strip(),
                "subject": f"Quick follow-up for {biz} — TeloxTech AI Receptionist",
                "body": (
                    f"Hi {biz} team,\n\nThanks for speaking with us today{slot_note}. "
                    "Here is a quick recap and our direct WhatsApp line (03238300330) if you'd like to finalize.\n\nBest,\nTeloxTech"
                ),
                "status": "pending_approval",
            }
        )

    if recipient_phone and disposition in ("booked", "follow_up", "callback"):
        drafts.append(
            {
                "tenant_id": tenant_id,
                "call_id": call_id,
                "channel": "whatsapp",
                "recipient": recipient_phone.strip(),
                "subject": None,
                "body": (
                    f"Hi {biz}! Following up from our quick call{slot_note}. "
                    "Reply here anytime to test your live AI Receptionist demo."
                ),
                "status": "pending_approval",
            }
        )
    return drafts


def build_calcom_reminder_stubs(
    *,
    tenant_id: str,
    call_id: str,
    meeting_start_utc: datetime,
    recipient: str,
    dry_run: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """Create 24h and 1h Cal.com meeting reminder job stubs guarded by DRY_RUN."""
    is_dry = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes") if dry_run is None else dry_run
    reminders = []
    for offset_hours, label in ((24, "24h_reminder"), (1, "1h_reminder")):
        send_at = meeting_start_utc - timedelta(hours=offset_hours)
        reminders.append(
            {
                "tenant_id": tenant_id,
                "call_id": call_id,
                "reminder_type": label,
                "recipient": recipient,
                "scheduled_for": send_at.astimezone(timezone.utc).isoformat(),
                "status": "simulated_dry_run" if is_dry else "scheduled",
                "dry_run": is_dry,
            }
        )
    return reminders


async def run_post_call_hitl_hook(
    *,
    tenant_id: str,
    call_id: str,
    disposition: str,
    lead_business_name: str,
    recipient_email: Optional[str] = None,
    recipient_phone: Optional[str] = None,
    preferred_slot: Optional[str] = None,
    meeting_start_utc: Optional[datetime] = None,
    supabase_url: Optional[str] = None,
    service_role_key: Optional[str] = None,
    dry_run: Optional[bool] = None,
) -> Dict[str, Any]:
    """Insert pending_approval drafts, create reminder stubs, and send guarded Telegram cue."""
    is_dry = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes") if dry_run is None else dry_run
    drafts = build_post_call_drafts(
        tenant_id=tenant_id,
        call_id=call_id,
        disposition=disposition,
        lead_business_name=lead_business_name,
        recipient_email=recipient_email,
        recipient_phone=recipient_phone,
        preferred_slot=preferred_slot,
    )
    reminders = (
        build_calcom_reminder_stubs(
            tenant_id=tenant_id,
            call_id=call_id,
            meeting_start_utc=meeting_start_utc,
            recipient=recipient_email or recipient_phone or "",
            dry_run=is_dry,
        )
        if meeting_start_utc is not None
        else []
    )

    sb_url = (supabase_url or os.getenv("SUPABASE_URL") or "").rstrip("/")
    sb_key = service_role_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
    persisted_drafts = 0
    if drafts and sb_url and sb_key and not is_dry:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{sb_url}/rest/v1/post_call_drafts",
                json=drafts,
                headers={
                    "Authorization": f"Bearer {sb_key}",
                    "apikey": sb_key,
                    "Content-Type": "application/json",
                    "Prefer": "return=minimal",
                },
            )
            if resp.status_code in (200, 201, 204):
                persisted_drafts = len(drafts)

    telegram_sent = False
    if not is_dry:
        token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
        if token and chat_id:
            cue = (
                f"[TeloxTech Call {disposition.upper()}] {lead_business_name} (call={call_id}). "
                f"{len(drafts)} draft(s) queued as pending_approval."
            )
            async with httpx.AsyncClient(timeout=8.0) as client:
                t_resp = await client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": cue},
                )
                telegram_sent = t_resp.status_code == 200

    return {
        "dry_run": is_dry,
        "drafts_prepared": len(drafts),
        "drafts_persisted": persisted_drafts,
        "draft_statuses": [d["status"] for d in drafts],
        "reminders": reminders,
        "telegram_sent": telegram_sent,
    }
