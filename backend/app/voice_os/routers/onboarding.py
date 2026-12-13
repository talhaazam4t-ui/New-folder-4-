"""Client AI & Human Voice Onboarding router for Voice OS."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.security import VosAuthContext, get_request_ip, require_tenant_member
from app.voice_os.core.supabase_client import get_user_supabase_client
from app.voice_os.schemas.models import OnboardingStartRequest

router = APIRouter(prefix="/onboarding", tags=["Voice OS Onboarding"])


@router.post("/start", status_code=status.HTTP_201_CREATED)
async def start_onboarding_session(
    payload: OnboardingStartRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Create an onboarding session and enqueue AI call dispatch if requested."""
    user_db = get_user_supabase_client(auth.jwt_token)
    session_row = await user_db.insert(
        "vos_onboarding_sessions",
        {
            "tenant_id": auth.tenant_id,
            "requested_mode": payload.requested_mode,
            "target_phone_e164": payload.target_phone_e164,
            "status": "scheduled",
            "auto_apply_to_profile": payload.auto_apply_to_profile,
        },
    )

    ip_addr = await get_request_ip(request)
    await user_db.insert(
        "vos_consent_records",
        {
            "tenant_id": auth.tenant_id,
            "phone_e164": payload.target_phone_e164,
            "jurisdiction": "us_tcpa",
            "consent_type": "opt_in",
            "consent_granted": True,
            "evidence_source": f"voice_os_onboarding_{payload.requested_mode}",
            "ip_address": ip_addr,
            "recorded_by_user_id": auth.user_id,
        },
    )

    queued = False
    if payload.requested_mode == "ai_call":
        queued = await voice_os_redis.rpush(
            "queue:onboarding_calls",
            {
                "session_id": session_row.get("id"),
                "tenant_id": auth.tenant_id,
                "target_phone_e164": payload.target_phone_e164,
            },
        )

    await log_vos_audit_event(
        action="vos_onboarding_started",
        target_table="vos_onboarding_sessions",
        target_id=str(session_row.get("id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"requested_mode": payload.requested_mode, "queued": queued},
        ip_address=ip_addr,
    )
    return {"session": session_row, "queued_for_ai_call": queued}


@router.get("/sessions")
async def list_onboarding_sessions(
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """List onboarding sessions for the authenticated tenant."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.select(
        "vos_onboarding_sessions",
        filters={"tenant_id": str(auth.tenant_id)},
        order="created_at.desc",
        limit=50,
    )
    return {"items": rows, "count": len(rows)}


@router.get("/sessions/{session_id}")
async def get_onboarding_session(
    session_id: str,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Get a specific onboarding session."""
    user_db = get_user_supabase_client(auth.jwt_token)
    row = await user_db.select_one(
        "vos_onboarding_sessions",
        filters={"id": session_id, "tenant_id": str(auth.tenant_id)},
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onboarding session not found")
    return row


@router.post("/sessions/{session_id}/apply")
async def apply_onboarding_session(
    session_id: str,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Apply validated onboarding JSON to vos_tenant_configs via PostgreSQL RPC."""
    user_db = get_user_supabase_client(auth.jwt_token)
    updated_cfg = await user_db.rpc(
        "vos_apply_onboarding_data_to_tenant",
        {"p_session_id": session_id},
    )
    return {"applied": True, "tenant_config": updated_cfg}
