"""Verified internal (Asterisk/LiveKit) and external payment webhook handlers for Voice OS."""

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import voice_os_redis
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
    LeadCallResultWebhookPayload,
    LiveKitCallEventPayload,
    OnboardingEscalateWebhookPayload,
    OnboardingFinalizeWebhookPayload,
    OnboardingProgressWebhookPayload,
)
from app.voice_os.services.livekit_service import livekit_service
from app.voice_os.services.payment_service import payment_service
from app.voice_os.services.profile_compiler import validate_and_compile_onboarding_profile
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


@router.post("/internal/onboarding-progress", dependencies=[Depends(verify_internal_webhook_secret)])
async def save_onboarding_progress(
    payload: OnboardingProgressWebhookPayload,
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Incrementally merge onboarding stage JSON without overwriting earlier collected fields."""
    session = await service_db.select_one(
        "vos_onboarding_sessions",
        filters={"id": payload.session_id, "tenant_id": payload.tenant_id},
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onboarding session not found")

    merged = dict(session.get("extracted_data") or {})
    merged.update(payload.section_data or {})

    updates: Dict[str, Any] = {
        "current_stage": payload.stage,
        "extracted_data": merged,
    }
    if payload.transcript_turns is not None:
        updates["transcript"] = payload.transcript_turns

    rows = await service_db.update(
        "vos_onboarding_sessions",
        updates,
        filters={"id": payload.session_id, "tenant_id": payload.tenant_id},
    )
    return {"saved": True, "session": rows[0] if rows else {**session, **updates}}


@router.post("/internal/onboarding-finalize", dependencies=[Depends(verify_internal_webhook_secret)])
async def finalize_onboarding_session(
    payload: OnboardingFinalizeWebhookPayload,
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Validate collected onboarding profile and atomically apply if valid & verbally confirmed."""
    session = await service_db.select_one(
        "vos_onboarding_sessions",
        filters={"id": payload.session_id, "tenant_id": payload.tenant_id},
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onboarding session not found")

    merged = dict(session.get("extracted_data") or {})
    merged.update(payload.final_section_data or {})

    is_valid, normalized, errors = validate_and_compile_onboarding_profile(merged)
    should_apply = (
        is_valid
        and payload.client_confirmed
        and bool(session.get("auto_apply_to_profile", True))
    )

    session_updates: Dict[str, Any] = {
        "extracted_data": normalized if is_valid else merged,
        "client_confirmed_verbally": payload.client_confirmed,
        "validation_errors": errors,
    }
    if payload.transcript_turns is not None:
        session_updates["transcript"] = payload.transcript_turns
    if is_valid:
        session_updates["generated_system_prompt"] = normalized.get("custom_system_prompt")

    if not should_apply:
        session_updates["status"] = "awaiting_review"
        await service_db.update(
            "vos_onboarding_sessions",
            session_updates,
            filters={"id": payload.session_id, "tenant_id": payload.tenant_id},
        )
        return {
            "applied": False,
            "status": "awaiting_review",
            "validation_errors": errors,
        }

    session_updates["current_stage"] = "completed"
    await service_db.update(
        "vos_onboarding_sessions",
        session_updates,
        filters={"id": payload.session_id, "tenant_id": payload.tenant_id},
    )
    applied_cfg = await service_db.rpc(
        "vos_apply_onboarding_data_to_tenant",
        {"p_session_id": payload.session_id},
    )
    return {"applied": True, "status": "applied", "tenant_config": applied_cfg}


@router.post("/internal/onboarding-escalate", dependencies=[Depends(verify_internal_webhook_secret)])
async def escalate_onboarding_midcall(
    payload: OnboardingEscalateWebhookPayload,
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Escalate an in-progress AI onboarding call to a live human representative."""
    cfg = get_voice_os_settings()
    session = await service_db.select_one(
        "vos_onboarding_sessions",
        filters={"id": payload.session_id, "tenant_id": payload.tenant_id},
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onboarding session not found")

    merged = dict(session.get("extracted_data") or {})
    merged.update(payload.partial_extracted_data or {})

    await service_db.update(
        "vos_onboarding_sessions",
        {
            "human_handoff_requested": True,
            "handoff_reason": payload.reason,
            "status": "awaiting_review",
            "extracted_data": merged,
        },
        filters={"id": payload.session_id, "tenant_id": payload.tenant_id},
    )

    queue_row = await service_db.insert(
        "vos_human_handoff_queue",
        {
            "tenant_id": payload.tenant_id,
            "onboarding_session_id": payload.session_id,
            "call_id": payload.call_id,
            "request_type": "onboarding_midcall_escalation",
            "priority": "urgent",
            "status": "pending",
            "target_phone_e164": payload.target_phone_e164,
            "livekit_room_name": payload.livekit_room_name,
            "context_summary": payload.reason,
        },
    )
    await voice_os_redis.publish(
        "events:human_handoff",
        {
            "event": "midcall_escalation",
            "queue_item_id": queue_row.get("id"),
            "tenant_id": payload.tenant_id,
            "onboarding_session_id": payload.session_id,
            "livekit_room_name": payload.livekit_room_name,
            "priority": "urgent",
            "reason": payload.reason,
        },
    )

    warm_transfer_triggered = False
    if cfg.admin_human_rep_phone_e164 and payload.livekit_room_name:
        try:
            await livekit_service.create_sip_participant(
                sip_trunk_id=cfg.telnyx_sip_trunk_id or "telnyx-outbound",
                sip_call_to=cfg.admin_human_rep_phone_e164,
                room_name=payload.livekit_room_name,
                participant_identity=f"human_rep_pstn_{payload.session_id[:6]}",
                participant_name="TeloxTech Onboarding Specialist",
                play_ringtone=True,
            )
            warm_transfer_triggered = True
        except Exception:
            warm_transfer_triggered = False

    return {
        "escalated": True,
        "queue_item": queue_row,
        "warm_transfer_triggered": warm_transfer_triggered,
    }


@router.post("/internal/lead-call-result", dependencies=[Depends(verify_internal_webhook_secret)])
async def record_lead_call_result(
    payload: LeadCallResultWebhookPayload,
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Save AI outbound lead qualification score, outcome, DNC opt-out, and release semaphore."""
    if str(payload.lead_id or "").startswith("sandbox-"):
        return {"ok": True, "sandbox": True, "call_outcome": payload.call_outcome}

    cfg = get_voice_os_settings()
    lead_updates: Dict[str, Any] = {
        "call_outcome": payload.call_outcome,
        "lead_score": payload.lead_score,
        "notes": payload.notes,
    }

    if payload.mark_dnc or payload.call_outcome == "dnc":
        lead_updates["dnc_flag"] = True
        lead_updates["status"] = "do_not_call"
        existing_dnc = await service_db.select(
            "vos_dnc_registry",
            filters={"tenant_id": payload.tenant_id, "phone_e164": payload.phone_e164},
            limit=1,
        )
        if not existing_dnc:
            await service_db.insert(
                "vos_dnc_registry",
                {
                    "tenant_id": payload.tenant_id,
                    "phone_e164": payload.phone_e164,
                    "reason": payload.dnc_reason or "Prospect opted out during AI outbound call",
                    "source": "ai_call_opt_out",
                },
            )
        await log_vos_audit_event(
            action="vos_lead_dnc_opt_out",
            target_table="vos_dnc_registry",
            target_id=payload.lead_id,
            tenant_id=payload.tenant_id,
            details={"phone_e164": payload.phone_e164, "reason": payload.dnc_reason},
            service_db=service_db,
        )
    elif payload.call_outcome in ("interested", "booked_meeting", "paid_deposit", "transferred_human"):
        lead_updates["status"] = "converted" if payload.call_outcome in ("booked_meeting", "paid_deposit") else "interested"
    elif payload.call_outcome == "not_interested":
        lead_updates["status"] = "not_interested"
    else:
        lead_updates["status"] = "approved_for_call"

    await service_db.update(
        "vos_leads",
        lead_updates,
        filters={"id": payload.lead_id, "tenant_id": payload.tenant_id},
    )

    if payload.call_id:
        minutes_billed = round(payload.duration_seconds / 60.0, 2)
        await service_db.update(
            "vos_calls",
            {
                "status": "voicemail" if payload.amd_result == "machine" else "completed",
                "tcpa_disclosure_played": payload.tcpa_disclosure_played,
                "amd_result": payload.amd_result,
                "handled_by": payload.handled_by or "ai_agent",
                "dtmf_inputs": payload.dtmf_inputs or [],
                "transcript": payload.transcript_turns or [],
                "duration_seconds": payload.duration_seconds,
                "estimated_cost_usd": round(minutes_billed * cfg.vos_sip_rate_per_minute_usd, 4),
                "ended_at": datetime.now(timezone.utc).isoformat(),
            },
            filters={"id": payload.call_id, "tenant_id": payload.tenant_id},
        )
        if minutes_billed > 0:
            tenant_cfg = await service_db.select_one("vos_tenant_configs", filters={"tenant_id": payload.tenant_id})
            if tenant_cfg:
                cur_used = float(tenant_cfg.get("minutes_used") or 0.0)
                await service_db.update(
                    "vos_tenant_configs",
                    {"minutes_used": round(cur_used + minutes_billed, 2)},
                    filters={"tenant_id": payload.tenant_id},
                )

    if payload.release_semaphore:
        client = await voice_os_redis._get_client()
        if client is not None:
            try:
                val = await client.decr("vos:outbound:active_calls")
                if int(val) < 0:
                    await client.set("vos:outbound:active_calls", 0)
            except Exception:
                pass

    return {"recorded": True, "dnc_marked": bool(payload.mark_dnc or payload.call_outcome == "dnc")}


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


@router.post("/internal/warm-transfer-linphone", dependencies=[Depends(verify_internal_webhook_secret)])
async def warm_transfer_to_linphone(
    payload: Dict[str, Any],
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Bridge the admin's Linphone mobile app (Ext 1001) live into an active LiveKit call room."""
    import os

    cfg = get_voice_os_settings()
    room_name = str(payload.get("room_name") or "").strip()
    tenant_id = str(payload.get("tenant_id") or "").strip() or None
    lead_id = str(payload.get("lead_id") or "").strip()
    lead_summary = str(payload.get("lead_summary") or "Hot lead warm transfer").strip()
    linphone_ext = str(os.getenv("LINPHONE_SIP_USER") or "1001").strip()

    if not room_name:
        raise HTTPException(status_code=400, detail="room_name is required for warm transfer")

    sip_trunk_id = (
        getattr(cfg, "telnyx_sip_trunk_id", "")
        or os.getenv("TELNYX_SIP_TRUNK_ID")
        or os.getenv("LIVEKIT_SIP_OUTBOUND_TRUNK_ID")
        or ""
    ).strip()
    sip_res: Dict[str, Any] = {}
    if sip_trunk_id:
        sip_res = await livekit_service.create_sip_participant(
            sip_trunk_id=sip_trunk_id,
            sip_call_to=linphone_ext,
            room_name=room_name,
            participant_identity="human_rep_linphone",
            participant_name="Human Closer (Linphone)",
        )

    await log_vos_audit_event(
        action="vos_linphone_warm_transfer_triggered",
        target_table="vos_leads",
        target_id=lead_id or room_name,
        tenant_id=tenant_id,
        details={
            "room_name": room_name,
            "linphone_ext": linphone_ext,
            "lead_summary": lead_summary[:300],
            "sip_dispatched": bool(sip_trunk_id),
        },
        service_db=service_db,
    )
    return {
        "transferred": True,
        "linphone_ext": linphone_ext,
        "room_name": room_name,
        "sip_participant": sip_res,
    }
