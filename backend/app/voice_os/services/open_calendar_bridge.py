"""100% Open-Source Calendar & Slot Scheduling Bridge (RFC-5545 .ics + Radicale CalDAV).

Replaces Cal.com completely inside the isolated Voice OS module without altering
existing legacy Cal.com integrations used outside Voice OS.
"""

from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx


def _escape_ics_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def generate_ics_invite(
    *,
    uid: str,
    summary: str,
    start_dt: datetime,
    end_dt: datetime,
    organizer_email: str = "receptionist@teloxtech.stream",
    attendee_name: Optional[str] = None,
    attendee_email: Optional[str] = None,
    description: str = "",
) -> str:
    """Generate a standards-compliant RFC-5545 .ics calendar invite."""
    start_utc = start_dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    end_utc = end_dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stamp_utc = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//TeloxTech Voice OS//OpenCalendar 1.0//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{_escape_ics_text(uid)}",
        f"DTSTAMP:{stamp_utc}",
        f"DTSTART:{start_utc}",
        f"DTEND:{end_utc}",
        f"SUMMARY:{_escape_ics_text(summary)}",
        f"DESCRIPTION:{_escape_ics_text(description)}",
        f"ORGANIZER:mailto:{organizer_email}",
    ]
    if attendee_email:
        cn = _escape_ics_text(attendee_name or attendee_email)
        lines.append(f"ATTENDEE;CN={cn}:mailto:{attendee_email}")
    lines.extend(["STATUS:CONFIRMED", "END:VEVENT", "END:VCALENDAR"])
    return "\r\n".join(lines) + "\r\n"


async def push_event_to_radicale(
    *,
    calendar_url: str,
    ics_uid: str,
    ics_content: str,
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> bool:
    """Upload a .ics event to a self-hosted Radicale CalDAV calendar via HTTP PUT."""
    target_url = f"{calendar_url.rstrip('/')}/{ics_uid}.ics"
    auth = (username, password or "") if username else None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.put(
                target_url,
                content=ics_content.encode("utf-8"),
                headers={"Content-Type": "text/calendar; charset=utf-8"},
                auth=auth,
            )
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False


async def delete_event_from_radicale(
    *,
    calendar_url: str,
    ics_uid: str,
    username: Optional[str] = None,
    password: Optional[str] = None,
) -> bool:
    """Remove an existing .ics event from Radicale CalDAV via HTTP DELETE."""
    target_url = f"{calendar_url.rstrip('/')}/{ics_uid}.ics"
    auth = (username, password or "") if username else None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(target_url, auth=auth)
        return resp.status_code in (200, 202, 204, 404)
    except Exception:
        return False


def compute_open_slots(
    *,
    business_hours: Dict[str, Any],
    timezone_name: str,
    target_date_str: str,
    booked_intervals: List[Tuple[datetime, datetime]],
    slot_minutes: int = 30,
    buffer_minutes: int = 10,
    min_lead_minutes: int = 15,
    now_utc: Optional[datetime] = None,
) -> List[Dict[str, str]]:
    """Compute available booking slots for a calendar date using local timezone business hours."""
    tz = ZoneInfo(timezone_name or "America/New_York")
    target_date = datetime.fromisoformat(target_date_str[:10]).date()
    weekday_key = target_date.strftime("%A").lower()
    day_cfg = business_hours.get(weekday_key) or {}
    if not day_cfg or bool(day_cfg.get("closed")):
        return []

    open_parts = [int(p) for p in str(day_cfg.get("open", "09:00")).split(":")]
    close_parts = [int(p) for p in str(day_cfg.get("close", "17:00")).split(":")]
    window_start = datetime.combine(target_date, time(open_parts[0], open_parts[1]), tzinfo=tz)
    window_end = datetime.combine(target_date, time(close_parts[0], close_parts[1]), tzinfo=tz)
    if window_end <= window_start:
        return []

    reference_now = (now_utc or datetime.now(timezone.utc)).astimezone(tz)
    earliest_allowed = reference_now + timedelta(minutes=min_lead_minutes)

    normalized_booked = [
        (
            b_start.astimezone(tz) - timedelta(minutes=buffer_minutes),
            b_end.astimezone(tz) + timedelta(minutes=buffer_minutes),
        )
        for b_start, b_end in booked_intervals
    ]

    slots: List[Dict[str, str]] = []
    cursor = window_start
    delta_slot = timedelta(minutes=slot_minutes)
    while cursor + delta_slot <= window_end:
        slot_end = cursor + delta_slot
        if cursor >= earliest_allowed:
            overlaps = any(cursor < b_end and slot_end > b_start for b_start, b_end in normalized_booked)
            if not overlaps:
                slots.append(
                    {
                        "start_iso": cursor.isoformat(),
                        "end_iso": slot_end.isoformat(),
                        "display_local": cursor.strftime("%I:%M %p").lstrip("0"),
                    }
                )
        cursor += delta_slot
    return slots
