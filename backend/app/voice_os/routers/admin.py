"""Super Admin Voice OS router (tenants, SIP phone numbers, audit logs, system health)."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status

from app.voice_os.core.audit import log_vos_audit_event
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
    """Return dependency connectivity status (Supabase, Redis, LiveKit)."""
    supa = await service_db.health_check()
    rds = await voice_os_redis.ping()
    lk = await livekit_service.health_check()
    return {
        "supabase": supa,
        "redis": rds,
        "livekit": lk,
        "overall_ready": bool(supa.get("ok")),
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
