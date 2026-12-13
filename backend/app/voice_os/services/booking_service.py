"""100% Open-Source Native Booking Engine (PostgreSQL GIST + RFC-5545 .ics + Radicale CalDAV)."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status

from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.supabase_client import SupabaseRestClient, get_service_supabase_client
from app.voice_os.services.open_calendar_bridge import (
    compute_open_slots,
    delete_event_from_radicale,
    generate_ics_invite,
    push_event_to_radicale,
)


def _parse_iso(dt_str: str, fallback_tz: str = "UTC") -> datetime:
    dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(fallback_tz))
    return dt


class BookingService:
    """Manages native PostgreSQL vos_appointments, double-booking conflicts, .ics invites, and Radicale sync."""

    async def _load_tenant_and_booked_intervals(
        self,
        tenant_id: str,
        db: SupabaseRestClient,
    ) -> Tuple[Dict[str, Any], List[Tuple[datetime, datetime]]]:
        tenant_cfg = await db.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
        if not tenant_cfg:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant config not found")

        existing = await db.select(
            "vos_appointments",
            columns="id,start_time,end_time,status",
            filters={"tenant_id": tenant_id},
            limit=500,
        )
        booked: List[Tuple[datetime, datetime]] = []
        tz_name = str(tenant_cfg.get("timezone") or "America/New_York")
        for row in existing:
            if row.get("status") in ("confirmed", "rescheduled") and row.get("start_time") and row.get("end_time"):
                booked.append(
                    (
                        _parse_iso(str(row["start_time"]), tz_name),
                        _parse_iso(str(row["end_time"]), tz_name),
                    )
                )
        return tenant_cfg, booked

    async def get_available_slots(
        self,
        *,
        tenant_id: str,
        target_date_str: str,
        service_name: Optional[str] = None,
        db: Optional[SupabaseRestClient] = None,
        now_utc: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Compute available open slots for a tenant on a specific YYYY-MM-DD date."""
        client = db or get_service_supabase_client()
        tenant_cfg, booked = await self._load_tenant_and_booked_intervals(tenant_id, client)
        if not bool(tenant_cfg.get("booking_enabled", True)):
            return {
                "booking_enabled": False,
                "booking_provider": "native_open_source",
                "date": target_date_str[:10],
                "timezone": tenant_cfg.get("timezone", "America/New_York"),
                "slots": [],
            }

        tz_name = str(tenant_cfg.get("timezone") or "America/New_York")
        slot_minutes = int(tenant_cfg.get("booking_slot_duration_minutes") or 30)
        buffer_minutes = int(tenant_cfg.get("booking_buffer_minutes") or 10)
        slots = compute_open_slots(
            business_hours=tenant_cfg.get("business_hours") or {},
            timezone_name=tz_name,
            target_date_str=target_date_str,
            booked_intervals=booked,
            slot_minutes=slot_minutes,
            buffer_minutes=buffer_minutes,
            now_utc=now_utc,
        )
        return {
            "booking_enabled": True,
            "booking_provider": tenant_cfg.get("booking_provider") or "native_open_source",
            "date": target_date_str[:10],
            "timezone": tz_name,
            "service_name": service_name,
            "slots": slots,
        }

    async def create_appointment(
        self,
        *,
        tenant_id: str,
        customer_name: str,
        customer_phone_e164: str,
        service_name: str,
        start_time_iso: str,
        call_id: Optional[str] = None,
        customer_email: Optional[str] = None,
        notes: Optional[str] = None,
        created_by: str = "ai_agent",
        db: Optional[SupabaseRestClient] = None,
        now_utc: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Insert a non-overlapping appointment, generate RFC-5545 .ics, and optionally sync Radicale."""
        client = db or get_service_supabase_client()
        tenant_cfg, booked = await self._load_tenant_and_booked_intervals(tenant_id, client)
        tz_name = str(tenant_cfg.get("timezone") or "America/New_York")
        slot_minutes = int(tenant_cfg.get("booking_slot_duration_minutes") or 30)
        buffer_minutes = int(tenant_cfg.get("booking_buffer_minutes") or 10)

        start_dt = _parse_iso(start_time_iso, tz_name)
        end_dt = start_dt + timedelta(minutes=slot_minutes)
        target_date_str = start_dt.astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d")

        # Validate slot overlaps before DB write as a fast guard, then let PostgreSQL GIST enforce atomicity
        conflict = any(start_dt < b_end and end_dt > b_start for b_start, b_end in booked)
        if conflict:
            alternatives = compute_open_slots(
                business_hours=tenant_cfg.get("business_hours") or {},
                timezone_name=tz_name,
                target_date_str=target_date_str,
                booked_intervals=booked,
                slot_minutes=slot_minutes,
                buffer_minutes=buffer_minutes,
                now_utc=now_utc,
            )[:3]
            return {
                "status": "slot_already_taken",
                "alternative_slots": alternatives,
            }

        ics_uid = f"vos-{tenant_id[:8]}-{uuid.uuid4().hex}@teloxtech.stream"
        payload: Dict[str, Any] = {
            "tenant_id": tenant_id,
            "call_id": call_id,
            "customer_name": customer_name,
            "customer_phone_e164": customer_phone_e164,
            "customer_email": customer_email,
            "service_name": service_name,
            "start_time": start_dt.astimezone(timezone.utc).isoformat(),
            "end_time": end_dt.astimezone(timezone.utc).isoformat(),
            "timezone": tz_name,
            "status": "confirmed",
            "notes": notes,
            "ics_uid": ics_uid,
            "created_by": created_by,
        }

        try:
            row = await client.insert("vos_appointments", payload)
        except HTTPException as exc:
            detail_str = str(exc.detail or "").lower()
            if exc.status_code == 409 or "23p01" in detail_str or "no_overlapping_vos_tenant_appointments" in detail_str:
                _, latest_booked = await self._load_tenant_and_booked_intervals(tenant_id, client)
                alternatives = compute_open_slots(
                    business_hours=tenant_cfg.get("business_hours") or {},
                    timezone_name=tz_name,
                    target_date_str=target_date_str,
                    booked_intervals=latest_booked,
                    slot_minutes=slot_minutes,
                    buffer_minutes=buffer_minutes,
                    now_utc=now_utc,
                )[:3]
                return {
                    "status": "slot_already_taken",
                    "alternative_slots": alternatives,
                }
            raise

        ics_content = generate_ics_invite(
            uid=ics_uid,
            summary=f"{service_name} — {tenant_cfg.get('business_name', 'Appointment')}",
            start_dt=start_dt,
            end_dt=end_dt,
            attendee_name=customer_name,
            attendee_email=customer_email,
            description=notes or f"Booked for {customer_name} ({customer_phone_e164})",
        )

        caldav_synced = False
        if bool(tenant_cfg.get("caldav_enabled")) and tenant_cfg.get("caldav_calendar_url"):
            cfg = get_voice_os_settings()
            caldav_synced = await push_event_to_radicale(
                calendar_url=str(tenant_cfg["caldav_calendar_url"]),
                ics_uid=ics_uid,
                ics_content=ics_content,
                username=tenant_cfg.get("caldav_username") or cfg.caldav_username,
                password=cfg.caldav_password,
            )

        return {
            "status": "confirmed",
            "appointment": row,
            "ics_invite": ics_content,
            "caldav_synced": caldav_synced,
        }

    async def reschedule_appointment(
        self,
        *,
        tenant_id: str,
        appointment_id: str,
        new_start_time_iso: str,
        db: Optional[SupabaseRestClient] = None,
    ) -> Dict[str, Any]:
        """Move an appointment to a new time while preventing overlaps."""
        client = db or get_service_supabase_client()
        existing = await client.select_one(
            "vos_appointments",
            filters={"id": appointment_id, "tenant_id": tenant_id},
        )
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")

        tenant_cfg = await client.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
        tz_name = str((tenant_cfg or {}).get("timezone") or "America/New_York")
        slot_minutes = int((tenant_cfg or {}).get("booking_slot_duration_minutes") or 30)
        start_dt = _parse_iso(new_start_time_iso, tz_name)
        end_dt = start_dt + timedelta(minutes=slot_minutes)

        rows = await client.update(
            "vos_appointments",
            {
                "start_time": start_dt.astimezone(timezone.utc).isoformat(),
                "end_time": end_dt.astimezone(timezone.utc).isoformat(),
                "status": "rescheduled",
            },
            filters={"id": appointment_id, "tenant_id": tenant_id},
        )
        updated = rows[0] if rows else existing
        if tenant_cfg and bool(tenant_cfg.get("caldav_enabled")) and tenant_cfg.get("caldav_calendar_url"):
            cfg = get_voice_os_settings()
            ics = generate_ics_invite(
                uid=str(updated["ics_uid"]),
                summary=f"{updated['service_name']} — {tenant_cfg.get('business_name', 'Appointment')}",
                start_dt=start_dt,
                end_dt=end_dt,
                attendee_name=str(updated["customer_name"]),
                attendee_email=updated.get("customer_email"),
                description=str(updated.get("notes") or ""),
            )
            await push_event_to_radicale(
                calendar_url=str(tenant_cfg["caldav_calendar_url"]),
                ics_uid=str(updated["ics_uid"]),
                ics_content=ics,
                username=tenant_cfg.get("caldav_username") or cfg.caldav_username,
                password=cfg.caldav_password,
            )
        return updated

    async def cancel_appointment(
        self,
        *,
        tenant_id: str,
        appointment_id: Optional[str] = None,
        customer_phone_e164: Optional[str] = None,
        reason: str = "",
        db: Optional[SupabaseRestClient] = None,
    ) -> Dict[str, Any]:
        """Cancel an appointment by ID or customer phone and clean up Radicale if enabled."""
        client = db or get_service_supabase_client()
        filters: Dict[str, str] = {"tenant_id": tenant_id}
        if appointment_id:
            filters["id"] = appointment_id
        elif customer_phone_e164:
            filters["customer_phone_e164"] = customer_phone_e164
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="appointment_id or customer_phone_e164 is required",
            )

        target = await client.select_one("vos_appointments", filters=filters)
        if not target:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")

        note_text = f"Cancelled: {reason}".strip() if reason else target.get("notes")
        rows = await client.update(
            "vos_appointments",
            {"status": "cancelled", "notes": note_text},
            filters={"id": str(target["id"]), "tenant_id": tenant_id},
        )
        updated = rows[0] if rows else {**target, "status": "cancelled"}

        tenant_cfg = await client.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
        if tenant_cfg and bool(tenant_cfg.get("caldav_enabled")) and tenant_cfg.get("caldav_calendar_url"):
            cfg = get_voice_os_settings()
            await delete_event_from_radicale(
                calendar_url=str(tenant_cfg["caldav_calendar_url"]),
                ics_uid=str(target["ics_uid"]),
                username=tenant_cfg.get("caldav_username") or cfg.caldav_username,
                password=cfg.caldav_password,
            )
        return updated

    async def export_appointment_ics(
        self,
        *,
        tenant_id: str,
        appointment_id: str,
        db: Optional[SupabaseRestClient] = None,
    ) -> str:
        """Render a single appointment as an RFC-5545 .ics calendar file."""
        client = db or get_service_supabase_client()
        appt = await client.select_one(
            "vos_appointments",
            filters={"id": appointment_id, "tenant_id": tenant_id},
        )
        if not appt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
        tenant_cfg = await client.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
        tz_name = str(appt.get("timezone") or (tenant_cfg or {}).get("timezone") or "America/New_York")
        return generate_ics_invite(
            uid=str(appt["ics_uid"]),
            summary=f"{appt['service_name']} — {(tenant_cfg or {}).get('business_name', 'Appointment')}",
            start_dt=_parse_iso(str(appt["start_time"]), tz_name),
            end_dt=_parse_iso(str(appt["end_time"]), tz_name),
            attendee_name=str(appt["customer_name"]),
            attendee_email=appt.get("customer_email"),
            description=str(appt.get("notes") or ""),
        )

    async def export_tenant_ical_feed(
        self,
        *,
        tenant_id: str,
        db: Optional[SupabaseRestClient] = None,
    ) -> str:
        """Generate an RFC-5545 iCalendar feed combining upcoming confirmed appointments."""
        client = db or get_service_supabase_client()
        tenant_cfg = await client.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
        rows = await client.select(
            "vos_appointments",
            filters={"tenant_id": tenant_id},
            order="start_time.asc",
            limit=200,
        )
        events: List[str] = []
        business_name = (tenant_cfg or {}).get("business_name", "Voice OS")
        for row in rows:
            if row.get("status") not in ("confirmed", "rescheduled"):
                continue
            tz_name = str(row.get("timezone") or "America/New_York")
            single = generate_ics_invite(
                uid=str(row["ics_uid"]),
                summary=f"{row['service_name']} — {row['customer_name']}",
                start_dt=_parse_iso(str(row["start_time"]), tz_name),
                end_dt=_parse_iso(str(row["end_time"]), tz_name),
                attendee_name=str(row["customer_name"]),
                attendee_email=row.get("customer_email"),
                description=str(row.get("notes") or f"Phone: {row.get('customer_phone_e164')}"),
            )
            begin_idx = single.find("BEGIN:VEVENT")
            end_idx = single.find("END:VEVENT")
            if begin_idx != -1 and end_idx != -1:
                events.append(single[begin_idx : end_idx + len("END:VEVENT")])

        header = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//TeloxTech Voice OS//OpenCalendar Feed 1.0//EN",
            "CALSCALE:GREGORIAN",
            f"X-WR-CALNAME:{business_name} Appointments",
        ]
        return "\r\n".join(header + events + ["END:VCALENDAR"]) + "\r\n"


booking_service = BookingService()
