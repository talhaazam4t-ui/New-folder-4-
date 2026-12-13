"""Enterprise-only outbound AI calling campaigns with strict human-approval & script-revocation gates."""

from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.security import (
    VosAuthContext,
    get_request_ip,
    require_enterprise_tier,
)
from app.voice_os.core.supabase_client import get_user_supabase_client
from app.voice_os.schemas.models import (
    CampaignApproveRequest,
    CampaignCreateRequest,
    CampaignUpdateRequest,
    DestructiveConfirmRequest,
)

router = APIRouter(prefix="/campaigns", tags=["Voice OS Enterprise Campaigns"])


@router.get("/")
async def list_campaigns(
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """List tenant outbound campaigns via RLS."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.select(
        "vos_outreach_campaigns",
        filters={"tenant_id": str(auth.tenant_id)},
        order="created_at.desc",
        limit=100,
    )
    return {"items": rows, "count": len(rows)}


@router.get("/{campaign_id}")
async def get_campaign_detail(
    campaign_id: str,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Fetch a campaign with real SQL funnel counts from vos_leads."""
    user_db = get_user_supabase_client(auth.jwt_token)
    camp = await user_db.select_one(
        "vos_outreach_campaigns",
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    if not camp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")

    leads = await user_db.select(
        "vos_leads",
        columns="status,call_outcome,dnc_flag,attempt_count",
        filters={"tenant_id": str(auth.tenant_id), "campaign_id": campaign_id},
        limit=2000,
    )
    funnel = {
        "total_leads": len(leads),
        "approved_for_call": sum(1 for r in leads if r.get("status") == "approved_for_call"),
        "called": sum(1 for r in leads if int(r.get("attempt_count") or 0) > 0),
        "interested": sum(1 for r in leads if r.get("call_outcome") == "interested"),
        "booked_meeting": sum(1 for r in leads if r.get("call_outcome") == "booked_meeting"),
        "paid_deposit": sum(1 for r in leads if r.get("call_outcome") == "paid_deposit"),
        "dnc": sum(1 for r in leads if bool(r.get("dnc_flag")) or r.get("call_outcome") == "dnc"),
    }
    return {"campaign": camp, "funnel": funnel}


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_campaign(
    payload: CampaignCreateRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Create a new outbound campaign (forced to 'draft' until human approval)."""
    if payload.calling_window_start >= payload.calling_window_end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="calling_window_start must be earlier than calling_window_end",
        )
    user_db = get_user_supabase_client(auth.jwt_token)
    row = await user_db.insert(
        "vos_outreach_campaigns",
        {
            "tenant_id": auth.tenant_id,
            "name": payload.name,
            "niche_keyword": payload.niche_keyword,
            "location_query": payload.location_query,
            "calling_window_start": payload.calling_window_start,
            "calling_window_end": payload.calling_window_end,
            "daily_call_cap": payload.daily_call_cap,
            "script_prompt": payload.script_prompt,
            "status": "draft",
        },
    )
    await log_vos_audit_event(
        action="vos_campaign_created",
        target_table="vos_outreach_campaigns",
        target_id=str(row.get("id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"name": payload.name, "status": "draft"},
        ip_address=await get_request_ip(request),
    )
    return row


@router.patch("/{campaign_id}")
async def update_campaign(
    campaign_id: str,
    payload: CampaignUpdateRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Edit campaign parameters; editing script_prompt or offer_summary revokes approval."""
    user_db = get_user_supabase_client(auth.jwt_token)
    existing = await user_db.select_one(
        "vos_outreach_campaigns",
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")

    updates = payload.model_dump(exclude_none=True, mode="json")
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No update fields supplied")

    start_val = str(updates.get("calling_window_start") or existing.get("calling_window_start", "09:00:00"))
    end_val = str(updates.get("calling_window_end") or existing.get("calling_window_end", "17:30:00"))
    if start_val >= end_val:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="calling_window_start must be earlier than calling_window_end",
        )

    approval_revoked = False
    if (
        ("script_prompt" in updates or "offer_summary" in updates)
        and existing.get("status") in ("approved", "running", "paused")
    ):
        updates["status"] = "pending_human_approval"
        updates["approved_by_user_id"] = None
        updates["approved_at"] = None
        approval_revoked = True

    rows = await user_db.update(
        "vos_outreach_campaigns",
        updates,
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    await log_vos_audit_event(
        action="vos_campaign_updated",
        target_table="vos_outreach_campaigns",
        target_id=campaign_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"updated_fields": sorted(updates.keys()), "approval_revoked": approval_revoked},
        ip_address=await get_request_ip(request),
    )
    return rows[0] if rows else existing


@router.post("/{campaign_id}/submit-approval")
@router.post("/{campaign_id}/submit-for-approval")
async def submit_campaign_for_approval(
    campaign_id: str,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Move a draft campaign into pending_human_approval."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.update(
        "vos_outreach_campaigns",
        {"status": "pending_human_approval"},
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    return rows[0]


@router.post("/{campaign_id}/approve")
async def approve_campaign(
    campaign_id: str,
    payload: CampaignApproveRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Human compliance approval gate: records approved_by_user_id and approved_at."""
    user_db = get_user_supabase_client(auth.jwt_token)
    approved_at = datetime.now(timezone.utc).isoformat()
    rows = await user_db.update(
        "vos_outreach_campaigns",
        {
            "status": "approved",
            "approved_by_user_id": auth.user_id,
            "approved_at": approved_at,
        },
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    await log_vos_audit_event(
        action="vos_campaign_human_approved",
        target_table="vos_outreach_campaigns",
        target_id=campaign_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"confirm_compliance": payload.confirm_compliance, "notes": payload.notes},
        ip_address=await get_request_ip(request),
    )
    return rows[0]


@router.post("/{campaign_id}/start")
async def start_campaign(
    campaign_id: str,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Start dialing ONLY when human approval exists and at least one lead is approved_for_call."""
    user_db = get_user_supabase_client(auth.jwt_token)
    camp = await user_db.select_one(
        "vos_outreach_campaigns",
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    if not camp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")

    if not camp.get("approved_by_user_id") or not camp.get("approved_at") or camp.get("status") not in ("approved", "paused", "running"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign must receive explicit human approval before starting",
        )

    approved_leads = await user_db.select(
        "vos_leads",
        columns="id",
        filters={"tenant_id": str(auth.tenant_id), "campaign_id": campaign_id, "status": "approved_for_call", "dnc_flag": "false"},
        limit=1,
    )
    if not approved_leads:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign requires at least one lead with status='approved_for_call' before starting",
        )

    rows = await user_db.update(
        "vos_outreach_campaigns",
        {"status": "running"},
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    await log_vos_audit_event(
        action="vos_campaign_started",
        target_table="vos_outreach_campaigns",
        target_id=campaign_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        ip_address=await get_request_ip(request),
    )
    return rows[0] if rows else camp


@router.post("/{campaign_id}/pause")
async def pause_campaign(
    campaign_id: str,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Immediately pause an active outbound campaign."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.update(
        "vos_outreach_campaigns",
        {"status": "paused"},
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    await log_vos_audit_event(
        action="vos_campaign_paused",
        target_table="vos_outreach_campaigns",
        target_id=campaign_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        ip_address=await get_request_ip(request),
    )
    return rows[0]


@router.delete("/{campaign_id}")
async def delete_campaign(
    campaign_id: str,
    request: Request,
    confirmation: DestructiveConfirmRequest = Body(...),
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Pause and delete a campaign after explicit destructive confirmation."""
    user_db = get_user_supabase_client(auth.jwt_token)
    await user_db.update(
        "vos_outreach_campaigns",
        {"status": "paused"},
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    deleted = await user_db.delete(
        "vos_outreach_campaigns",
        filters={"id": campaign_id, "tenant_id": str(auth.tenant_id)},
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    await log_vos_audit_event(
        action="vos_campaign_deleted",
        target_table="vos_outreach_campaigns",
        target_id=campaign_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"reason": confirmation.reason},
        ip_address=await get_request_ip(request),
    )
    return {"deleted": True, "campaign_id": campaign_id}
