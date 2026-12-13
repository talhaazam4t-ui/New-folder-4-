"""Client AI & Human Voice Onboarding router for Voice OS."""

import json
import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.security import (
    VosAuthContext,
    get_request_ip,
    get_service_db,
    require_tenant_member,
)
from app.voice_os.core.supabase_client import SupabaseRestClient, get_user_supabase_client
from app.voice_os.schemas.models import OnboardingStartRequest
from app.voice_os.services.livekit_service import livekit_service

router = APIRouter(prefix="/onboarding", tags=["Voice OS Onboarding"])


class WebOnboardingSessionRequest(BaseModel):
    """Optional payload to launch an in-browser AI Onboarding voice session ($0/min)."""

    target_phone_e164: Optional[str] = Field(default=None, max_length=24)
    business_hint: Optional[str] = Field(default=None, max_length=200)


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
    handoff_item_id = None
    if payload.requested_mode == "ai_call":
        queued = await voice_os_redis.rpush(
            "queue:onboarding_calls",
            {
                "session_id": session_row.get("id"),
                "tenant_id": auth.tenant_id,
                "target_phone_e164": payload.target_phone_e164,
            },
        )
    elif payload.requested_mode == "human_call":
        handoff_row = await user_db.insert(
            "vos_human_handoff_queue",
            {
                "tenant_id": auth.tenant_id,
                "onboarding_session_id": session_row.get("id"),
                "request_type": "onboarding_human_call",
                "priority": "normal",
                "status": "pending",
                "target_phone_e164": payload.target_phone_e164,
                "context_summary": "Client requested a live human representative for onboarding.",
            },
        )
        handoff_item_id = handoff_row.get("id")
        await voice_os_redis.publish(
            "events:human_handoff",
            {
                "event": "handoff_queued",
                "queue_item_id": handoff_item_id,
                "tenant_id": auth.tenant_id,
                "onboarding_session_id": session_row.get("id"),
                "request_type": "onboarding_human_call",
                "priority": "normal",
            },
        )

    await log_vos_audit_event(
        action="vos_onboarding_started",
        target_table="vos_onboarding_sessions",
        target_id=str(session_row.get("id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={
            "requested_mode": payload.requested_mode,
            "queued": queued,
            "handoff_item_id": handoff_item_id,
        },
        ip_address=ip_addr,
    )
    return {
        "session": session_row,
        "queued_for_ai_call": queued,
        "handoff_item_id": handoff_item_id,
    }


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


@router.post("/web-session", status_code=status.HTTP_201_CREATED)
async def start_web_onboarding_session(
    request: Request,
    payload: Optional[WebOnboardingSessionRequest] = None,
    auth: VosAuthContext = Depends(require_tenant_member),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Launch a $0/min in-browser LiveKit WebRTC AI Onboarding session."""
    cfg = get_voice_os_settings()
    user_db = get_user_supabase_client(auth.jwt_token)
    phone_val = ((payload.target_phone_e164 if payload else None) or "").strip() or "+10000000000"
    initial_data: Dict[str, Any] = {}
    if payload and payload.business_hint and payload.business_hint.strip():
        initial_data["business_hint"] = payload.business_hint.strip()

    session_row = await user_db.insert(
        "vos_onboarding_sessions",
        {
            "tenant_id": str(auth.tenant_id),
            "requested_mode": "ai_call",
            "target_phone_e164": phone_val,
            "status": "in_progress",
            "auto_apply_to_profile": True,
            "extracted_data": initial_data,
        },
    )
    session_id = str(session_row.get("id") or uuid.uuid4())
    room_name = f"web-onboard-{str(auth.tenant_id)[:8]}-{session_id[:8]}"

    updated_sessions = await user_db.update(
        "vos_onboarding_sessions",
        {"livekit_room_name": room_name},
        filters={"id": session_id, "tenant_id": str(auth.tenant_id)},
    )
    if updated_sessions:
        session_row = updated_sessions[0]

    call_row = await service_db.insert(
        "vos_calls",
        {
            "tenant_id": str(auth.tenant_id),
            "voice_provider": "open_source",
            "direction": "outbound_onboarding",
            "caller_e164": "web-browser",
            "callee_e164": phone_val,
            "handled_by": "ai_agent",
            "livekit_room_name": room_name,
            "status": "in_progress",
        },
    )
    call_id = str(call_row.get("id") or room_name)

    await livekit_service.create_room(
        name=room_name,
        metadata=json.dumps(
            {
                "call_type": "outbound_onboarding",
                "tenant_id": str(auth.tenant_id),
                "session_id": session_id,
                "call_id": call_id,
                "livekit_room_name": room_name,
                "target_phone_e164": phone_val,
                "existing_extracted_data": initial_data,
            }
        ),
    )

    identity = f"web_onboarding_{auth.user_id[:8]}"
    token = livekit_service.mint_access_token(
        room_name=room_name,
        identity=identity,
        name=auth.email or "Client Onboarding",
        ttl_seconds=1800,
    )
    await log_vos_audit_event(
        action="vos_web_onboarding_session_started",
        target_table="vos_onboarding_sessions",
        target_id=session_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"livekit_room_name": room_name, "call_id": call_id},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return {
        "session": session_row,
        "call_id": call_id,
        "room_name": room_name,
        "token": token,
        "livekit_url": cfg.livekit_url,
    }
