"""Super Admin Voice OS router (tenants, SIP phone numbers, audit logs, system health)."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.security import (
    VosAuthContext,
    get_request_ip,
    get_service_db,
    require_super_admin,
)
from app.voice_os.core.supabase_client import SupabaseRestClient
from app.voice_os.schemas.models import (
    DestructiveConfirmRequest,
    PhoneNumberAssignRequest,
    PhoneNumberCreateRequest,
    TenantCreateRequest,
    TenantUpdateRequest,
)
from app.voice_os.services.livekit_service import livekit_service

router = APIRouter(prefix="/admin", tags=["Voice OS Admin"])


@router.get("/tenants")
async def list_tenants(
    plan_tier: Optional[str] = Query(default=None),
    primary_voice_provider: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """List Voice OS tenant configurations."""
    filters: Dict[str, str] = {}
    if plan_tier:
        filters["plan_tier"] = plan_tier
    if primary_voice_provider:
        filters["primary_voice_provider"] = primary_voice_provider
    rows = await service_db.select(
        "vos_tenant_configs",
        filters=filters or None,
        order="created_at.desc",
        limit=limit,
        offset=offset,
    )
    return {"items": rows, "count": len(rows)}


@router.post("/tenants", status_code=status.HTTP_201_CREATED)
async def create_tenant(
    payload: TenantCreateRequest,
    request: Request,
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Provision a Voice OS tenant config (reusing or creating base public.tenants row)."""
    tenant_id = payload.tenant_id
    if not tenant_id:
        base_tenant = await service_db.insert(
            "tenants",
            {
                "name": payload.business_name,
                "slug": payload.slug,
                "contact_email": str(payload.owner_email) if payload.owner_email else None,
                "status": "active",
            },
        )
        tenant_id = str(base_tenant["id"])

    cfg_row = await service_db.insert(
        "vos_tenant_configs",
        {
            "tenant_id": tenant_id,
            "business_name": payload.business_name,
            "slug": payload.slug,
            "plan_tier": payload.plan_tier.value,
            "monthly_minute_limit": payload.monthly_minute_limit,
            "primary_voice_provider": payload.primary_voice_provider.value,
            "onboarding_voice_provider": payload.onboarding_voice_provider.value,
            "timezone": payload.timezone,
            "language": payload.language,
            "status": "active",
        },
    )
    await log_vos_audit_event(
        action="vos_admin_create_tenant",
        target_table="vos_tenant_configs",
        target_id=str(cfg_row.get("id") or tenant_id),
        actor_user_id=admin.user_id,
        tenant_id=tenant_id,
        details={"slug": payload.slug, "plan_tier": payload.plan_tier.value},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return cfg_row


@router.get("/tenants/{tenant_id}")
async def get_tenant(
    tenant_id: str,
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Fetch a single Voice OS tenant config, assigned DIDs, and recent calls."""
    cfg = await service_db.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
    if not cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice OS tenant config not found")
    numbers = await service_db.select("vos_phone_numbers", filters={"tenant_id": tenant_id})
    recent_calls = await service_db.select(
        "vos_calls",
        filters={"tenant_id": tenant_id},
        order="started_at.desc",
        limit=20,
    )
    return {"tenant": cfg, "phone_numbers": numbers, "recent_calls": recent_calls}


@router.patch("/tenants/{tenant_id}")
async def update_tenant(
    tenant_id: str,
    payload: TenantUpdateRequest,
    request: Request,
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Update entitlements, voice engines, audio filters, or prompts for a tenant."""
    updates = payload.model_dump(exclude_none=True, mode="json")
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No update fields supplied")
    rows = await service_db.update("vos_tenant_configs", updates, filters={"tenant_id": tenant_id})
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice OS tenant config not found")
    await log_vos_audit_event(
        action="vos_admin_update_tenant",
        target_table="vos_tenant_configs",
        target_id=str(rows[0].get("id") or tenant_id),
        actor_user_id=admin.user_id,
        tenant_id=tenant_id,
        details={"updated_fields": sorted(updates.keys())},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return rows[0]


@router.delete("/tenants/{tenant_id}")
async def delete_tenant(
    tenant_id: str,
    request: Request,
    confirmation: DestructiveConfirmRequest = Body(...),
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Delete a Voice OS tenant configuration after explicit destructive confirmation."""
    deleted = await service_db.delete("vos_tenant_configs", filters={"tenant_id": tenant_id})
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice OS tenant config not found")
    await log_vos_audit_event(
        action="vos_admin_delete_tenant",
        target_table="vos_tenant_configs",
        target_id=str(deleted[0].get("id") or tenant_id),
        actor_user_id=admin.user_id,
        tenant_id=tenant_id,
        details={"reason": confirmation.reason},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return {"deleted": True, "tenant_id": tenant_id}


@router.get("/phone-numbers")
async def list_phone_numbers(
    tenant_id: Optional[str] = Query(default=None),
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """List Voice OS SIP DIDs."""
    filters = {"tenant_id": tenant_id} if tenant_id else None
    rows = await service_db.select("vos_phone_numbers", filters=filters, order="created_at.desc")
    return {"items": rows, "count": len(rows)}


@router.post("/phone-numbers", status_code=status.HTTP_201_CREATED)
async def create_phone_number(
    payload: PhoneNumberCreateRequest,
    request: Request,
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Register a Telnyx or VoIP.ms DID in the Voice OS inventory."""
    row = await service_db.insert("vos_phone_numbers", payload.model_dump(mode="json"))
    await log_vos_audit_event(
        action="vos_admin_create_phone_number",
        target_table="vos_phone_numbers",
        target_id=str(row.get("id") or ""),
        actor_user_id=admin.user_id,
        details={"e164_number": payload.e164_number, "sip_provider": payload.sip_provider},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return row


@router.post("/phone-numbers/{number_id}/assign")
async def assign_phone_number(
    number_id: str,
    payload: PhoneNumberAssignRequest,
    request: Request,
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Assign a Voice OS DID to a tenant and engine."""
    now_iso = datetime.now(timezone.utc).isoformat()
    rows = await service_db.update(
        "vos_phone_numbers",
        {
            "tenant_id": payload.tenant_id,
            "assigned_engine": payload.assigned_engine.value,
            "assigned_at": now_iso,
            "is_active": True,
        },
        filters={"id": number_id},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Phone number not found")
    await log_vos_audit_event(
        action="vos_admin_assign_phone_number",
        target_table="vos_phone_numbers",
        target_id=number_id,
        actor_user_id=admin.user_id,
        tenant_id=payload.tenant_id,
        details={"assigned_engine": payload.assigned_engine.value},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return rows[0]


@router.post("/phone-numbers/{number_id}/unassign")
async def unassign_phone_number(
    number_id: str,
    request: Request,
    confirmation: DestructiveConfirmRequest,
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Unassign an active DID from a tenant (requires destructive confirmation)."""
    existing = await service_db.select_one("vos_phone_numbers", filters={"id": number_id})
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Phone number not found")
    rows = await service_db.update(
        "vos_phone_numbers",
        {"tenant_id": None, "assigned_at": None},
        filters={"id": number_id},
    )
    await log_vos_audit_event(
        action="vos_admin_unassign_phone_number",
        target_table="vos_phone_numbers",
        target_id=number_id,
        actor_user_id=admin.user_id,
        tenant_id=existing.get("tenant_id"),
        details={"reason": confirmation.reason},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return rows[0] if rows else existing


@router.get("/system-health")
async def get_system_health(
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Return dependency connectivity status (Supabase, Redis, LiveKit, SIP Trunk)."""
    supa = await service_db.health_check()
    rds = await voice_os_redis.ping()
    lk = await livekit_service.health_check()
    sip = await livekit_service.sip_trunk_health_check()
    return {
        "supabase": supa,
        "redis": rds,
        "livekit": lk,
        "sip_trunk": sip,
        "overall_ready": bool(supa.get("ok")),
    }


@router.get("/call-monitoring")
async def get_call_monitoring(
    limit: int = Query(default=50, ge=1, le=200),
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Return live call logs, basic analytics, failed call alerts, and SIP trunk health."""
    calls: List[Dict[str, Any]] = await service_db.select(
        "vos_calls",
        order="started_at.desc",
        limit=limit,
    )
    tenants: List[Dict[str, Any]] = await service_db.select(
        "vos_tenant_configs",
        columns="tenant_id,business_name,slug",
    )
    tenant_names = {str(t.get("tenant_id")): str(t.get("business_name") or t.get("slug") or "Unknown") for t in tenants}

    total_calls = len(calls)
    completed_calls = sum(1 for c in calls if c.get("status") == "completed")
    failed_statuses = {"failed", "no_answer", "busy"}
    failed_calls = sum(1 for c in calls if str(c.get("status") or "") in failed_statuses)
    durations = [int(c.get("duration_seconds") or 0) for c in calls if int(c.get("duration_seconds") or 0) > 0]
    avg_duration_seconds = round(sum(durations) / len(durations), 1) if durations else 0.0
    success_rate_pct = round((completed_calls / total_calls) * 100.0, 1) if total_calls else 0.0
    failed_rate_pct = round((failed_calls / total_calls) * 100.0, 1) if total_calls else 0.0

    enriched_calls: List[Dict[str, Any]] = []
    alerts: List[Dict[str, Any]] = []
    for c in calls:
        tid = str(c.get("tenant_id") or "")
        t_name = tenant_names.get(tid, tid[:8] if tid else "Platform")
        status_val = str(c.get("status") or "unknown")
        summary_val = str(c.get("summary") or "").strip()
        transcript_turns = list(c.get("transcript") or [])
        preview = ""
        if transcript_turns:
            last_turn = transcript_turns[-1]
            if isinstance(last_turn, dict):
                preview = f"{last_turn.get('role', 'agent')}: {last_turn.get('content', '')}".strip()
        if not preview and summary_val:
            preview = summary_val

        enriched_calls.append(
            {
                **c,
                "tenant_name": t_name,
                "transcript_preview": preview[:180] if preview else "No transcript captured yet.",
            }
        )

        is_error_summary = any(
            kw in summary_val.lower() for kw in ("error", "401", "404", "timeout", "rejected", "failed")
        )
        if status_val in failed_statuses or is_error_summary:
            default_reason = {
                "failed": "Call failed (SIP 401/404 or media pipeline timeout)",
                "no_answer": "Destination did not answer within ring timeout",
                "busy": "Destination returned SIP 486 Busy Here",
            }.get(status_val, "Pipeline warning detected")
            alerts.append(
                {
                    "call_id": c.get("id"),
                    "tenant_name": t_name,
                    "direction": c.get("direction"),
                    "caller_e164": c.get("caller_e164"),
                    "callee_e164": c.get("callee_e164"),
                    "status": status_val,
                    "reason": summary_val or default_reason,
                    "started_at": c.get("started_at"),
                }
            )

    sip_health = await livekit_service.sip_trunk_health_check()
    return {
        "calls": enriched_calls,
        "analytics": {
            "total_calls": total_calls,
            "completed_calls": completed_calls,
            "failed_calls": failed_calls,
            "avg_duration_seconds": avg_duration_seconds,
            "success_rate_pct": success_rate_pct,
            "failed_rate_pct": failed_rate_pct,
        },
        "alerts": alerts,
        "sip_trunk": sip_health,
    }


@router.get("/audit-logs")
async def list_audit_logs(
    tenant_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """List immutable Voice OS audit events."""
    filters = {"tenant_id": tenant_id} if tenant_id else None
    rows: List[Dict[str, Any]] = await service_db.select(
        "vos_audit_logs",
        filters=filters,
        order="created_at.desc",
        limit=limit,
    )
    return {"items": rows, "count": len(rows)}


@router.post("/linphone/test-ring")
async def test_ring_linphone_mobile(
    request: Request,
    admin: VosAuthContext = Depends(require_super_admin),
) -> Dict[str, Any]:
    """Trigger a quick LiveKit SIP test ring to the admin's Linphone mobile app (Ext 1001)."""
    import os
    import uuid as _uuid

    cfg = get_voice_os_settings()
    linphone_ext = str(os.getenv("LINPHONE_SIP_USER") or "1001").strip()
    sip_trunk_id = (
        getattr(cfg, "telnyx_sip_trunk_id", "")
        or os.getenv("TELNYX_SIP_TRUNK_ID")
        or os.getenv("LIVEKIT_SIP_OUTBOUND_TRUNK_ID")
        or "telnyx-outbound"
    ).strip()
    room_name = f"vos-linphone-test-{_uuid.uuid4().hex[:8]}"
    await livekit_service.create_room(
        name=room_name,
        metadata='{"call_type":"linphone_test"}',
    )
    sip_res = await livekit_service.create_sip_participant(
        sip_trunk_id=sip_trunk_id,
        sip_call_to=linphone_ext,
        room_name=room_name,
        participant_identity="human_rep_linphone",
        participant_name="Linphone Test Ring",
    )
    await log_vos_audit_event(
        action="vos_linphone_test_ring",
        target_table="vos_audit_logs",
        target_id=room_name,
        actor_user_id=admin.user_id,
        details={"linphone_ext": linphone_ext, "room_name": room_name},
        ip_address=await get_request_ip(request),
    )
    return {
        "ringing": True,
        "linphone_ext": linphone_ext,
        "room_name": room_name,
        "sip_participant": sip_res,
    }


def _build_mock_outbound_metadata(
    *,
    room_name: str,
    tenant_id: str,
    lead_business_name: str,
    lead_category: str,
    lead_city: str,
    custom_pitch: str,
) -> Dict[str, Any]:
    return {
        "call_type": "outbound_lead",
        "tenant_id": tenant_id,
        "lead_id": f"sandbox-{room_name}",
        "call_id": f"sandbox-call-{room_name}",
        "livekit_room_name": room_name,
        "business_name": "TaloxTech",
        "lead_business_name": lead_business_name,
        "lead_category": lead_category,
        "lead_city": lead_city,
        "lead_phone_e164": "+15125550199",
        "lead_website_summary": custom_pitch or f"Sandbox test prospect: {lead_business_name} ({lead_category} in {lead_city}).",
        "offer_summary": "24/7 AI Voice Receptionist & Appointment Booking Backup",
        "whatsapp_contact_number": "03238300330 (+92 323 8300330)",
        "transfer_hot_leads_to_human": True,
        "allow_in_call_payment_link": False,
        "payment_links_enabled": False,
    }


@router.post("/test-outbound-closer-linphone")
async def test_outbound_closer_on_linphone(
    payload: Dict[str, Any] = Body(default_factory=dict),
    admin: VosAuthContext = Depends(require_super_admin),
) -> Dict[str, Any]:
    """$0-cost Sandbox: Launch real Outbound Closer AI and ring admin's Linphone (1001) as a mock US prospect."""
    import json as _json
    import os
    import uuid as _uuid

    cfg = get_voice_os_settings()
    linphone_ext = str(os.getenv("LINPHONE_SIP_USER") or "1001").strip()
    sip_trunk_id = (
        getattr(cfg, "telnyx_sip_trunk_id", "")
        or os.getenv("TELNYX_SIP_TRUNK_ID")
        or os.getenv("LIVEKIT_SIP_OUTBOUND_TRUNK_ID")
        or "telnyx-outbound"
    ).strip()

    lead_biz = str(payload.get("lead_business_name") or "Austin Smile Dental").strip()
    lead_cat = str(payload.get("lead_category") or "Dental Clinics").strip()
    lead_city = str(payload.get("lead_city") or "Austin, TX").strip()
    custom_pitch = str(payload.get("custom_pitch") or "").strip()

    room_name = f"vos-closer-test-{_uuid.uuid4().hex[:8]}"
    meta = _build_mock_outbound_metadata(
        room_name=room_name,
        tenant_id=str(admin.tenant_id or "00000000-0000-0000-0000-000000000000"),
        lead_business_name=lead_biz,
        lead_category=lead_cat,
        lead_city=lead_city,
        custom_pitch=custom_pitch,
    )
    await livekit_service.create_room(name=room_name, metadata=_json.dumps(meta))
    sip_res = await livekit_service.create_sip_participant(
        sip_trunk_id=sip_trunk_id,
        sip_call_to=linphone_ext,
        room_name=room_name,
        participant_identity="mock_prospect_linphone",
        participant_name=lead_biz,
    )
    return {
        "ringing": True,
        "mode": "linphone_sandbox",
        "linphone_ext": linphone_ext,
        "room_name": room_name,
        "lead_business_name": lead_biz,
        "lead_category": lead_cat,
        "sip_participant": sip_res,
    }


@router.post("/test-outbound-closer-web")
async def test_outbound_closer_in_browser(
    payload: Dict[str, Any] = Body(default_factory=dict),
    admin: VosAuthContext = Depends(require_super_admin),
) -> Dict[str, Any]:
    """$0-cost Sandbox: Launch real Outbound Closer AI in a LiveKit WebRTC room for browser mic testing."""
    import json as _json
    import uuid as _uuid

    cfg = get_voice_os_settings()
    lead_biz = str(payload.get("lead_business_name") or "Austin Smile Dental").strip()
    lead_cat = str(payload.get("lead_category") or "Dental Clinics").strip()
    lead_city = str(payload.get("lead_city") or "Austin, TX").strip()
    custom_pitch = str(payload.get("custom_pitch") or "").strip()

    room_name = f"vos-closer-web-{_uuid.uuid4().hex[:8]}"
    meta = _build_mock_outbound_metadata(
        room_name=room_name,
        tenant_id=str(admin.tenant_id or "00000000-0000-0000-0000-000000000000"),
        lead_business_name=lead_biz,
        lead_category=lead_cat,
        lead_city=lead_city,
        custom_pitch=custom_pitch,
    )
    await livekit_service.create_room(name=room_name, metadata=_json.dumps(meta))
    token = livekit_service.mint_access_token(
        room_name=room_name,
        identity="mock_prospect_browser",
        name=lead_biz,
    )
    return {
        "ready": True,
        "mode": "browser_webrtc_sandbox",
        "room_name": room_name,
        "token": token,
        "livekit_url": cfg.livekit_url,
        "lead_business_name": lead_biz,
        "lead_category": lead_cat,
    }


@router.post("/tenants/{tenant_id}/web-test-session", status_code=status.HTTP_201_CREATED)
async def start_admin_tenant_web_test_session(
    tenant_id: str,
    request: Request,
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Super Admin 1-click Browser Mic test of ANY specific client's live AI Receptionist & custom prompt."""
    import json as _json
    import uuid as _uuid

    cfg = get_voice_os_settings()
    tenant_cfg = await service_db.select_one(
        "vos_tenant_configs",
        filters={"tenant_id": tenant_id},
    )
    if not tenant_cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant config not found")

    room_name = f"admin-test-{tenant_id[:8]}-{_uuid.uuid4().hex[:8]}"
    callee = str(tenant_cfg.get("business_phone_e164") or cfg.telnyx_outbound_caller_id or "+12056099466")

    call_row = await service_db.insert(
        "vos_calls",
        {
            "tenant_id": tenant_id,
            "voice_provider": "open_source",
            "direction": "inbound",
            "caller_e164": "admin-web-tester",
            "callee_e164": callee,
            "handled_by": "ai_agent",
            "livekit_room_name": room_name,
            "status": "in_progress",
        },
    )
    call_id = str(call_row.get("id") or room_name)

    await livekit_service.create_room(
        name=room_name,
        metadata=_json.dumps(
            {
                "call_type": "inbound",
                "tenant_id": tenant_id,
                "call_id": call_id,
                "livekit_room_name": room_name,
                "business_name": tenant_cfg.get("business_name"),
                "stt_engine": tenant_cfg.get("stt_engine"),
                "tts_engine": tenant_cfg.get("tts_engine"),
                "voice_id": tenant_cfg.get("voice_id"),
                "llm_model": tenant_cfg.get("llm_model"),
                "language": tenant_cfg.get("language"),
                "timezone": tenant_cfg.get("timezone"),
                "enable_rnnoise": bool(tenant_cfg.get("enable_rnnoise", True)),
                "enable_silero_vad": bool(tenant_cfg.get("enable_silero_vad", True)),
                "greeting_message": tenant_cfg.get("greeting_message"),
                "custom_system_prompt": tenant_cfg.get("custom_system_prompt"),
                "business_hours": tenant_cfg.get("business_hours") or {},
                "services": tenant_cfg.get("services") or [],
                "faqs": tenant_cfg.get("faqs") or [],
                "payment_links_enabled": bool(tenant_cfg.get("payment_links_enabled", False)),
                "human_fallback_phone_e164": tenant_cfg.get("human_fallback_phone_e164"),
            }
        ),
    )

    token = livekit_service.mint_access_token(
        room_name=room_name,
        identity=f"admin_tester_{admin.user_id[:8]}",
        name=admin.email or "Admin Receptionist Tester",
        ttl_seconds=1800,
    )
    await log_vos_audit_event(
        action="vos_admin_tenant_web_test_started",
        target_table="vos_calls",
        target_id=call_id,
        actor_user_id=admin.user_id,
        tenant_id=tenant_id,
        details={"room_name": room_name, "business_name": tenant_cfg.get("business_name")},
        ip_address=await get_request_ip(request),
    )
    return {
        "call_id": call_id,
        "room_name": room_name,
        "token": token,
        "livekit_url": cfg.livekit_url,
        "tenant_id": tenant_id,
        "business_name": tenant_cfg.get("business_name"),
    }
