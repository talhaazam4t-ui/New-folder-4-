"""Enterprise-only Open-Source Lead Discovery, Manual/CSV Import & DNC Registry API."""

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.security import VosAuthContext, get_request_ip, require_enterprise_tier
from app.voice_os.core.supabase_client import get_user_supabase_client
from app.voice_os.schemas.models import (
    DncCreateRequest,
    HuntUsaHotClientsRequest,
    LeadBulkApproveRequest,
    LeadDiscoverRequest,
    LeadManualCreateRequest,
    LeadUpdateRequest,
)
from app.voice_os.services.hot_lead_bridge import (
    build_personalized_call_brief,
    generate_usa_hot_client_prompt,
)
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
            if country and country not in ("us", "usa", "united states", "united states of america"):
                continue
            phone_e164 = normalize_phone_e164(str(hl.get("phone") or ""), "US")
            if not phone_e164:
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
