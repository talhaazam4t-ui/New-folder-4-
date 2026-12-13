"""Verified internal (Asterisk/LiveKit) and external payment webhook handlers for Voice OS."""

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.security import (
    get_service_db,
    verify_internal_webhook_secret,
    verify_lemonsqueezy_signature,
    verify_stripe_signature,
)
from app.voice_os.core.supabase_client import SupabaseRestClient
from app.voice_os.schemas.models import (
    CallArtifactWebhookPayload,
    InboundDidLookupRequest,
    LiveKitCallEventPayload,
)
from app.voice_os.services.payment_service import payment_service
from app.voice_os.services.voip_routing import resolve_inbound_did_route

router = APIRouter(prefix="/webhooks", tags=["Voice OS Webhooks"])


@router.post("/asterisk-route", dependencies=[Depends(verify_internal_webhook_secret)])
async def asterisk_inbound_route(
    payload: InboundDidLookupRequest,
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Resolve incoming PSTN DID call to a LiveKit room or human SIP fallback."""
    return await resolve_inbound_did_route(
        callee_e164=payload.callee_e164,
        caller_e164=payload.caller_e164,
        sip_call_id=payload.sip_call_id,
        service_db=service_db,
    )


@router.post("/livekit-events", dependencies=[Depends(verify_internal_webhook_secret)])
async def livekit_call_event(
    payload: LiveKitCallEventPayload,
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Update vos_calls state and deduct tenant monthly minutes on call completion."""
    cfg = get_voice_os_settings()
    filters: Dict[str, str] = {}
    if payload.call_id:
        filters["id"] = payload.call_id
    elif payload.livekit_room_name:
        filters["livekit_room_name"] = payload.livekit_room_name
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="call_id or livekit_room_name is required",
        )

    existing = await service_db.select_one("vos_calls", filters=filters)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice OS call not found")

    updates: Dict[str, Any] = {}
    if payload.status:
        updates["status"] = payload.status
    if payload.handled_by:
        updates["handled_by"] = payload.handled_by
    if payload.tcpa_disclosure_played is not None:
        updates["tcpa_disclosure_played"] = payload.tcpa_disclosure_played
    if payload.amd_result:
        updates["amd_result"] = payload.amd_result
    if payload.dtmf_digit:
        digits = list(existing.get("dtmf_inputs") or [])
        digits.append({"digit": payload.dtmf_digit, "at": datetime.now(timezone.utc).isoformat()})
        updates["dtmf_inputs"] = digits
    if payload.transcript_turns is not None:
        updates["transcript"] = payload.transcript_turns
    if payload.summary is not None:
        updates["summary"] = payload.summary
    if payload.sentiment is not None:
        updates["sentiment"] = payload.sentiment

    minutes_added = 0.0
    if payload.duration_seconds is not None:
        updates["duration_seconds"] = payload.duration_seconds
        minutes_added = round(payload.duration_seconds / 60.0, 2)
        updates["estimated_cost_usd"] = round(minutes_added * cfg.vos_sip_rate_per_minute_usd, 4)

    if payload.status in ("completed", "failed", "no_answer", "busy", "voicemail"):
        updates["ended_at"] = datetime.now(timezone.utc).isoformat()

    updated_rows = await service_db.update("vos_calls", updates, filters={"id": str(existing["id"])})
    updated_call = updated_rows[0] if updated_rows else existing

    if payload.status == "completed" and minutes_added > 0 and existing.get("tenant_id"):
        tenant_id = str(existing["tenant_id"])
        tenant_cfg = await service_db.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
        if tenant_cfg:
            current_used = float(tenant_cfg.get("minutes_used") or 0.0)
            await service_db.update(
                "vos_tenant_configs",
                {"minutes_used": round(current_used + minutes_added, 2)},
                filters={"tenant_id": tenant_id},
            )

    return {"updated": True, "call": updated_call, "minutes_billed": minutes_added}


@router.post("/internal/call-artifact", dependencies=[Depends(verify_internal_webhook_secret)])
async def ingest_call_artifact(
    payload: CallArtifactWebhookPayload,
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Persist post-call AI summary, transcript, DTMF inputs, and TCPA state from Voice Worker."""
    cfg = get_voice_os_settings()
    filters: Dict[str, str] = {"tenant_id": payload.tenant_id}
    if payload.call_id:
        filters["id"] = payload.call_id
    elif payload.livekit_room_name:
        filters["livekit_room_name"] = payload.livekit_room_name
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="call_id or livekit_room_name is required",
        )

    existing = await service_db.select_one("vos_calls", filters=filters)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice OS call not found")

    minutes_billed = round(payload.duration_seconds / 60.0, 2)
    summary_text = payload.ai_summary or ""
    if payload.caller_intent:
        summary_text = f"[{payload.caller_intent}] {summary_text}".strip()

    updates: Dict[str, Any] = {
        "status": "completed",
        "tcpa_disclosure_played": payload.tcpa_disclosure_played,
        "duration_seconds": payload.duration_seconds,
        "estimated_cost_usd": round(minutes_billed * cfg.vos_sip_rate_per_minute_usd, 4),
        "ended_at": datetime.now(timezone.utc).isoformat(),
    }
    if summary_text:
        updates["summary"] = summary_text
    if payload.sentiment:
        updates["sentiment"] = payload.sentiment
    if payload.amd_result:
        updates["amd_result"] = payload.amd_result
    if payload.handled_by:
        updates["handled_by"] = payload.handled_by
    if payload.transcript_turns is not None:
        updates["transcript"] = payload.transcript_turns
    if payload.dtmf_inputs is not None:
        updates["dtmf_inputs"] = payload.dtmf_inputs

    rows = await service_db.update(
        "vos_calls",
        updates,
        filters={"id": str(existing["id"]), "tenant_id": payload.tenant_id},
    )
    if minutes_billed > 0:
        tenant_cfg = await service_db.select_one("vos_tenant_configs", filters={"tenant_id": payload.tenant_id})
        if tenant_cfg:
            current_used = float(tenant_cfg.get("minutes_used") or 0.0)
            await service_db.update(
                "vos_tenant_configs",
                {"minutes_used": round(current_used + minutes_billed, 2)},
                filters={"tenant_id": payload.tenant_id},
            )

    return {
        "saved": True,
        "call": rows[0] if rows else existing,
        "minutes_billed": minutes_billed,
        "appointment_booked": bool(payload.appointment_booked),
    }


@router.post("/lemonsqueezy")
async def lemonsqueezy_payment_webhook(
    request: Request,
    x_signature: Optional[str] = Header(default=None, alias="X-Signature"),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Handle verified Lemon Squeezy order_created / payment webhooks for Voice OS."""
    raw_body = await request.body()
    verify_lemonsqueezy_signature(raw_body, x_signature)
    payload = json.loads(raw_body.decode("utf-8"))
    return await payment_service.process_payment_webhook(
        provider="lemon_squeezy",
        payload=payload,
        service_db=service_db,
    )


@router.post("/stripe")
async def stripe_payment_webhook(
    request: Request,
    stripe_signature: Optional[str] = Header(default=None, alias="Stripe-Signature"),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Handle verified Stripe checkout.session.completed webhooks for Voice OS."""
    raw_body = await request.body()
    verify_stripe_signature(raw_body, stripe_signature)
    payload = json.loads(raw_body.decode("utf-8"))
    return await payment_service.process_payment_webhook(
        provider="stripe",
        payload=payload,
        service_db=service_db,
    )
