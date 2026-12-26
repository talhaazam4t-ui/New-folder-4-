"""Secure Manual Dialer & Live Call Control Router (app_metadata.tenant_id enforced)."""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Literal, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

router = APIRouter(tags=["Voice OS Manual Dialer"])

E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")
DTMF_RE = re.compile(r"^[0-9*#]+$")

DispositionEnum = Literal[
    "booked",
    "callback",
    "follow_up",
    "voicemail",
    "not_interested",
    "dnc",
    "no_answer",
]


class ManualDialRequest(BaseModel):
    to_number: str = Field(..., min_length=8, max_length=20)
    lead_id: Optional[str] = None
    dial_mode: Literal["manual_browser", "manual_bridge", "ai_agent"] = "manual_browser"
    caller_id: Optional[str] = None


class CallControlRequest(BaseModel):
    action: Literal["mute", "unmute", "hold", "unhold", "dtmf", "pause_recording", "resume_recording", "hangup"]
    digit: Optional[str] = None


class WhisperRequest(BaseModel):
    hint: str = Field(..., min_length=1, max_length=500)


class DispositionRequest(BaseModel):
    disposition: DispositionEnum
    notes: Optional[str] = Field(default=None, max_length=2000)
    remote_number: Optional[str] = None


class DraftActionRequest(BaseModel):
    action: Literal["approve", "reject"] = "approve"


def _is_dry_run() -> bool:
    return os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes")


def _sb_headers() -> Dict[str, str]:
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    return {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": "application/json",
    }


async def verify_operator_jwt(
    authorization: str = Header(default=""),
    x_tenant_id: Optional[str] = Header(default=None, alias="X-Tenant-ID"),
) -> Dict[str, str]:
    """Verify Supabase Bearer JWT (/auth/v1/user) or TaloxTech app JWT with tenant_id resolution."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer JWT")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Empty Bearer JWT")

    sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    sb_anon = os.getenv("SUPABASE_ANON_KEY", "")
    if not sb_url or not sb_anon:
        raise HTTPException(status_code=500, detail="Supabase auth configuration missing")

    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(
            f"{sb_url}/auth/v1/user",
            headers={"Authorization": f"Bearer {token}", "apikey": sb_anon},
        )
    if resp.status_code == 200:
        user_data = resp.json()
        app_meta = user_data.get("app_metadata") or {}
        tenant_id = str(app_meta.get("tenant_id") or "").strip()
        if not tenant_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing app_metadata.tenant_id claim")
        return {"user_id": str(user_data.get("id") or ""), "tenant_id": tenant_id, "email": str(user_data.get("email") or "")}

    # Fallback: verify native TaloxTech /api/v1/auth/login JWT
    try:
        from app.config import settings as app_settings
        from app.core.security import decode_access_token
        app_payload = decode_access_token(token)
    except Exception:
        app_payload = None

    if not app_payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired JWT")

    email = str(app_payload.get("email") or "").strip().lower()
    sole_admins = {e.strip().lower() for e in getattr(app_settings, "super_admin_emails", [])}
    is_super_admin = bool(app_payload.get("is_super_admin")) or (email in sole_admins)
    app_meta = app_payload.get("app_metadata") or {}
    tenant_id = str(
        (x_tenant_id if (is_super_admin and x_tenant_id) else "")
        or app_payload.get("tenant_id")
        or app_meta.get("tenant_id")
        or ""
    ).strip()

    if not tenant_id and is_super_admin:
        try:
            lead_rows = await _sb_select("vos_leads", {"select": "tenant_id", "limit": "1"})
            if lead_rows:
                tenant_id = str(lead_rows[0].get("tenant_id") or "").strip()
        except Exception:
            tenant_id = ""
        if not tenant_id:
            try:
                rows = await _sb_select("vos_tenants", {"select": "id", "order": "created_at.asc", "limit": "1"})
                if rows:
                    tenant_id = str(rows[0].get("id") or "").strip()
            except Exception:
                tenant_id = ""
        if not tenant_id:
            try:
                rows = await _sb_select("tenants", {"select": "id", "order": "created_at.asc", "limit": "1"})
                if rows:
                    tenant_id = str(rows[0].get("id") or "").strip()
            except Exception:
                tenant_id = ""

    if not tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing app_metadata.tenant_id claim")
    return {"user_id": str(app_payload.get("sub") or ""), "tenant_id": tenant_id, "email": email, "is_super_admin": "true" if is_super_admin else "false"}


async def _sb_select(table: str, params: Dict[str, str]) -> list[Dict[str, Any]]:
    sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{sb_url}/rest/v1/{table}", params=params, headers=_sb_headers())
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Supabase select {table} failed")
    return resp.json()


async def _sb_upsert(table: str, payload: Dict[str, Any], on_conflict: Optional[str] = None) -> None:
    sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    url = f"{sb_url}/rest/v1/{table}" + (f"?on_conflict={on_conflict}" if on_conflict else "")
    headers = {**_sb_headers(), "Prefer": "resolution=merge-duplicates,return=minimal"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
    if resp.status_code not in (200, 201, 204):
        raise HTTPException(status_code=502, detail=f"Supabase upsert {table} failed")


async def _sb_patch(table: str, params: Dict[str, str], payload: Dict[str, Any]) -> None:
    sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    headers = {**_sb_headers(), "Prefer": "return=minimal"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.patch(f"{sb_url}/rest/v1/{table}", params=params, json=payload, headers=headers)
    if resp.status_code not in (200, 204):
        raise HTTPException(status_code=502, detail=f"Supabase update {table} failed")


async def _assert_call_ownership(call_id: str, tenant_id: str, *, allow_unassigned: bool = False) -> Dict[str, Any]:
    rows = await _sb_select("call_recordings", {"call_id": f"eq.{call_id}", "select": "*", "limit": "1"})
    if not rows:
        raise HTTPException(status_code=404, detail="Call not found")
    rec = rows[0]
    rec_tenant = str(rec.get("tenant_id") or "")
    if rec_tenant != tenant_id and not (allow_unassigned and rec_tenant == "unassigned"):
        raise HTTPException(status_code=403, detail="Cross-tenant call access forbidden")
    return rec


@router.get("/dialer/workspace")
async def get_dialer_workspace_data(
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    """Load live tenant leads, recordings, turns, HITL drafts, config & funnel metrics for 4-Zone UI."""
    tenant_id = auth["tenant_id"]
    cfg_rows = await _sb_select("tenant_voice_config", {"tenant_id": f"eq.{tenant_id}", "limit": "1"})
    t_cfg = cfg_rows[0] if cfg_rows else {}

    leads = await _sb_select(
        "vos_leads",
        {
            "tenant_id": f"eq.{tenant_id}",
            "order": "created_at.desc",
            "limit": "25",
            "select": "id,business_name,phone_e164,city,category,website_summary,status,attempt_count",
        },
    )
    recordings = await _sb_select(
        "call_recordings",
        {
            "tenant_id": f"eq.{tenant_id}",
            "storage_path": "not.like.pending/%",
            "order": "recorded_at.desc",
            "limit": "20",
            "select": "call_id,source_mode,direction,remote_number,duration_sec,disposition,recorded_at",
        },
    )
    unassigned_recs = await _sb_select(
        "call_recordings",
        {
            "tenant_id": "eq.unassigned",
            "storage_path": "not.like.pending/%",
            "order": "recorded_at.desc",
            "limit": "15",
            "select": "call_id,source_mode,direction,remote_number,duration_sec,disposition,recorded_at",
        },
    )
    seen_ids = {r.get("call_id") for r in recordings}
    for ur in unassigned_recs:
        if ur.get("call_id") not in seen_ids:
            recordings.append(ur)
    recordings.sort(key=lambda r: str(r.get("recorded_at") or ""), reverse=True)
    recordings = recordings[:25]
    drafts = await _sb_select(
        "post_call_drafts",
        {
            "tenant_id": f"eq.{tenant_id}",
            "order": "created_at.desc",
            "limit": "20",
            "select": "id,call_id,channel,recipient,subject,body,status",
        },
    )
    funnel = await _sb_select(
        "v_outbound_funnel_metrics",
        {"tenant_id": f"eq.{tenant_id}", "order": "call_date.desc", "limit": "1"},
    )
    return {
        "success": True,
        "data": {
            "dry_run": _is_dry_run(),
            "config": {
                "campaigns_paused": bool(t_cfg.get("campaigns_paused", False)),
                "daily_call_cap": int(t_cfg.get("daily_call_cap", 50)),
                "caller_id_numbers": t_cfg.get("caller_id_numbers") or [],
            },
            "leads": leads,
            "recordings": recordings,
            "drafts": drafts,
            "funnel": funnel[0] if funnel else None,
        },
    }


@router.get("/recordings/{call_id}/playback-url")
async def get_recording_playback_url(
    call_id: str,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    """Generate a 300s signed Supabase Storage playback URL scoped to the authenticated tenant."""
    rec = await _assert_call_ownership(
        call_id,
        auth["tenant_id"],
        allow_unassigned=(auth.get("is_super_admin") == "true"),
    )
    bucket = str(rec.get("storage_bucket") or os.getenv("STORAGE_BUCKET", "call-recordings")).strip()
    path = str(rec.get("storage_path") or "").strip().lstrip("/")
    if not path or path.startswith("pending/"):
        raise HTTPException(status_code=404, detail="Recording audio is still pending or unavailable")

    sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    async with httpx.AsyncClient(timeout=10.0) as client:
        sign_resp = await client.post(
            f"{sb_url}/storage/v1/object/sign/{bucket}/{path}",
            headers=_sb_headers(),
            json={"expiresIn": 300},
        )
    if sign_resp.status_code != 200:
        raise HTTPException(status_code=502, detail="Failed to sign recording playback URL")
    signed_rel = str(sign_resp.json().get("signedURL") or sign_resp.json().get("signedUrl") or "").strip()
    if not signed_rel:
        raise HTTPException(status_code=502, detail="Empty signed playback URL")
    if signed_rel.startswith("http://") or signed_rel.startswith("https://"):
        full_url = signed_rel
    else:
        prefix = "/storage/v1" if not signed_rel.startswith("/storage/v1") else ""
        full_url = f"{sb_url}{prefix}{signed_rel if signed_rel.startswith('/') else '/' + signed_rel}"
    return {
        "success": True,
        "data": {
            "call_id": call_id,
            "signed_url": full_url,
            "duration_sec": rec.get("duration_sec"),
        },
    }


@router.post("/calls/manual/dial")
async def manual_dial_call(
    payload: ManualDialRequest,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    if not E164_RE.match(payload.to_number.strip()):
        raise HTTPException(status_code=400, detail="Invalid E.164 phone number (expected +14155550199)")

    tenant_id = auth["tenant_id"]
    to_number = payload.to_number.strip()

    # Check DNC suppression
    dnc_rows = await _sb_select("dnc_list", {"tenant_id": f"eq.{tenant_id}", "phone": f"eq.{to_number}", "limit": "1"})
    if dnc_rows:
        raise HTTPException(status_code=409, detail="Number is on tenant DNC suppression list")

    # Check tenant_voice_config caps & pause flag
    cfg_rows = await _sb_select("tenant_voice_config", {"tenant_id": f"eq.{tenant_id}", "limit": "1"})
    t_cfg = cfg_rows[0] if cfg_rows else {}
    if bool(t_cfg.get("campaigns_paused", False)):
        raise HTTPException(status_code=409, detail="Tenant outbound campaigns are emergency-paused")

    daily_cap = int(t_cfg.get("daily_call_cap", 50))
    today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    today_rows = await _sb_select(
        "call_recordings",
        {"tenant_id": f"eq.{tenant_id}", "recorded_at": f"gte.{today_prefix}", "select": "id"},
    )
    if daily_cap >= 0 and len(today_rows) >= daily_cap:
        raise HTTPException(status_code=429, detail="Daily call cap reached for tenant")

    call_id = f"man_{uuid.uuid4().hex[:16]}"
    room_name = f"manual-{tenant_id[:12]}-{call_id}"

    if _is_dry_run():
        return {
            "dry_run": True,
            "simulated": True,
            "call_id": call_id,
            "room_name": room_name,
            "dial_mode": payload.dial_mode,
            "to_number": to_number,
        }

    caller_id = payload.caller_id or os.getenv("SIGNALWIRE_OUTBOUND_CALLER_ID", "")
    await _sb_upsert(
        "call_recordings",
        {
            "tenant_id": tenant_id,
            "call_id": call_id,
            "direction": "outbound",
            "source_mode": payload.dial_mode,
            "remote_number": to_number,
            "local_number": caller_id or None,
            "storage_backend": os.getenv("STORAGE_BACKEND", "supabase"),
            "storage_bucket": os.getenv("STORAGE_BUCKET", "call-recordings"),
            "storage_path": f"pending/{call_id}.wav",
        },
        on_conflict="call_id",
    )

    if payload.dial_mode in ("manual_browser", "ai_agent"):
        from app.voice_os.services.livekit_service import livekit_service

        is_ai = payload.dial_mode == "ai_agent"
        target_room = f"ai-{tenant_id[:12]}-{call_id}" if is_ai else room_name
        room_meta: Dict[str, Any] = {
            "tenant_id": tenant_id,
            "call_id": call_id,
            "source_mode": payload.dial_mode,
            "direction": "outbound",
            "call_type": "outbound_lead" if is_ai else "manual",
            "lead_phone_e164": to_number,
        }
        if is_ai:
            room_meta["business_name"] = "TeloxTech"
            room_meta["lead_id"] = payload.lead_id or call_id
            room_meta["offer_summary"] = (
                "24/7 AI Call Receptionist — answers every call in under 1 second, "
                "qualifies callers, and books appointments automatically"
            )
            room_meta["allowed_fact_sheet"] = {
                "service": "TeloxTech 24/7 AI Call Receptionist",
                "starter_price": "$199/month",
                "pro_price": "$299/month",
                "setup_fee": "$0 setup fee",
                "trial_offer": "7-day risk-free live test",
            }
            if payload.lead_id:
                try:
                    lead_rows = await _sb_select(
                        "vos_leads",
                        {
                            "id": f"eq.{payload.lead_id}",
                            "tenant_id": f"eq.{tenant_id}",
                            "select": "business_name,city,category,website_summary",
                            "limit": "1",
                        },
                    )
                    if lead_rows:
                        lr = lead_rows[0]
                        room_meta["lead_business_name"] = lr.get("business_name") or "your business"
                        room_meta["lead_city"] = lr.get("city") or "your area"
                        room_meta["lead_category"] = lr.get("category") or "local service"
                        if lr.get("website_summary"):
                            room_meta["lead_website_summary"] = lr.get("website_summary")
                except Exception:
                    pass
            # Attach live Admin-saved Outbound Playbook Box override (matching lead_category) if configured
            try:
                from app.voice_os.services.prompt_compiler import (
                    OutboundPlaybookBoxes,
                    compile_outbound_playbook,
                )

                cat_q = str(room_meta.get("lead_category") or "").lower()
                pb_rows = await _sb_select("outbound_playbook_boxes", {"active": "eq.true", "limit": "50"})
                best_row = None
                best_score = 0
                for pb in pb_rows:
                    kws = [str(k).lower() for k in (pb.get("keywords") or [])]
                    slug_l = str(pb.get("niche_slug") or "").lower()
                    score = sum(2 for kw in kws if kw and kw in cat_q)
                    if slug_l and slug_l.replace("_", " ") in cat_q:
                        score += 3
                    if score > best_score:
                        best_score = score
                        best_row = pb
                if best_row is not None:
                    compiled_pb = compile_outbound_playbook(OutboundPlaybookBoxes.model_validate(best_row))
                    room_meta["outbound_playbook_override"] = compiled_pb
                    if compiled_pb.get("rate_card"):
                        room_meta["allowed_fact_sheet"] = {
                            "service": "TeloxTech 24/7 AI Call Receptionist",
                            **compiled_pb["rate_card"],
                        }
            except Exception:
                pass

        await livekit_service.create_room(
            name=target_room,
            metadata=json.dumps(room_meta),
        )
        trunk_id = os.getenv("LIVEKIT_SIP_OUTBOUND_TRUNK_ID", "").strip()
        if not trunk_id:
            try:
                out_trunks = await livekit_service._twirp_post("SIP", "ListSIPOutboundTrunk", {})
                items = list(out_trunks.get("items") or [])
                if items:
                    trunk_id = str(items[0].get("sip_trunk_id") or items[0].get("sipTrunkId") or "").strip()
            except Exception:
                trunk_id = ""
        if trunk_id:
            await livekit_service.create_sip_participant(
                sip_trunk_id=trunk_id,
                sip_call_to=to_number,
                room_name=target_room,
                participant_identity=f"pstn_{call_id}",
                participant_name=to_number,
                headers={
                    "X-Telox-Tenant-ID": tenant_id,
                    "X-Telox-Call-ID": call_id,
                    "X-Telox-Source-Mode": payload.dial_mode,
                },
            )
        else:
            # Fallback to Asterisk ARI outbound leg into [to-signalwire-outbound] with stereo MixMonitor
            ari_url = os.getenv("ASTERISK_ARI_URL", "http://127.0.0.1:8089").rstrip("/")
            ari_user = os.getenv("ASTERISK_ARI_USER", "telox_ari")
            ari_pass = os.getenv("ASTERISK_ARI_PASS", "")
            if ari_pass:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    ari_resp = await client.post(
                        f"{ari_url}/ari/channels",
                        auth=(ari_user, ari_pass),
                        json={
                            "endpoint": f"PJSIP/{to_number}@signalwire-endpoint",
                            "extension": to_number,
                            "context": "to-signalwire-outbound",
                            "priority": 1,
                            "callerId": caller_id or os.getenv("SIGNALWIRE_OUTBOUND_CALLER_ID", "+12056099466"),
                            "variables": {"TENANT_ID": tenant_id, "CALL_ID": call_id, "SOURCE_MODE": payload.dial_mode},
                        },
                    )
                    if ari_resp.status_code not in (200, 201):
                        raise HTTPException(status_code=502, detail=f"Asterisk ARI outbound dial failed ({ari_resp.status_code})")

        token = livekit_service.mint_access_token(
            room_name=target_room,
            identity=f"operator_{auth['user_id'][:12]}",
            can_publish=not is_ai,
            can_subscribe=True,
        )
        return {
            "success": True,
            "data": {
                "dry_run": False,
                "call_id": call_id,
                "room_name": target_room,
                "dial_mode": payload.dial_mode,
                "livekit_url": os.getenv("LIVEKIT_URL", ""),
                "operator_token": token,
            },
        }

    # manual_bridge: Asterisk ARI rings OPERATOR_PJSIP_ENDPOINT (Linphone) and bridges into [to-signalwire-outbound]
    ari_url = os.getenv("ASTERISK_ARI_URL", "http://127.0.0.1:8088").rstrip("/")
    ari_user = os.getenv("ASTERISK_ARI_USER", "teloxtech")
    ari_pass = os.getenv("ASTERISK_ARI_PASS", "")
    op_endpoint = os.getenv("OPERATOR_PJSIP_ENDPOINT", "PJSIP/1001")
    async with httpx.AsyncClient(timeout=10.0) as client:
        ari_resp = await client.post(
            f"{ari_url}/ari/channels",
            auth=(ari_user, ari_pass),
            json={
                "endpoint": op_endpoint,
                "extension": to_number,
                "context": "to-signalwire-outbound",
                "priority": 1,
                "callerId": caller_id,
                "variables": {"TENANT_ID": tenant_id, "CALL_ID": call_id, "SOURCE_MODE": "manual_bridge"},
            },
        )
        if ari_resp.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail="Asterisk ARI bridge failed")
    return {
        "success": True,
        "data": {"dry_run": False, "call_id": call_id, "dial_mode": "manual_bridge", "bridged_to": op_endpoint},
    }


@router.post("/calls/{call_id}/control")
async def control_live_call(
    call_id: str,
    payload: CallControlRequest,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    await _assert_call_ownership(call_id, auth["tenant_id"])
    if payload.action == "dtmf" and (not payload.digit or not DTMF_RE.match(payload.digit)):
        raise HTTPException(status_code=400, detail="Invalid DTMF digit (allowed: 0-9, *, #)")
    return {"ok": True, "call_id": call_id, "action": payload.action, "dry_run": _is_dry_run()}


@router.post("/calls/{call_id}/takeover")
async def takeover_live_call(
    call_id: str,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    await _assert_call_ownership(call_id, auth["tenant_id"])
    return {"ok": True, "call_id": call_id, "handled_by": "human_operator", "dry_run": _is_dry_run()}


@router.post("/calls/{call_id}/whisper")
async def whisper_to_ai_agent(
    call_id: str,
    payload: WhisperRequest,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    await _assert_call_ownership(call_id, auth["tenant_id"])
    return {"ok": True, "call_id": call_id, "whisper_queued": True, "dry_run": _is_dry_run()}


@router.post("/calls/{call_id}/disposition")
async def set_call_disposition(
    call_id: str,
    payload: DispositionRequest,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    rec = await _assert_call_ownership(
        call_id,
        auth["tenant_id"],
        allow_unassigned=(auth.get("is_super_admin") == "true"),
    )
    await _sb_patch(
        "call_recordings",
        {"call_id": f"eq.{call_id}", "tenant_id": f"eq.{auth['tenant_id']}"},
        {"disposition": payload.disposition, "operator_notes": payload.notes},
    )
    dnc_added = False
    if payload.disposition == "dnc":
        phone = str(payload.remote_number or rec.get("remote_number") or "").strip()
        if E164_RE.match(phone):
            await _sb_upsert(
                "dnc_list",
                {"tenant_id": auth["tenant_id"], "phone": phone, "reason": payload.notes or "Operator DNC", "source": "operator"},
                on_conflict="tenant_id,phone",
            )
            dnc_added = True
    return {"ok": True, "call_id": call_id, "disposition": payload.disposition, "dnc_added": dnc_added}


@router.post("/campaigns/emergency-pause")
async def toggle_emergency_pause(
    paused: bool = True,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    await _sb_upsert(
        "tenant_voice_config",
        {"tenant_id": auth["tenant_id"], "campaigns_paused": paused},
        on_conflict="tenant_id",
    )
    return {"ok": True, "tenant_id": auth["tenant_id"], "campaigns_paused": paused}


@router.post("/drafts/{draft_id}/approve")
async def approve_or_reject_draft(
    draft_id: str,
    payload: DraftActionRequest,
    auth: Dict[str, str] = Depends(verify_operator_jwt),
) -> Dict[str, Any]:
    rows = await _sb_select("post_call_drafts", {"id": f"eq.{draft_id}", "select": "*", "limit": "1"})
    if not rows:
        raise HTTPException(status_code=404, detail="Draft not found")
    if str(rows[0].get("tenant_id") or "") != auth["tenant_id"]:
        raise HTTPException(status_code=403, detail="Cross-tenant draft access forbidden")

    new_status = "rejected" if payload.action == "reject" else ("approved" if _is_dry_run() else "sent")
    await _sb_patch(
        "post_call_drafts",
        {"id": f"eq.{draft_id}", "tenant_id": f"eq.{auth['tenant_id']}"},
        {"status": new_status, "approved_by": auth["email"] or auth["user_id"]},
    )
    return {"ok": True, "draft_id": draft_id, "status": new_status, "dry_run": _is_dry_run()}
