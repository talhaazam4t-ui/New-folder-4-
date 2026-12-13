"""Native Open-Source Appointments API router (/api/v1/voice-os/appointments)."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.security import VosAuthContext, get_request_ip, require_tenant_member
from app.voice_os.core.supabase_client import get_user_supabase_client
from app.voice_os.schemas.models import AppointmentCreateRequest, AppointmentUpdateRequest
from app.voice_os.services.booking_service import booking_service

router = APIRouter(prefix="/appointments", tags=["Voice OS Appointments"])


@router.get("/")
async def list_appointments(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=300),
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """List tenant appointments strictly via RLS-scoped client."""
    user_db = get_user_supabase_client(auth.jwt_token)
    filters: Dict[str, str] = {"tenant_id": str(auth.tenant_id)}
    if status_filter:
        filters["status"] = status_filter
    rows = await user_db.select(
        "vos_appointments",
        filters=filters,
        order="start_time.asc",
        limit=limit,
    )
    return {"items": rows, "count": len(rows)}


@router.get("/slots")
async def preview_open_slots(
    date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$"),
    service_name: Optional[str] = Query(default=None),
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Return available appointment slots for YYYY-MM-DD."""
    user_db = get_user_supabase_client(auth.jwt_token)
    return await booking_service.get_available_slots(
        tenant_id=str(auth.tenant_id),
        target_date_str=date,
        service_name=service_name,
        db=user_db,
    )


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_appointment(
    payload: AppointmentCreateRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Create a non-overlapping appointment in vos_appointments."""
    user_db = get_user_supabase_client(auth.jwt_token)
    result = await booking_service.create_appointment(
        tenant_id=str(auth.tenant_id),
        customer_name=payload.customer_name,
        customer_phone_e164=payload.customer_phone_e164,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        service_name=payload.service_name,
        start_time_iso=payload.start_time_iso,
        call_id=payload.call_id,
        notes=payload.notes,
        created_by=payload.created_by,
        db=user_db,
    )
    if result.get("status") == "slot_already_taken":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "SLOT_ALREADY_TAKEN",
                "message": "Selected slot conflicts with an existing confirmed appointment",
                "details": {"alternative_slots": result.get("alternative_slots", [])},
            },
        )
    appt = result["appointment"]
    await log_vos_audit_event(
        action="vos_appointment_created",
        target_table="vos_appointments",
        target_id=str(appt.get("id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"service_name": payload.service_name, "start_time": payload.start_time_iso},
        ip_address=await get_request_ip(request),
    )
    return result


@router.patch("/{appointment_id}")
async def update_appointment(
    appointment_id: str,
    payload: AppointmentUpdateRequest,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Reschedule or update status/notes on an appointment."""
    user_db = get_user_supabase_client(auth.jwt_token)
    if payload.start_time_iso:
        return await booking_service.reschedule_appointment(
            tenant_id=str(auth.tenant_id),
            appointment_id=appointment_id,
            new_start_time_iso=payload.start_time_iso,
            db=user_db,
        )
    updates = payload.model_dump(exclude_none=True, mode="json")
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No update fields supplied")
    rows = await user_db.update(
        "vos_appointments",
        updates,
        filters={"id": appointment_id, "tenant_id": str(auth.tenant_id)},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    return rows[0]


@router.delete("/{appointment_id}")
async def cancel_appointment(
    appointment_id: str,
    reason: str = Query(default="Cancelled via dashboard"),
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Cancel an appointment and release its GIST time lock."""
    user_db = get_user_supabase_client(auth.jwt_token)
    return await booking_service.cancel_appointment(
        tenant_id=str(auth.tenant_id),
        appointment_id=appointment_id,
        reason=reason,
        db=user_db,
    )


@router.get("/feed.ics")
async def download_tenant_ical_feed(
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Response:
    """Download the tenant's upcoming confirmed appointments as an RFC-5545 .ics feed."""
    user_db = get_user_supabase_client(auth.jwt_token)
    feed = await booking_service.export_tenant_ical_feed(
        tenant_id=str(auth.tenant_id),
        db=user_db,
    )
    return Response(
        content=feed,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="voice-os-appointments.ics"'},
    )


@router.get("/{appointment_id}/invite.ics")
async def download_appointment_invite(
    appointment_id: str,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Response:
    """Download an individual RFC-5545 .ics calendar invitation."""
    user_db = get_user_supabase_client(auth.jwt_token)
    ics = await booking_service.export_appointment_ics(
        tenant_id=str(auth.tenant_id),
        appointment_id=appointment_id,
        db=user_db,
    )
    return Response(
        content=ics,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="appointment-{appointment_id}.ics"'},
    )
