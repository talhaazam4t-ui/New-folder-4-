"""Unit tests for Phase 5 timezone scheduler, retry backoff, safety blocks, and HITL drafts."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.voice_os.services.outbound_scheduler import (  # noqa: E402
    evaluate_dispatch_guard,
    is_within_local_calling_window,
    next_retry_slot_utc,
    opener_variant_for_attempt,
)
from app.voice_os.services.post_call_workflow import (  # noqa: E402
    build_post_call_drafts,
    run_post_call_hitl_hook,
)


def test_timezone_window_and_retry_backoff() -> None:
    # 15:00 UTC = 10:00 AM EST (Wednesday) -> inside 09:00-18:00
    in_hours = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
    assert is_within_local_calling_window(in_hours, "America/New_York") is True

    # 07:00 UTC = 02:00 AM EST -> outside 09:00-18:00
    off_hours = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
    assert is_within_local_calling_window(off_hours, "America/New_York") is False

    slot2 = next_retry_slot_utc(in_hours, attempt_number=2, lead_timezone="America/New_York", max_attempts=5)
    assert slot2 is not None and slot2 > in_hours
    assert next_retry_slot_utc(in_hours, attempt_number=6, max_attempts=5) is None
    assert opener_variant_for_attempt(1) != opener_variant_for_attempt(2)


def test_dnc_cap_pause_and_dry_run_blocking() -> None:
    in_hours = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
    assert evaluate_dispatch_guard(
        phone="+15125550199", dnc_phones=set(), calls_today=0, daily_call_cap=50,
        campaigns_paused=False, attempt_number=1, now_utc=in_hours, dry_run=True
    ).reason == "blocked_dry_run"

    assert evaluate_dispatch_guard(
        phone="+15125550199", dnc_phones={"+15125550199"}, calls_today=0, daily_call_cap=50,
        campaigns_paused=False, attempt_number=1, now_utc=in_hours, dry_run=False
    ).reason == "blocked_dnc"

    assert evaluate_dispatch_guard(
        phone="+15125550199", dnc_phones=set(), calls_today=50, daily_call_cap=50,
        campaigns_paused=False, attempt_number=1, now_utc=in_hours, dry_run=False
    ).reason == "blocked_daily_cap"

    assert evaluate_dispatch_guard(
        phone="+15125550199", dnc_phones=set(), calls_today=0, daily_call_cap=50,
        campaigns_paused=True, attempt_number=1, now_utc=in_hours, dry_run=False
    ).reason == "blocked_campaigns_paused"

    assert evaluate_dispatch_guard(
        phone="+15125550199", dnc_phones=set(), calls_today=0, daily_call_cap=50,
        campaigns_paused=False, attempt_number=1, now_utc=in_hours, dry_run=False
    ).allowed is True


@pytest.mark.asyncio
async def test_hitl_draft_creation_never_auto_sends() -> None:
    drafts = build_post_call_drafts(
        tenant_id="t1",
        call_id="c1",
        disposition="booked",
        lead_business_name="Apex HVAC",
        recipient_email="owner@apexhvac.com",
        recipient_phone="+15125550199",
        preferred_slot="Tomorrow 10:30 AM",
    )
    assert len(drafts) == 2
    assert all(d["status"] == "pending_approval" for d in drafts)

    res = await run_post_call_hitl_hook(
        tenant_id="t1",
        call_id="c1",
        disposition="booked",
        lead_business_name="Apex HVAC",
        recipient_email="owner@apexhvac.com",
        recipient_phone="+15125550199",
        meeting_start_utc=datetime(2026, 12, 17, 15, 30, tzinfo=timezone.utc),
        dry_run=True,
    )
    assert res["dry_run"] is True
    assert res["draft_statuses"] == ["pending_approval", "pending_approval"]
    assert res["telegram_sent"] is False
    assert len(res["reminders"]) == 2
    assert all(r["status"] == "simulated_dry_run" for r in res["reminders"])
