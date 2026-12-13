"""Inbound DID lookup & tenant routing decisions for Asterisk / LiveKit SIP."""

import uuid
from typing import Any, Dict, Optional

from fastapi import HTTPException, status

from app.voice_os.core.supabase_client import SupabaseRestClient, get_service_supabase_client


def _normalize_e164(raw: str) -> str:
    cleaned = raw.strip().replace(" ", "").replace("-", "")
    if not cleaned.startswith("+") and cleaned.isdigit():
        return f"+{cleaned}"
    return cleaned


async def resolve_inbound_did_route(
    *,
    callee_e164: str,
    caller_e164: str,
    sip_call_id: Optional[str] = None,
    service_db: Optional[SupabaseRestClient] = None,
) -> Dict[str, Any]:
    """Resolve an inbound PSTN DID to LiveKit room or human SIP forward instructions."""
    db = service_db or get_service_supabase_client()
    normalized_did = _normalize_e164(callee_e164)
    normalized_caller = _normalize_e164(caller_e164)

    number = await db.select_one(
        "vos_phone_numbers",
        columns="*",
        filters={"e164_number": normalized_did, "is_active": "true"},
    )
    if not number or not number.get("tenant_id"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DID_NOT_FOUND", "message": f"No active tenant assigned to DID {normalized_did}"},
        )

    tenant_id = str(number["tenant_id"])
    tenant_cfg = await db.select_one(
        "vos_tenant_configs",
        columns="*",
        filters={"tenant_id": tenant_id},
    )
    if not tenant_cfg or tenant_cfg.get("status") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_INACTIVE", "message": "Tenant voice service is inactive or suspended"},
        )

    if number.get("assigned_engine") != "open_source":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DID_ASSIGNED_TO_RETELL", "message": "DID is routed via legacy Retell engine"},
        )

    minutes_used = float(tenant_cfg.get("minutes_used") or 0)
    minute_limit = int(tenant_cfg.get("monthly_minute_limit") or 0)
    if minute_limit > 0 and minutes_used >= minute_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "MINUTE_QUOTA_EXCEEDED", "message": "Tenant monthly voice minute limit reached"},
        )

    active_mode = tenant_cfg.get("active_mode") or "ai_agent"
    fallback_phone = tenant_cfg.get("human_fallback_phone_e164")
    if active_mode == "human_rep" and fallback_phone:
        call_row = await db.insert(
            "vos_calls",
            {
                "tenant_id": tenant_id,
                "phone_number_id": number["id"],
                "voice_provider": "open_source",
                "direction": "inbound",
                "caller_e164": normalized_caller,
                "callee_e164": normalized_did,
                "handled_by": "human_rep",
                "sip_call_id": sip_call_id,
                "status": "ringing",
            },
        )
        return {
            "action": "sip_forward",
            "call_id": call_row.get("id"),
            "tenant_id": tenant_id,
            "forward_to_e164": fallback_phone,
        }

    room_name = f"vos-{tenant_id[:8]}-{uuid.uuid4().hex[:10]}"
    call_row = await db.insert(
        "vos_calls",
        {
            "tenant_id": tenant_id,
            "phone_number_id": number["id"],
            "voice_provider": "open_source",
            "direction": "inbound",
            "caller_e164": normalized_caller,
            "callee_e164": normalized_did,
            "handled_by": "ai_agent",
            "livekit_room_name": room_name,
            "sip_call_id": sip_call_id,
            "status": "ringing",
        },
    )

    return {
        "action": "livekit_room",
        "call_id": call_row.get("id"),
        "tenant_id": tenant_id,
        "livekit_room_name": room_name,
        "room_metadata": {
            "tenant_id": tenant_id,
            "call_id": call_row.get("id"),
            "call_type": "inbound",
            "active_mode": active_mode,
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
            "human_fallback_phone_e164": fallback_phone,
        },
    }
