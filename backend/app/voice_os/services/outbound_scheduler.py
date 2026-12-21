"""Timezone-aware outbound retry scheduler with DNC, daily cap, pause, and DRY_RUN guards."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

PEAK_WINDOWS: tuple[tuple[time, time], ...] = (
    (time(10, 0), time(11, 30)),
    (time(14, 0), time(16, 30)),
)

# Cadence offsets: (days_ahead, local_hour, local_minute, opener_variant)
RETRY_CADENCE: tuple[tuple[int, int, int, str], ...] = (
    (0, 10, 15, "standard_morning"),
    (1, 14, 15, "afternoon_followup"),
    (3, 11, 15, "midday_value_check"),
    (5, 15, 0, "brief_roi_check"),
    (7, 10, 30, "final_courtesy_check"),
)


@dataclass
class DispatchDecision:
    allowed: bool
    reason: str
    next_window_utc: Optional[datetime] = None


def is_within_local_calling_window(
    now_utc: datetime,
    lead_timezone: str = "America/New_York",
    start_hour: int = 9,
    end_hour: int = 18,
) -> bool:
    tz = ZoneInfo(lead_timezone or "America/New_York")
    local_dt = now_utc.astimezone(tz)
    if local_dt.weekday() >= 6:  # Sunday excluded by default
        return False
    return start_hour <= local_dt.hour < end_hour


def is_peak_window(now_utc: datetime, lead_timezone: str = "America/New_York") -> bool:
    tz = ZoneInfo(lead_timezone or "America/New_York")
    local_t = now_utc.astimezone(tz).timetz().replace(tzinfo=None)
    return any(start <= local_t <= end for start, end in PEAK_WINDOWS)


def next_retry_slot_utc(
    base_utc: datetime,
    *,
    attempt_number: int,
    lead_timezone: str = "America/New_York",
    max_attempts: int = 5,
) -> Optional[datetime]:
    """Compute next timezone-aware retry timestamp in UTC using multi-day cadence."""
    if attempt_number > max_attempts or attempt_number < 1:
        return None
    tz = ZoneInfo(lead_timezone or "America/New_York")
    local_now = base_utc.astimezone(tz)
    idx = min(attempt_number - 1, len(RETRY_CADENCE) - 1)
    days_ahead, hr, mn, _variant = RETRY_CADENCE[idx]
    candidate_local = (local_now + timedelta(days=days_ahead)).replace(
        hour=hr, minute=mn, second=0, microsecond=0
    )
    if candidate_local <= local_now:
        candidate_local += timedelta(days=1)
    while candidate_local.weekday() >= 6:
        candidate_local += timedelta(days=1)
    return candidate_local.astimezone(timezone.utc)


def opener_variant_for_attempt(attempt_number: int) -> str:
    idx = max(0, min(attempt_number - 1, len(RETRY_CADENCE) - 1))
    return RETRY_CADENCE[idx][3]


def evaluate_dispatch_guard(
    *,
    phone: str,
    dnc_phones: set[str],
    calls_today: int,
    daily_call_cap: int,
    campaigns_paused: bool,
    attempt_number: int,
    max_attempts: int = 5,
    now_utc: Optional[datetime] = None,
    lead_timezone: str = "America/New_York",
    dry_run: Optional[bool] = None,
) -> DispatchDecision:
    is_dry = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes") if dry_run is None else dry_run
    if is_dry:
        return DispatchDecision(allowed=False, reason="blocked_dry_run")
    if campaigns_paused:
        return DispatchDecision(allowed=False, reason="blocked_campaigns_paused")
    if phone in dnc_phones:
        return DispatchDecision(allowed=False, reason="blocked_dnc")
    if daily_call_cap >= 0 and calls_today >= daily_call_cap:
        return DispatchDecision(allowed=False, reason="blocked_daily_cap")
    if attempt_number > max_attempts:
        return DispatchDecision(allowed=False, reason="blocked_max_attempts")

    current = now_utc or datetime.now(timezone.utc)
    if not is_within_local_calling_window(current, lead_timezone):
        nxt = next_retry_slot_utc(current, attempt_number=attempt_number, lead_timezone=lead_timezone, max_attempts=max_attempts)
        return DispatchDecision(allowed=False, reason="outside_local_hours", next_window_utc=nxt)
    return DispatchDecision(allowed=True, reason="ok")
