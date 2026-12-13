"""Tenant Client Voice OS router (profile, calls, takeover token, CRM analytics, consent)."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.security import (
    VosAuthContext,
    get_request_ip,
    get_vos_current_user,
    require_crm_tier,
    require_tenant_member,
)
from app.voice_os.core.supabase_client import get_user_supabase_client
from app.voice_os.schemas.models import (
    ClientSettingsUpdateRequest,
    ConsentRecordCreateRequest,
    ModeToggleRequest,
)
from app.voice_os.services.livekit_service import livekit_service

router = APIRouter(prefix="/client", tags=["Voice OS Client"])


@router.get("/me")
async def get_my_voice_os_profile(
    auth: VosAuthContext = Depends(get_vos_current_user),
) -> Dict[str, Any]:
    """Return authenticated user profile, tenant entitlement flags, and Voice OS config."""
    if not auth.tenant_id and not auth.is_super_admin and auth.role != "human_rep":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_CONTEXT_REQUIRED", "message": "Tenant membership or X-Tenant-ID required"},
        )
    if not auth.tenant_id:
        return {
            "user": {
                "id": auth.user_id,
                "email": auth.email,
                "role": auth.role,
                "is_super_admin": auth.is_super_admin,
            },
            "tenant_id": None,
            "tenant_config": None,
            "phone_numbers": [],
        }
    user_db = get_user_supabase_client(auth.jwt_token)
    cfg = auth.tenant_config or await user_db.select_one(
        "vos_tenant_configs",
        filters={"tenant_id": str(auth.tenant_id)},
    )
    numbers = await user_db.select(
        "vos_phone_numbers",
        filters={"tenant_id": str(auth.tenant_id)},
    )
    return {
        "user": {
            "id": auth.user_id,
            "email": auth.email,
            "role": auth.role,
            "is_super_admin": auth.is_super_admin,
        },
        "tenant_id": auth.tenant_id,
        "tenant_config": cfg,
        "phone_numbers": numbers,
    }


@router.patch("/settings")
async def update_my_settings(
    payload: ClientSettingsUpdateRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Update tenant-editable receptionist hours, services, FAQs, greeting, and mode via RLS."""
    updates = payload.model_dump(exclude_none=True, mode="json")
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No settings provided")
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.update(
        "vos_tenant_configs",
        updates,
        filters={"tenant_id": str(auth.tenant_id)},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant config not found")
    await log_vos_audit_event(
        action="vos_client_update_settings",
        target_table="vos_tenant_configs",
        target_id=str(rows[0].get("id") or auth.tenant_id),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"updated_fields": sorted(updates.keys())},
        ip_address=await get_request_ip(request),
    )
    return rows[0]


@router.post("/mode-toggle")
async def toggle_agent_mode(
    payload: ModeToggleRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Switch active_mode between ai_agent, hybrid, and human_rep via RLS."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.update(
        "vos_tenant_configs",
        {"active_mode": payload.active_mode.value},
        filters={"tenant_id": str(auth.tenant_id)},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant config not found")
    await log_vos_audit_event(
        action="vos_client_mode_toggled",
        target_table="vos_tenant_configs",
        target_id=str(rows[0].get("id") or auth.tenant_id),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"active_mode": payload.active_mode.value},
        ip_address=await get_request_ip(request),
    )
    return rows[0]


@router.get("/calls")
async def list_calls(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """List tenant calls strictly filtered through user RLS."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.select(
        "vos_calls",
        filters={"tenant_id": str(auth.tenant_id)},
        order="started_at.desc",
        limit=limit,
        offset=offset,
    )
    return {"items": rows, "count": len(rows)}


@router.get("/calls/{call_id}")
async def get_call_detail(
    call_id: str,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Fetch a single call transcript and metadata for the authenticated tenant."""
    user_db = get_user_supabase_client(auth.jwt_token)
    row = await user_db.select_one(
        "vos_calls",
        filters={"id": call_id, "tenant_id": str(auth.tenant_id)},
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found")
    return row


@router.post("/calls/{call_id}/takeover-token")
async def mint_live_takeover_token(
    call_id: str,
    request: Request,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Mint a short-lived human_rep LiveKit WebRTC token for live AI call takeover."""
    user_db = get_user_supabase_client(auth.jwt_token)
    call_row = await user_db.select_one(
        "vos_calls",
        filters={"id": call_id, "tenant_id": str(auth.tenant_id)},
    )
    if not call_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found")
    room_name = call_row.get("livekit_room_name")
    if not room_name:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Call is not attached to an active LiveKit room",
        )

    identity = f"human_rep_{auth.user_id}"
    token = livekit_service.mint_access_token(
        room_name=str(room_name),
        identity=identity,
        name=auth.email or "Human Representative",
        ttl_seconds=1800,
    )
    await log_vos_audit_event(
        action="vos_human_takeover_token_minted",
        target_table="vos_calls",
        target_id=call_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"livekit_room_name": room_name, "identity": identity},
        ip_address=await get_request_ip(request),
    )
    return {"token": token, "room_name": room_name, "identity": identity}


@router.get("/analytics")
async def get_crm_analytics(
    auth: VosAuthContext = Depends(require_crm_tier),
) -> Dict[str, Any]:
    """Real aggregated Voice OS call analytics (Growth + Enterprise tiers only)."""
    user_db = get_user_supabase_client(auth.jwt_token)
    calls = await user_db.select(
        "vos_calls",
        columns="status,direction,handled_by,duration_seconds,estimated_cost_usd",
        filters={"tenant_id": str(auth.tenant_id)},
        limit=1000,
    )
    total_calls = len(calls)
    completed_calls = sum(1 for c in calls if c.get("status") == "completed")
    total_seconds = sum(int(c.get("duration_seconds") or 0) for c in calls)
    total_cost_usd = round(sum(float(c.get("estimated_cost_usd") or 0.0) for c in calls), 4)

    status_breakdown: Dict[str, int] = {}
    direction_breakdown: Dict[str, int] = {}
    for row in calls:
        s_key = str(row.get("status") or "unknown")
        d_key = str(row.get("direction") or "unknown")
        status_breakdown[s_key] = status_breakdown.get(s_key, 0) + 1
        direction_breakdown[d_key] = direction_breakdown.get(d_key, 0) + 1

    return {
        "tenant_id": auth.tenant_id,
        "total_calls": total_calls,
        "completed_calls": completed_calls,
        "total_minutes": round(total_seconds / 60.0, 2),
        "avg_duration_seconds": round(total_seconds / total_calls, 1) if total_calls else 0.0,
        "total_estimated_cost_usd": total_cost_usd,
        "status_breakdown": status_breakdown,
        "direction_breakdown": direction_breakdown,
    }


@router.get("/analytics/summary")
async def get_crm_analytics_summary(
    auth: VosAuthContext = Depends(require_crm_tier),
) -> Dict[str, Any]:
    """Comprehensive real KPI & chart breakdown from vos_calls, vos_appointments, and vos_payment_links."""
    user_db = get_user_supabase_client(auth.jwt_token)
    tid = str(auth.tenant_id)
    calls = await user_db.select(
        "vos_calls",
        columns="status,direction,handled_by,sentiment,duration_seconds,started_at",
        filters={"tenant_id": tid},
        limit=1000,
    )
    appts = await user_db.select(
        "vos_appointments",
        columns="id,status",
        filters={"tenant_id": tid},
        limit=1000,
    )
    payments = await user_db.select(
        "vos_payment_links",
        columns="amount_cents,status",
        filters={"tenant_id": tid},
        limit=1000,
    )

    total_calls = len(calls)
    completed_calls = sum(1 for c in calls if c.get("status") == "completed")
    total_seconds = sum(int(c.get("duration_seconds") or 0) for c in calls)
    answer_rate_pct = round((completed_calls / total_calls) * 100.0, 1) if total_calls else 0.0
    appointments_booked = sum(1 for a in appts if a.get("status") in ("confirmed", "rescheduled", "completed"))
    paid_cents = sum(int(p.get("amount_cents") or 0) for p in payments if p.get("status") == "paid")

    daily_map: Dict[str, Dict[str, Any]] = {}
    sentiment_breakdown: Dict[str, int] = {}
    handled_by_breakdown: Dict[str, int] = {}
    for row in calls:
        day_key = str(row.get("started_at") or "")[:10] or "unknown"
        bucket = daily_map.setdefault(day_key, {"date": day_key, "calls": 0, "minutes": 0.0})
        bucket["calls"] += 1
        bucket["minutes"] = round(bucket["minutes"] + (int(row.get("duration_seconds") or 0) / 60.0), 2)

        sent = str(row.get("sentiment") or "neutral").lower()
        sentiment_breakdown[sent] = sentiment_breakdown.get(sent, 0) + 1

        hb = str(row.get("handled_by") or "ai_agent")
        handled_by_breakdown[hb] = handled_by_breakdown.get(hb, 0) + 1

    daily_series = [daily_map[k] for k in sorted(daily_map.keys())]
    return {
        "tenant_id": tid,
        "total_calls": total_calls,
        "completed_calls": completed_calls,
        "answer_rate_pct": answer_rate_pct,
        "avg_duration_seconds": round(total_seconds / total_calls, 1) if total_calls else 0.0,
        "appointments_booked": appointments_booked,
        "payments_collected_usd": round(paid_cents / 100.0, 2),
        "daily_series": daily_series,
        "sentiment_breakdown": [{"name": k, "value": v} for k, v in sentiment_breakdown.items()],
        "handled_by_breakdown": [{"name": k, "value": v} for k, v in handled_by_breakdown.items()],
    }


@router.get("/consent-records")
async def list_consent_records(
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """List GDPR / TCPA / CASL / DNC consent evidence for the authenticated tenant."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.select(
        "vos_consent_records",
        filters={"tenant_id": str(auth.tenant_id)},
        order="created_at.desc",
        limit=200,
    )
    return {"items": rows, "count": len(rows)}


@router.post("/consent-records", status_code=status.HTTP_201_CREATED)
async def create_consent_record(
    payload: ConsentRecordCreateRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Record verifiable GDPR / TCPA / CASL / DNC consent evidence."""
    user_db = get_user_supabase_client(auth.jwt_token)
    row = await user_db.insert(
        "vos_consent_records",
        {
            "tenant_id": auth.tenant_id,
            "phone_e164": payload.phone_e164,
            "email": str(payload.email) if payload.email else None,
            "jurisdiction": payload.jurisdiction.value,
            "consent_type": payload.consent_type,
            "consent_granted": payload.consent_granted,
            "evidence_source": payload.evidence_source,
            "ip_address": await get_request_ip(request),
            "recorded_by_user_id": auth.user_id,
        },
    )
    return row
