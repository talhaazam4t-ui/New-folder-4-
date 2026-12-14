"""Enterprise-only Open-Source Lead Discovery, Manual/CSV Import & DNC Registry API."""

import csv
import io
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.security import (
    VosAuthContext,
    get_request_ip,
    get_service_db,
    require_enterprise_tier,
)
from app.voice_os.core.supabase_client import SupabaseRestClient, get_user_supabase_client
from app.voice_os.schemas.models import (
    DncCreateRequest,
    HuntUsaHotClientsRequest,
    LeadApproveAndCallRequest,
    LeadBulkApproveRequest,
    LeadDiscoverRequest,
    LeadManualCreateRequest,
    LeadUpdateRequest,
)
from app.voice_os.services.gmaps_scraper_client import gmaps_scraper_client
from app.voice_os.services.hot_lead_bridge import (
    build_personalized_call_brief,
    generate_usa_hot_client_prompt,
)
from app.voice_os.services.livekit_service import livekit_service
from lead_engine.osm_taxonomy import resolve_osm_tags
from lead_engine.web_enricher import normalize_phone_e164

router = APIRouter(prefix="/leads", tags=["Voice OS Enterprise Leads"])


async def _is_phone_suppressed(user_db: Any, tenant_id: str, phone_e164: str) -> bool:
    rows = await user_db.select("vos_dnc_registry", filters={"phone_e164": phone_e164}, limit=20)
    return any(r.get("tenant_id") in (None, tenant_id) for r in rows)


@router.post("/discover", status_code=status.HTTP_202_ACCEPTED)
async def enqueue_osm_discovery(
    payload: LeadDiscoverRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Queue an async OpenStreetMap Overpass + ethical website enrichment discovery job."""
    user_db = get_user_supabase_client(auth.jwt_token)
    tags = resolve_osm_tags(payload.niche_keyword)
    job = await user_db.insert(
        "vos_lead_discovery_jobs",
        {
            "tenant_id": auth.tenant_id,
            "campaign_id": payload.campaign_id,
            "niche_keyword": payload.niche_keyword,
            "osm_tags": tags,
            "location_query": payload.location_query,
            "radius_meters": payload.radius_meters,
            "max_results": payload.max_results,
            "enrich_websites": payload.enrich_websites,
            "status": "queued",
            "created_by_user_id": auth.user_id,
        },
    )
    queued = await voice_os_redis.rpush(
        "queue:lead_discovery",
        {"job_id": job.get("id"), "tenant_id": auth.tenant_id},
    )
    await log_vos_audit_event(
        action="vos_lead_discovery_queued",
        target_table="vos_lead_discovery_jobs",
        target_id=str(job.get("id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"niche": payload.niche_keyword, "location": payload.location_query, "queued": queued},
        ip_address=await get_request_ip(request),
    )
    return {"job": job, "queued": queued}


@router.get("/discovery-jobs")
async def list_discovery_jobs(
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """List lead discovery jobs for the authenticated Enterprise tenant."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.select(
        "vos_lead_discovery_jobs",
        filters={"tenant_id": str(auth.tenant_id)},
        order="created_at.desc",
        limit=50,
    )
    return {"items": rows, "count": len(rows)}


@router.get("/discovery-jobs/{job_id}")
async def get_discovery_job(
    job_id: str,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Poll status and counts for a discovery job."""
    user_db = get_user_supabase_client(auth.jwt_token)
    job = await user_db.select_one(
        "vos_lead_discovery_jobs",
        filters={"id": job_id, "tenant_id": str(auth.tenant_id)},
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Discovery job not found")
    return job


@router.get("/")
async def list_leads(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    campaign_id: Optional[str] = Query(default=None),
    dnc_flag: Optional[bool] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """List tenant leads via strict RLS."""
    user_db = get_user_supabase_client(auth.jwt_token)
    filters: Dict[str, str] = {"tenant_id": str(auth.tenant_id)}
    if status_filter:
        filters["status"] = status_filter
    if campaign_id:
        filters["campaign_id"] = campaign_id
    if dnc_flag is not None:
        filters["dnc_flag"] = "true" if dnc_flag else "false"
    rows = await user_db.select(
        "vos_leads",
        filters=filters,
        order="created_at.desc",
        limit=limit,
        offset=offset,
    )
    return {"items": rows, "count": len(rows)}


@router.post("/manual", status_code=status.HTTP_201_CREATED)
async def create_manual_lead(
    payload: LeadManualCreateRequest,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Add a single manual lead (always saved as status='new', respecting DNC registry)."""
    phone_e164 = normalize_phone_e164(payload.phone_raw, payload.default_region)
    if not phone_e164:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid phone number")
    user_db = get_user_supabase_client(auth.jwt_token)
    if await _is_phone_suppressed(user_db, str(auth.tenant_id), phone_e164):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Phone number is on the DNC registry")
    return await user_db.insert(
        "vos_leads",
        {
            "tenant_id": auth.tenant_id,
            "campaign_id": payload.campaign_id,
            "business_name": payload.business_name,
            "phone_e164": phone_e164,
            "email": str(payload.email) if payload.email else None,
            "website_url": payload.website_url,
            "city": payload.city,
            "state_or_country": payload.state_or_country,
            "category": payload.category,
            "source": "manual",
            "status": "new",
            "dnc_flag": False,
            "notes": payload.notes,
        },
    )


@router.post("/import-csv")
async def import_leads_csv(
    file: UploadFile = File(...),
    campaign_id: Optional[str] = Query(default=None),
    default_region: str = Query(default="US"),
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Import CSV leads with E.164 normalization and DNC filtering (saved strictly as status='new')."""
    raw_bytes = await file.read()
    text = raw_bytes.decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    user_db = get_user_supabase_client(auth.jwt_token)

    imported = 0
    skipped = 0
    for row in reader:
        name = str(row.get("business_name") or row.get("name") or row.get("company") or "").strip()
        raw_phone = str(row.get("phone") or row.get("phone_e164") or "").strip()
        phone_e164 = normalize_phone_e164(raw_phone, default_region)
        if not name or not phone_e164 or await _is_phone_suppressed(user_db, str(auth.tenant_id), phone_e164):
            skipped += 1
            continue
        await user_db.insert(
            "vos_leads",
            {
                "tenant_id": auth.tenant_id,
                "campaign_id": campaign_id,
                "business_name": name,
                "phone_e164": phone_e164,
                "email": (row.get("email") or "").strip() or None,
                "website_url": (row.get("website") or row.get("website_url") or "").strip() or None,
                "city": (row.get("city") or "").strip() or None,
                "category": (row.get("category") or "").strip() or None,
                "source": "csv_import",
                "status": "new",
                "dnc_flag": False,
            },
        )
        imported += 1

    return {"imported": imported, "skipped": skipped}


@router.post("/bulk-approve")
async def bulk_approve_leads(
    payload: LeadBulkApproveRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Human approval action moving selected leads -> 'approved_for_call'."""
    user_db = get_user_supabase_client(auth.jwt_token)
    now_iso = datetime.now(timezone.utc).isoformat()
    approved: List[Dict[str, Any]] = []
    skipped_dnc: List[str] = []

    for lead_id in payload.lead_ids:
        lead = await user_db.select_one(
            "vos_leads",
            filters={"id": lead_id, "tenant_id": str(auth.tenant_id)},
        )
        if not lead:
            continue
        if bool(lead.get("dnc_flag")) or await _is_phone_suppressed(user_db, str(auth.tenant_id), str(lead["phone_e164"])):
            skipped_dnc.append(lead_id)
            continue
        updates: Dict[str, Any] = {
            "status": "approved_for_call",
            "approved_by_user_id": auth.user_id,
            "approved_at": now_iso,
        }
        if payload.campaign_id:
            updates["campaign_id"] = payload.campaign_id
        rows = await user_db.update(
            "vos_leads",
            updates,
            filters={"id": lead_id, "tenant_id": str(auth.tenant_id)},
        )
        if rows:
            approved.append(rows[0])

    await log_vos_audit_event(
        action="vos_leads_bulk_approved",
        target_table="vos_leads",
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"approved_count": len(approved), "skipped_dnc": skipped_dnc},
        ip_address=await get_request_ip(request),
    )
    return {"approved_count": len(approved), "skipped_dnc": skipped_dnc, "items": approved}


@router.patch("/{lead_id}")
async def update_lead(
    lead_id: str,
    payload: LeadUpdateRequest,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Update lead status, notes, campaign link, or manual DNC flag."""
    updates = payload.model_dump(exclude_none=True, mode="json")
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No update fields supplied")
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.update("vos_leads", updates, filters={"id": lead_id, "tenant_id": str(auth.tenant_id)})
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    return rows[0]


@router.get("/dnc")
async def list_dnc_entries(
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """List tenant DNC suppression entries."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.select(
        "vos_dnc_registry",
        filters={"tenant_id": str(auth.tenant_id)},
        order="created_at.desc",
        limit=200,
    )
    return {"items": rows, "count": len(rows)}


@router.post("/dnc", status_code=status.HTTP_201_CREATED)
async def add_dnc_entry(
    payload: DncCreateRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Add phone to DNC registry and flag matching tenant leads immediately."""
    user_db = get_user_supabase_client(auth.jwt_token)
    dnc_row = await user_db.insert(
        "vos_dnc_registry",
        {
            "tenant_id": auth.tenant_id,
            "phone_e164": payload.phone_e164,
            "reason": payload.reason,
            "source": payload.source,
            "created_by_user_id": auth.user_id,
        },
    )
    await user_db.update(
        "vos_leads",
        {"dnc_flag": True, "status": "do_not_call", "call_outcome": "dnc"},
        filters={"tenant_id": str(auth.tenant_id), "phone_e164": payload.phone_e164},
    )
    await log_vos_audit_event(
        action="vos_dnc_added",
        target_table="vos_dnc_registry",
        target_id=str(dnc_row.get("id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"phone_e164": payload.phone_e164, "source": payload.source},
        ip_address=await get_request_ip(request),
    )
    return dnc_row


@router.post("/hunt-usa-hot-clients", status_code=status.HTTP_202_ACCEPTED)
async def hunt_usa_hot_clients_for_voice_os(
    payload: HuntUsaHotClientsRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Find USA hot clients + draft personalized Voice OS scripts/closing strategies (requires human approval)."""
    user_db = get_user_supabase_client(auth.jwt_token)
    strategy_prompt = generate_usa_hot_client_prompt(
        niche_keyword=payload.niche_keyword,
        city_query=payload.city_query,
        custom_prompt=payload.custom_prompt,
    )

    synced_leads: List[Dict[str, Any]] = []
    skipped_dnc = 0

    if payload.include_existing_hunter_leads:
        existing_hunter = await user_db.select(
            "hunter_leads",
            filters={"tenant_id": str(auth.tenant_id), "do_not_disturb": "false"},
            order="interest_score.desc",
            limit=payload.max_results,
        )
        for hl in existing_hunter:
            country = str(hl.get("country") or "").strip().lower()
            if country and country not in (
                "us",
                "usa",
                "united states",
                "united states of america",
                "ca",
                "can",
                "canada",
            ):
                continue
            phone_e164 = normalize_phone_e164(str(hl.get("phone") or ""), "US")
            if not phone_e164 or not phone_e164.startswith("+1"):
                continue
            if await _is_phone_suppressed(user_db, str(auth.tenant_id), phone_e164):
                skipped_dnc += 1
                continue
            existing_vos = await user_db.select_one(
                "vos_leads",
                columns="id",
                filters={"tenant_id": str(auth.tenant_id), "phone_e164": phone_e164},
            )
            if existing_vos:
                continue

            pain_points = hl.get("pain_points") if isinstance(hl.get("pain_points"), list) else []
            brief = await build_personalized_call_brief(
                business_name=str(hl.get("business_name") or "Prospect"),
                category=str(hl.get("category") or payload.niche_keyword),
                city=str(hl.get("city") or payload.city_query),
                website_url=hl.get("website"),
                pain_points=pain_points,
                strategy_prompt=strategy_prompt,
            )
            inserted = await user_db.insert(
                "vos_leads",
                {
                    "tenant_id": auth.tenant_id,
                    "campaign_id": payload.campaign_id,
                    "business_name": str(hl.get("business_name") or "USA Prospect")[:180],
                    "phone_e164": phone_e164,
                    "website_url": hl.get("website"),
                    "email": hl.get("email"),
                    "city": str(hl.get("city") or payload.city_query),
                    "state_or_country": "USA",
                    "category": str(hl.get("category") or payload.niche_keyword),
                    "source": "talox_usa_hot_hunter",
                    "status": "new",
                    "lead_score": max(0, min(100, int(hl.get("interest_score") or 75))),
                    "website_summary": brief["summary_block"],
                    "notes": f"CLOSING IDEA: {brief['closing_strategy']}",
                },
            )
            synced_leads.append(inserted)

    tags = resolve_osm_tags(payload.niche_keyword)
    job = await user_db.insert(
        "vos_lead_discovery_jobs",
        {
            "tenant_id": auth.tenant_id,
            "campaign_id": payload.campaign_id,
            "niche_keyword": payload.niche_keyword,
            "osm_tags": tags,
            "location_query": payload.city_query,
            "radius_meters": 10000,
            "max_results": payload.max_results,
            "enrich_websites": True,
            "status": "queued",
            "created_by_user_id": auth.user_id,
        },
    )
    queued = await voice_os_redis.rpush(
        "queue:lead_discovery",
        {
            "job_id": job.get("id"),
            "tenant_id": auth.tenant_id,
            "strategy_prompt": strategy_prompt,
        },
    )
    await log_vos_audit_event(
        action="vos_usa_hot_clients_hunted",
        target_table="vos_lead_discovery_jobs",
        target_id=str(job.get("id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={
            "niche": payload.niche_keyword,
            "city": payload.city_query,
            "synced_count": len(synced_leads),
            "skipped_dnc": skipped_dnc,
            "queued": queued,
            "auto_call_enabled": False,
        },
        ip_address=await get_request_ip(request),
    )
    return {
        "strategy_prompt": strategy_prompt,
        "synced_leads": synced_leads,
        "synced_count": len(synced_leads),
        "skipped_dnc": skipped_dnc,
        "discovery_job": job,
        "queued": queued,
        "requires_human_approval": True,
    }


@router.post("/{lead_id}/approve-and-call")
async def approve_and_call_single_lead(
    lead_id: str,
    payload: LeadApproveAndCallRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Human-approved 1-click Voice OS outbound SIP call to a specific USA/Canada (+1) lead."""
    if not payload.confirm_compliance:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="confirm_compliance=true is required before dialing a lead",
        )

    user_db = get_user_supabase_client(auth.jwt_token)
    lead = await user_db.select_one(
        "vos_leads",
        filters={"id": lead_id, "tenant_id": str(auth.tenant_id)},
    )
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")

    phone_e164 = str(lead.get("phone_e164") or "").strip()
    if not phone_e164.startswith("+1"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Voice OS direct closer only dials USA & Canada (+1) phone numbers.",
        )

    if bool(lead.get("dnc_flag")) or await _is_phone_suppressed(user_db, str(auth.tenant_id), phone_e164):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number is on the Do-Not-Call (DNC) registry.",
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    updated_summary = (payload.edited_script_summary or lead.get("website_summary") or "").strip()
    updated_notes = (payload.edited_notes or lead.get("notes") or "").strip()
    lead_updates: Dict[str, Any] = {
        "status": "calling",
        "approved_by_user_id": auth.user_id,
        "approved_at": now_iso,
        "attempt_count": int(lead.get("attempt_count") or 0) + 1,
        "last_called_at": now_iso,
    }
    if updated_summary:
        lead_updates["website_summary"] = updated_summary
    if updated_notes:
        lead_updates["notes"] = updated_notes

    await user_db.update(
        "vos_leads",
        lead_updates,
        filters={"id": lead_id, "tenant_id": str(auth.tenant_id)},
    )

    cfg = get_voice_os_settings()
    tenant_cfg = auth.tenant_config or {}
    did_row = await service_db.select_one(
        "vos_phone_numbers",
        filters={"routing_purpose": "lead_outreach", "is_active": "true"},
    )
    caller_did = (did_row or {}).get("e164_number") or cfg.lead_outreach_did or cfg.telnyx_outbound_caller_id
    room_name = f"lead-{str(auth.tenant_id)[:8]}-{lead_id[:8]}-{uuid.uuid4().hex[:6]}"

    call_row = await service_db.insert(
        "vos_calls",
        {
            "tenant_id": auth.tenant_id,
            "phone_number_id": (did_row or {}).get("id"),
            "voice_provider": "open_source",
            "direction": "outbound_lead",
            "caller_e164": caller_did,
            "callee_e164": phone_e164,
            "handled_by": "ai_agent",
            "livekit_room_name": room_name,
            "status": "ringing",
        },
    )

    room_metadata = {
        "call_type": "outbound_lead",
        "tenant_id": str(auth.tenant_id),
        "campaign_id": str(lead.get("campaign_id") or ""),
        "lead_id": lead_id,
        "call_id": str(call_row.get("id") or ""),
        "livekit_room_name": room_name,
        "business_name": str(tenant_cfg.get("business_name") or "TeloxTech"),
        "lead_business_name": str(lead.get("business_name") or "Prospect"),
        "lead_category": str(lead.get("category") or ""),
        "lead_city": str(lead.get("city") or ""),
        "lead_phone_e164": phone_e164,
        "lead_website_summary": updated_summary,
        "lead_notes": updated_notes,
        "whatsapp_contact_number": payload.whatsapp_contact_number,
        "payment_links_enabled": bool(tenant_cfg.get("payment_links_enabled", False)),
        "allow_in_call_payment_link": bool(tenant_cfg.get("payment_links_enabled", False)),
        "transfer_hot_leads_to_human": True,
    }

    try:
        await livekit_service.create_room(name=room_name, metadata=json.dumps(room_metadata))
        sip_res = await livekit_service.create_sip_participant(
            sip_trunk_id=cfg.telnyx_sip_trunk_id or "telnyx-outbound",
            sip_call_to=phone_e164,
            room_name=room_name,
            participant_identity=f"lead_{lead_id[:8]}",
            participant_name=str(lead.get("business_name") or "Prospect"),
            play_ringtone=True,
        )
    except Exception as exc:
        await user_db.update(
            "vos_leads",
            {"status": "approved_for_call"},
            filters={"id": lead_id, "tenant_id": str(auth.tenant_id)},
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to trigger Voice OS SIP call: {exc}",
        ) from exc

    await log_vos_audit_event(
        action="vos_lead_approved_and_called",
        target_table="vos_leads",
        target_id=lead_id,
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={
            "phone_e164": phone_e164,
            "room_name": room_name,
            "call_id": call_row.get("id"),
            "whatsapp_contact_number": payload.whatsapp_contact_number,
        },
        ip_address=await get_request_ip(request),
    )

    return {
        "dispatched": True,
        "lead_id": lead_id,
        "call_id": call_row.get("id"),
        "room_name": room_name,
        "phone_e164": phone_e164,
        "whatsapp_contact_number": payload.whatsapp_contact_number,
        "sip_participant": sip_res,
    }


class GmapsDiscoverRequest(BaseModel):
    """Search Google Maps via self-hosted gosom/google-maps-scraper (MIT) and save as status='new'."""

    niche: str = Field(min_length=2, max_length=120)
    city: str = Field(min_length=2, max_length=120)
    country_code: str = Field(default="US", min_length=2, max_length=2)
    depth: int = Field(default=1, ge=1, le=3)
    extract_emails: bool = Field(default=True)
    max_results: int = Field(default=20, ge=1, le=50)


@router.get("/gmaps-health")
async def get_gmaps_scraper_health(
    _auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Check whether the local gosom/google-maps-scraper container is reachable."""
    return await gmaps_scraper_client.check_health()


@router.post("/discover-gmaps")
async def discover_gmaps_leads(
    payload: GmapsDiscoverRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_enterprise_tier),
) -> Dict[str, Any]:
    """Run all-in-one Google Maps + website email discovery via gosom/google-maps-scraper.

    Always saves leads with status='new' (human approval mandatory before any call).
    """
    user_db = get_user_supabase_client(auth.jwt_token)
    try:
        scrape_res = await gmaps_scraper_client.discover_businesses(
            niche=payload.niche,
            city=payload.city,
            country_code=payload.country_code,
            depth=payload.depth,
            extract_emails=payload.extract_emails,
            max_results=payload.max_results,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Google Maps scraper error: {exc}",
        ) from exc

    raw_leads: List[Dict[str, Any]] = scrape_res.get("leads") or []
    existing_rows = await user_db.select(
        "vos_leads",
        columns="phone_e164",
        filters={"tenant_id": str(auth.tenant_id)},
        limit=1000,
    )
    existing_phones = {str(r.get("phone_e164") or "").strip() for r in existing_rows}

    saved: List[Dict[str, Any]] = []
    skipped_dnc = 0
    skipped_duplicates = 0

    for item in raw_leads:
        phone = str(item.get("phone_e164") or "").strip()
        if not phone:
            continue
        if phone in existing_phones:
            skipped_duplicates += 1
            continue
        if await _is_phone_suppressed(user_db, str(auth.tenant_id), phone):
            skipped_dnc += 1
            continue
        row = await user_db.insert(
            "vos_leads",
            {
                "tenant_id": str(auth.tenant_id),
                "business_name": item["business_name"],
                "phone_e164": phone,
                "email": item.get("email"),
                "website_url": item.get("website"),
                "address": item.get("address"),
                "category": item.get("category") or payload.niche,
                "city": item.get("city") or payload.city,
                "website_summary": item.get("website_summary"),
                "source": "gmaps_gosom",
                "status": "new",
                "dnc_flag": False,
            },
        )
        existing_phones.add(phone)
        saved.append(row)

    await log_vos_audit_event(
        action="vos_gmaps_leads_discovered",
        target_table="vos_leads",
        target_id=str(scrape_res.get("job_id") or ""),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={
            "query": scrape_res.get("query"),
            "saved_count": len(saved),
            "skipped_dnc": skipped_dnc,
            "skipped_duplicates": skipped_duplicates,
            "extract_emails": payload.extract_emails,
            "auto_call_enabled": False,
        },
        ip_address=await get_request_ip(request),
    )

    return {
        "job_id": scrape_res.get("job_id"),
        "query": scrape_res.get("query"),
        "saved_count": len(saved),
        "skipped_dnc": skipped_dnc,
        "skipped_duplicates": skipped_duplicates,
        "requires_human_approval": True,
        "leads": saved,
    }
