"""Enterprise-only outbound AI calling campaigns with strict human-approval gates."""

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


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_campaign(
    payload: CampaignCreateRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Create a new outbound campaign (forced to 'draft' until human approval)."""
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


@router.post("/{campaign_id}/submit-approval")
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


@router.delete("/{campaign_id}")
async def delete_campaign(
    campaign_id: str,
    request: Request,
    confirmation: DestructiveConfirmRequest = Body(...),
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Delete a campaign after explicit destructive confirmation."""
    user_db = get_user_supabase_client(auth.jwt_token)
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
