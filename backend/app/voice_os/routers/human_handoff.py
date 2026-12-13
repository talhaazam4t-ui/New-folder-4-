"""Human Representative Onboarding & Live Escalation Queue API + SSE Stream."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.security import (
    VosAuthContext,
    get_request_ip,
    get_service_db,
    require_super_admin_or_human_rep,
)
from app.voice_os.core.supabase_client import SupabaseRestClient
from app.voice_os.schemas.models import HandoffResolveRequest
from app.voice_os.services.livekit_service import livekit_service
from app.voice_os.services.profile_compiler import validate_and_compile_onboarding_profile

router = APIRouter(prefix="/handoff", tags=["Voice OS Human Handoff"])


@router.get("/queue")
async def list_handoff_queue(
    _rep: VosAuthContext = Depends(require_super_admin_or_human_rep),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """List pending/claimed/in_call human handoff requests enriched with partial AI data."""
    rows = await service_db.select(
        "vos_human_handoff_queue",
        order="created_at.desc",
        limit=100,
    )
    enriched = []
    for row in rows:
        item = dict(row)
        session_id = item.get("onboarding_session_id")
        if session_id:
            session = await service_db.select_one(
                "vos_onboarding_sessions",
                columns="id,current_stage,extracted_data,status,validation_errors",
                filters={"id": str(session_id)},
            )
            item["onboarding_session"] = session
        enriched.append(item)
    return {"items": enriched, "count": len(enriched)}


@router.post("/queue/{item_id}/claim")
async def claim_handoff_item(
    item_id: str,
    request: Request,
    rep: VosAuthContext = Depends(require_super_admin_or_human_rep),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Atomically claim a pending queue item so two reps cannot dial the same client."""
    existing = await service_db.select_one("vos_human_handoff_queue", filters={"id": item_id})
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff queue item not found")
    if existing.get("status") != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_CLAIMED", "message": "Queue item has already been claimed or resolved"},
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    claimed_rows = await service_db.update(
        "vos_human_handoff_queue",
        {
            "status": "claimed",
            "assigned_rep_id": rep.user_id,
            "claimed_at": now_iso,
        },
        filters={"id": item_id, "status": "pending"},
    )
    if not claimed_rows:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ALREADY_CLAIMED", "message": "Queue item was concurrently claimed by another rep"},
        )
    await log_vos_audit_event(
        action="vos_handoff_claimed",
        target_table="vos_human_handoff_queue",
        target_id=item_id,
        actor_user_id=rep.user_id,
        tenant_id=str(existing.get("tenant_id") or ""),
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return claimed_rows[0]


@router.post("/queue/{item_id}/join-room")
async def join_handoff_room(
    item_id: str,
    rep: VosAuthContext = Depends(require_super_admin_or_human_rep),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Mint a LiveKit WebRTC token (human_rep_) for live takeover of an active call room."""
    item = await service_db.select_one("vos_human_handoff_queue", filters={"id": item_id})
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff queue item not found")
    room_name = item.get("livekit_room_name")
    if not room_name:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No active LiveKit room attached")

    identity = f"human_rep_{rep.user_id}"
    token = livekit_service.mint_access_token(
        room_name=str(room_name),
        identity=identity,
        name=rep.email or "Human Representative",
    )
    return {"token": token, "room_name": room_name, "identity": identity}


@router.post("/queue/{item_id}/dial-client")
async def dial_handoff_client(
    item_id: str,
    rep: VosAuthContext = Depends(require_super_admin_or_human_rep),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Create a browser LiveKit room and bridge an outbound Telnyx SIP call to the client."""
    cfg = get_voice_os_settings()
    item = await service_db.select_one("vos_human_handoff_queue", filters={"id": item_id})
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff queue item not found")

    room_name = f"handoff-{item_id[:8]}"
    await livekit_service.create_sip_participant(
        sip_trunk_id=cfg.telnyx_sip_trunk_id or "telnyx-outbound",
        sip_call_to=str(item["target_phone_e164"]),
        room_name=room_name,
        participant_identity=f"client_{item_id[:8]}",
        participant_name="Client",
        play_ringtone=True,
    )
    await service_db.update(
        "vos_human_handoff_queue",
        {
            "status": "in_call",
            "livekit_room_name": room_name,
            "assigned_rep_id": rep.user_id,
        },
        filters={"id": item_id},
    )
    identity = f"human_rep_{rep.user_id}"
    token = livekit_service.mint_access_token(room_name=room_name, identity=identity)
    return {"token": token, "room_name": room_name, "identity": identity}


@router.post("/queue/{item_id}/resolve")
async def resolve_handoff_item(
    item_id: str,
    payload: HandoffResolveRequest,
    request: Request,
    rep: VosAuthContext = Depends(require_super_admin_or_human_rep),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Mark queue item resolved and optionally validate/apply rep-edited onboarding data."""
    item = await service_db.select_one("vos_human_handoff_queue", filters={"id": item_id})
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff queue item not found")

    applied_cfg = None
    session_id = item.get("onboarding_session_id")
    if payload.extracted_data and payload.apply_to_tenant and session_id:
        is_valid, normalized, errors = validate_and_compile_onboarding_profile(payload.extracted_data)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "INVALID_ONBOARDING_DATA", "message": "Validation failed", "details": {"errors": errors}},
            )
        await service_db.update(
            "vos_onboarding_sessions",
            {
                "extracted_data": normalized,
                "generated_system_prompt": normalized.get("custom_system_prompt"),
                "client_confirmed_verbally": True,
                "validation_errors": [],
            },
            filters={"id": str(session_id)},
        )
        applied_cfg = await service_db.rpc(
            "vos_apply_onboarding_data_to_tenant",
            {"p_session_id": str(session_id)},
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    resolved_rows = await service_db.update(
        "vos_human_handoff_queue",
        {
            "status": "resolved",
            "resolved_at": now_iso,
            "context_summary": payload.resolution_notes or item.get("context_summary", ""),
        },
        filters={"id": item_id},
    )
    await log_vos_audit_event(
        action="vos_handoff_resolved",
        target_table="vos_human_handoff_queue",
        target_id=item_id,
        actor_user_id=rep.user_id,
        tenant_id=str(item.get("tenant_id") or ""),
        details={"applied_to_tenant": bool(applied_cfg), "notes": payload.resolution_notes},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return {
        "resolved": True,
        "item": resolved_rows[0] if resolved_rows else item,
        "tenant_config": applied_cfg,
    }


@router.get("/stream")
async def stream_handoff_events(
    request: Request,
    _rep: VosAuthContext = Depends(require_super_admin_or_human_rep),
) -> StreamingResponse:
    """Server-Sent Events (SSE) stream pushing real-time events:human_handoff alerts."""

    async def _event_generator() -> AsyncIterator[str]:
        yield f"event: connected\ndata: {json.dumps({'status': 'listening'})}\n\n"
        client = await voice_os_redis._get_client()
        if client is None:
            return
        pubsub = client.pubsub()
        await pubsub.subscribe("events:human_handoff")
        try:
            while True:
                if await request.is_disconnected():
                    break
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=5.0)
                if msg and msg.get("data"):
                    yield f"event: handoff\ndata: {msg['data']}\n\n"
                else:
                    yield ": keepalive\n\n"
                    await asyncio.sleep(1.0)
        finally:
            await pubsub.unsubscribe("events:human_handoff")
            await pubsub.close()

    return StreamingResponse(_event_generator(), media_type="text/event-stream")
