"""FastAPI Router for the Talox Autonomous Revenue Intelligence Network (`/api/v1/revenue-intelligence`)."""

import urllib.parse
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.exceptions import ResourceNotFoundError, TaloxException
from app.core.tenant_context import TenantContext
from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import (
    RiAgentLog,
    RiCompetitorProfile,
    RiDemoProject,
    RiDiagnosis,
    RiEvidence,
    RiGeneratedAsset,
    RiOutreachItem,
    RiProposal,
    RiResearchJob,
    RiSuppression,
)
from app.database.supabase import get_db
from app.dependencies import require_permission
from app.services.cold_email_outreach_service import cold_email_outreach_service
from app.services.ri_competitor_and_diagnosis_service import ri_competitor_and_diagnosis_service
from app.services.ri_crawler_and_discovery_service import ri_crawler_and_discovery_service
from app.services.ri_demo_studio_service import (
    AVAILABLE_VOICES,
    DEMO_TYPES,
    SUPPORTED_DURATIONS,
    detect_video_and_tts_capabilities,
    ri_demo_studio_service,
)
from app.services.ri_outreach_and_orchestrator_service import (
    STOP_KEYWORDS,
    ri_outreach_and_orchestrator_service,
)
from app.services.ri_network_safety import check_domain_mx_records
from app.services.ri_pdf_and_proposal_service import ri_pdf_and_proposal_service
from app.services.ri_source_registry_service import ri_source_registry_service
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

router = APIRouter(prefix="/revenue-intelligence", tags=["Autonomous Revenue Intelligence Network"])


# --- Request Payloads ---


class DiscoveryRunRequest(BaseModel):
    country: str = Field(default="USA", min_length=2, max_length=80)
    city: str = Field(default="New York", min_length=2, max_length=120)
    category: str = Field(default="Dental Clinic", min_length=2, max_length=120)
    specialty: Optional[str] = Field(default=None, max_length=120)
    neighborhood: Optional[str] = Field(default=None, max_length=120)
    keywords: Optional[str] = Field(default=None, max_length=200)
    require_website: bool = False
    require_phone: bool = False
    max_results: int = Field(default=10, ge=1, le=100)
    crawl_websites: bool = True
    max_pages_per_site: int = Field(default=4, ge=1, le=10)
    user_supplied_items: Optional[List[Dict[str, Any]]] = None


class PipelineRunRequest(BaseModel):
    demo_type: str = Field(default="ai_receptionist")
    demo_duration: int = Field(default=60)
    use_ai_router: bool = False


class SecretShopperRequest(BaseModel):
    tested_number: str = Field(..., min_length=5, max_length=40)
    authorization_basis: str = Field(
        default="tenant_owned_number",
        description="Must be one of: tenant_owned_number, written_client_authorization, sandbox_test_line",
    )
    scenario: str = Field(default="After-hours new patient appointment inquiry")
    outcome: str = Field(default="voicemail", description="answered | voicemail | no_answer | busy | human_handoff")
    after_hours: bool = True
    rings_before_answer: Optional[int] = None
    response_seconds: Optional[float] = None
    human_handoff_ok: Optional[bool] = None
    recording_consent: bool = False
    notes: str = ""


class RevenueCalculatorRequest(BaseModel):
    category: str = Field(default="Dental Clinic")
    estimated_inbound_calls_per_day: Optional[int] = Field(default=None, ge=1, le=500)
    estimated_unanswered_call_pct: float = Field(default=0.22, ge=0.05, le=0.85)
    estimated_conversion_rate_pct: float = Field(default=0.25, ge=0.05, le=0.85)
    estimated_average_customer_value_usd: Optional[float] = Field(default=None, ge=10.0, le=100000.0)
    working_days_per_month: int = Field(default=24, ge=1, le=31)


class DemoCreateRequest(BaseModel):
    demo_type: str = Field(default="ai_receptionist")
    duration_seconds: int = Field(default=60)
    voice: str = Field(default="auto")
    custom_script: Optional[Dict[str, Any]] = None
    use_ai_router: bool = False


class ProposalUpdateRequest(BaseModel):
    email_subject: Optional[str] = None
    email_body: Optional[str] = None
    whatsapp_optin_draft: Optional[str] = None
    content: Optional[Dict[str, Any]] = None


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., description="approve | edit | reject | schedule | blacklist")
    edited_subject: Optional[str] = None
    edited_body: Optional[str] = None
    rejection_reason: Optional[str] = None
    scheduled_for: Optional[datetime] = None


class SuppressionRequest(BaseModel):
    channel: str = Field(default="email", description="email | whatsapp | any")
    value: str = Field(..., min_length=3, max_length=255)
    reason: str = Field(default="user_request")
    inbound_message: Optional[str] = None


def _normalize_mx_target(raw: str) -> str:
    """Normalize an email address or website URL/domain into an MX lookup target."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    if "@" in cleaned:
        return cleaned
    if "://" in cleaned or "/" in cleaned:
        candidate = cleaned if "://" in cleaned else f"https://{cleaned}"
        host = (urllib.parse.urlsplit(candidate).hostname or "").strip().lower()
        return host[4:] if host.startswith("www.") else host
    lower = cleaned.lower()
    return lower[4:] if lower.startswith("www.") else lower


class MxCheckRequest(BaseModel):
    email_or_domain: Optional[str] = Field(default=None, max_length=255)


class TenantSettingsUpdateRequest(BaseModel):
    qualify_threshold: Optional[int] = Field(default=None, ge=10, le=99)
    score_weights: Optional[Dict[str, float]] = None
    industry_value_estimates: Optional[Dict[str, Dict[str, Any]]] = None
    monthly_budget_usd: Optional[float] = Field(default=None, ge=0.0, le=10000.0)
    max_pages_per_site: Optional[int] = Field(default=None, ge=1, le=10)
    sender_identity: Optional[Dict[str, Any]] = None


# --- Endpoints ---


@router.get("/overview")
async def get_ri_overview(
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    data = await ri_outreach_and_orchestrator_service.get_overview_and_cost_telemetry(session, context.tenant_id)
    data["demo_studio_capabilities"] = detect_video_and_tts_capabilities()
    data["demo_types"] = DEMO_TYPES
    data["supported_durations"] = list(SUPPORTED_DURATIONS)
    data["available_voices"] = AVAILABLE_VOICES
    return {"success": True, "data": data}


@router.get("/sources")
async def list_discovery_sources(
    region: Optional[str] = Query(default=None),
    vertical: Optional[str] = Query(default=None),
    availability: Optional[str] = Query(default=None),
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    rows = await ri_source_registry_service.list_sources(session, region=region, vertical=vertical, availability=availability)
    return {"success": True, "total": len(rows), "data": rows}


@router.post("/sources/{source_key}/probe")
async def probe_discovery_source(
    source_key: str,
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    res = await ri_source_registry_service.probe_source_availability(session, source_key)
    return {"success": True, "data": res}


@router.post("/discover", status_code=status.HTTP_201_CREATED)
async def discover_native_prospects(
    request: DiscoveryRunRequest,
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    res = await ri_crawler_and_discovery_service.discover_businesses(
        session=session,
        tenant_id=context.tenant_id,
        country=request.country,
        city=request.city,
        category=request.category,
        specialty=request.specialty,
        neighborhood=request.neighborhood,
        keywords=request.keywords,
        require_website=request.require_website,
        require_phone=request.require_phone,
        max_results=request.max_results,
        user_supplied_items=request.user_supplied_items,
        crawl_websites=request.crawl_websites,
        max_pages_per_site=request.max_pages_per_site,
    )
    return {"success": True, "data": res}


@router.post("/leads/{lead_id}/crawl")
async def crawl_prospect_website(
    lead_id: uuid.UUID,
    max_pages: int = Query(default=6, ge=1, le=10),
    force_refresh: bool = Query(default=False),
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(lead_id))
    res = await ri_crawler_and_discovery_service.crawl_business_website(
        session=session,
        tenant_id=context.tenant_id,
        lead=lead,
        max_pages=max_pages,
        force_refresh=force_refresh,
    )
    return {"success": True, "data": res}


@router.post("/leads/{lead_id}/check-mx")
async def check_prospect_mx_record(
    lead_id: uuid.UUID,
    request: MxCheckRequest = MxCheckRequest(),
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(lead_id))

    raw = (request.email_or_domain or lead.email or lead.website or "").strip()
    target = _normalize_mx_target(raw)
    mx_info = await check_domain_mx_records(target)

    meta = dict(lead.metadata_ or {})
    crawl_summary = dict(meta.get("crawl_summary") or {})
    crawl_summary["email_mx_status"] = mx_info.get("mx_status", "unchecked")
    crawl_summary["email_mx_hosts"] = mx_info.get("mx_hosts", [])
    crawl_summary["mx_checked_at"] = datetime.now(timezone.utc).isoformat()
    meta["crawl_summary"] = crawl_summary
    lead.metadata_ = meta
    flag_modified(lead, "metadata_")

    if mx_info.get("mx_status") in ("mx_valid", "no_mx_record"):
        await ri_crawler_and_discovery_service.record_evidence(
            session=session,
            tenant_id=context.tenant_id,
            lead_id=lead.id,
            kind="fact",
            field="email_mx_status",
            value=f"{mx_info['mx_status']} ({', '.join(mx_info.get('mx_hosts') or []) or 'no MX hosts'})",
            evidence_url=lead.website or (f"https://{mx_info['domain']}" if mx_info.get("domain") else None),
            source_type="dns_mx_lookup",
            method="dns_over_https_mx",
            confidence=0.95,
        )

    await session.commit()
    return {"success": True, "data": mx_info}


@router.post("/check-mx")
async def check_ad_hoc_mx_record(
    request: MxCheckRequest,
    context: TenantContext = Depends(require_permission("tenant.read")),
):
    target = _normalize_mx_target(request.email_or_domain or "")
    mx_info = await check_domain_mx_records(target)
    return {"success": True, "data": mx_info}


@router.get("/leads/{lead_id}/evidence")
async def list_prospect_evidence(
    lead_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    res = await session.execute(
        select(RiEvidence)
        .where(RiEvidence.tenant_id == context.tenant_id, RiEvidence.lead_id == lead_id)
        .order_by(desc(RiEvidence.extracted_at))
    )
    rows = list(res.scalars().all())
    return {
        "success": True,
        "total": len(rows),
        "data": [
            {
                "id": str(r.id),
                "kind": r.kind,
                "field": r.field,
                "value": r.value,
                "evidence_url": r.evidence_url,
                "source_type": r.source_type,
                "method": r.method,
                "confidence": r.confidence,
                "extracted_at": r.extracted_at.isoformat() if r.extracted_at else None,
            }
            for r in rows
        ],
    }


@router.post("/leads/{lead_id}/competitors")
async def run_competitor_intelligence(
    lead_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(lead_id))
    report = await ri_competitor_and_diagnosis_service.analyze_competitors_for_lead(session, context.tenant_id, lead)
    return {"success": True, "data": report}


@router.get("/market-report")
async def get_market_opportunity_report(
    country: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    rep = await ri_competitor_and_diagnosis_service.build_market_opportunity_report(
        session=session, tenant_id=context.tenant_id, country=country, city=city, category=category
    )
    return {"success": True, "data": rep}


@router.post("/leads/{lead_id}/diagnose")
async def diagnose_and_score_prospect(
    lead_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(lead_id))
    diag = await ri_competitor_and_diagnosis_service.diagnose_and_score_lead(session, context.tenant_id, lead)
    return {
        "success": True,
        "data": {
            "id": str(diag.id),
            "lead_id": str(diag.lead_id),
            "audit_label": diag.audit_label,
            "score": diag.score,
            "qualified": diag.qualified,
            "score_breakdown": diag.score_breakdown,
            "missed_call_signals": diag.missed_call_signals,
            "website_audit": diag.website_audit,
            "diagnosis": diag.diagnosis,
            "service_matches": diag.service_matches,
            "revenue_scenarios": diag.revenue_scenarios,
        },
    }


@router.post("/leads/{lead_id}/secret-shopper", status_code=status.HTTP_201_CREATED)
async def record_authorized_secret_shopper_test(
    lead_id: uuid.UUID,
    request: SecretShopperRequest,
    context: TenantContext = Depends(require_permission("leads.update")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    if not lead_res.scalar_one_or_none():
        raise ResourceNotFoundError("HunterLead", str(lead_id))
    try:
        row = await ri_competitor_and_diagnosis_service.record_secret_shopper_test(
            session=session,
            tenant_id=context.tenant_id,
            lead_id=lead_id,
            tested_number=request.tested_number,
            authorization_basis=request.authorization_basis,
            authorized_by=context.user_id,
            scenario=request.scenario,
            outcome=request.outcome,
            after_hours=request.after_hours,
            rings_before_answer=request.rings_before_answer,
            response_seconds=request.response_seconds,
            human_handoff_ok=request.human_handoff_ok,
            recording_consent=request.recording_consent,
            notes=request.notes,
        )
    except ValueError as exc:
        raise TaloxException(message=str(exc), code="UNAUTHORIZED_TEST_CALL_BASIS", status_code=400)
    return {
        "success": True,
        "data": {
            "id": str(row.id),
            "tested_number_e164": row.tested_number_e164,
            "authorization_basis": row.authorization_basis,
            "outcome": row.outcome,
            "after_hours": row.after_hours,
            "performed_at": row.performed_at.isoformat(),
        },
    }


@router.post("/revenue-calculator")
async def calculate_revenue_scenarios(
    request: RevenueCalculatorRequest,
    context: TenantContext = Depends(require_permission("tenant.read")),
):
    calc = ri_competitor_and_diagnosis_service.calculate_revenue_loss_scenarios(
        category=request.category,
        estimated_inbound_calls_per_day=request.estimated_inbound_calls_per_day,
        estimated_unanswered_call_pct=request.estimated_unanswered_call_pct,
        estimated_conversion_rate_pct=request.estimated_conversion_rate_pct,
        estimated_average_customer_value_usd=request.estimated_average_customer_value_usd,
        working_days_per_month=request.working_days_per_month,
    )
    return {"success": True, "data": calc}


@router.post("/leads/{lead_id}/generate-pdf", status_code=status.HTTP_201_CREATED)
async def generate_prospect_audit_pdf(
    lead_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("marketing.content.generate")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(lead_id))
    asset, _ = await ri_pdf_and_proposal_service.generate_personalized_audit_pdf(session, context.tenant_id, lead)
    return {
        "success": True,
        "data": {
            "asset_id": str(asset.id),
            "lead_id": str(lead.id),
            "kind": asset.kind,
            "version": asset.version,
            "size_bytes": asset.size_bytes,
            "sha256": asset.sha256,
            "download_url": f"/api/v1/revenue-intelligence/assets/{asset.id}/download",
            "metadata": asset.metadata_,
        },
    }


@router.post("/leads/{lead_id}/generate-proposal", status_code=status.HTTP_201_CREATED)
async def generate_prospect_proposal(
    lead_id: uuid.UUID,
    use_ai_router: bool = Query(default=False),
    context: TenantContext = Depends(require_permission("marketing.content.generate")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(lead_id))
    prop, asset = await ri_pdf_and_proposal_service.generate_proposal_for_lead(
        session, context.tenant_id, lead, use_ai_router=use_ai_router
    )
    return {
        "success": True,
        "data": {
            "proposal_id": str(prop.id),
            "lead_id": str(lead.id),
            "status": prop.status,
            "generated_by": prop.generated_by,
            "email_subject": prop.email_subject,
            "email_body": prop.email_body,
            "whatsapp_optin_draft": prop.whatsapp_optin_draft,
            "content": prop.content,
            "proposal_pdf_asset_id": str(asset.id),
            "download_url": f"/api/v1/revenue-intelligence/assets/{asset.id}/download",
        },
    }


@router.get("/proposals")
async def list_prospect_proposals(
    lead_id: Optional[uuid.UUID] = Query(default=None),
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    stmt = (
        select(RiProposal)
        .where(RiProposal.tenant_id == context.tenant_id)
        .order_by(desc(RiProposal.created_at))
    )
    if lead_id is not None:
        stmt = stmt.where(RiProposal.lead_id == lead_id)
    res = await session.execute(stmt.limit(50))
    rows = list(res.scalars().all())
    return {
        "success": True,
        "total": len(rows),
        "data": [
            {
                "proposal_id": str(r.id),
                "lead_id": str(r.lead_id),
                "status": r.status,
                "generated_by": r.generated_by,
                "email_subject": r.email_subject,
                "email_body": r.email_body,
                "whatsapp_optin_draft": r.whatsapp_optin_draft,
                "content": r.content,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ],
    }


@router.patch("/proposals/{proposal_id}")
async def update_proposal_draft(
    proposal_id: uuid.UUID,
    request: ProposalUpdateRequest,
    context: TenantContext = Depends(require_permission("leads.update")),
    session: AsyncSession = Depends(get_db),
):
    res = await session.execute(
        select(RiProposal).where(RiProposal.id == proposal_id, RiProposal.tenant_id == context.tenant_id)
    )
    prop = res.scalar_one_or_none()
    if not prop:
        raise ResourceNotFoundError("RiProposal", str(proposal_id))
    if request.email_subject is not None:
        prop.email_subject = request.email_subject
    if request.email_body is not None:
        prop.email_body = request.email_body
    if request.whatsapp_optin_draft is not None:
        prop.whatsapp_optin_draft = request.whatsapp_optin_draft
    if request.content is not None:
        prop.content = request.content
    await session.commit()
    await session.refresh(prop)
    return {
        "success": True,
        "data": {
            "proposal_id": str(prop.id),
            "email_subject": prop.email_subject,
            "email_body": prop.email_body,
            "whatsapp_optin_draft": prop.whatsapp_optin_draft,
            "content": prop.content,
        },
    }


@router.post("/leads/{lead_id}/generate-demo", status_code=status.HTTP_201_CREATED)
async def generate_prospect_video_demo(
    lead_id: uuid.UUID,
    request: DemoCreateRequest,
    context: TenantContext = Depends(require_permission("marketing.content.generate")),
    session: AsyncSession = Depends(get_db),
):
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(lead_id))
    demo = await ri_demo_studio_service.create_or_regenerate_demo(
        session=session,
        tenant_id=context.tenant_id,
        lead=lead,
        demo_type=request.demo_type,
        duration_seconds=request.duration_seconds,
        voice=request.voice,
        custom_script=request.custom_script,
        use_ai_router=request.use_ai_router,
    )
    return {"success": True, "data": demo}


@router.patch("/demos/{demo_id}")
async def update_and_regenerate_demo(
    demo_id: uuid.UUID,
    request: DemoCreateRequest,
    context: TenantContext = Depends(require_permission("marketing.content.generate")),
    session: AsyncSession = Depends(get_db),
):
    d_res = await session.execute(
        select(RiDemoProject).where(RiDemoProject.id == demo_id, RiDemoProject.tenant_id == context.tenant_id)
    )
    demo_row = d_res.scalar_one_or_none()
    if not demo_row:
        raise ResourceNotFoundError("RiDemoProject", str(demo_id))
    lead_res = await session.execute(
        select(HunterLead).where(HunterLead.id == demo_row.lead_id, HunterLead.tenant_id == context.tenant_id)
    )
    lead = lead_res.scalar_one_or_none()
    if not lead:
        raise ResourceNotFoundError("HunterLead", str(demo_row.lead_id))
    demo = await ri_demo_studio_service.create_or_regenerate_demo(
        session=session,
        tenant_id=context.tenant_id,
        lead=lead,
        demo_type=request.demo_type or demo_row.demo_type,
        duration_seconds=request.duration_seconds or demo_row.duration_seconds,
        voice=request.voice or demo_row.voice,
        custom_script=request.custom_script,
        use_ai_router=request.use_ai_router,
        existing_demo_id=demo_row.id,
    )
    return {"success": True, "data": demo}


@router.get("/demos")
async def list_demo_projects(
    lead_id: Optional[uuid.UUID] = Query(default=None),
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    stmt = select(RiDemoProject).where(RiDemoProject.tenant_id == context.tenant_id).order_by(desc(RiDemoProject.created_at))
    if lead_id:
        stmt = stmt.where(RiDemoProject.lead_id == lead_id)
    res = await session.execute(stmt.limit(100))
    rows = list(res.scalars().all())
    return {"success": True, "total": len(rows), "data": [ri_demo_studio_service.serialize_demo(r) for r in rows]}


@router.get("/assets")
async def list_generated_assets(
    lead_id: Optional[uuid.UUID] = Query(default=None),
    kind: Optional[str] = Query(default=None),
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    stmt = select(RiGeneratedAsset).where(RiGeneratedAsset.tenant_id == context.tenant_id).order_by(desc(RiGeneratedAsset.created_at))
    if lead_id:
        stmt = stmt.where(RiGeneratedAsset.lead_id == lead_id)
    if kind:
        stmt = stmt.where(RiGeneratedAsset.kind == kind)
    res = await session.execute(stmt.limit(100))
    rows = list(res.scalars().all())
    return {
        "success": True,
        "total": len(rows),
        "data": [
            {
                "id": str(r.id),
                "lead_id": str(r.lead_id),
                "demo_id": str(r.demo_id) if r.demo_id else None,
                "kind": r.kind,
                "version": r.version,
                "content_type": r.content_type,
                "size_bytes": r.size_bytes,
                "sha256": r.sha256,
                "metadata": {k: v for k, v in (r.metadata_ or {}).items() if k != "inline_b64"},
                "download_url": f"/api/v1/revenue-intelligence/assets/{r.id}/download",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/assets/{asset_id}/download")
async def download_generated_asset(
    asset_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    asset, raw_bytes = await ri_pdf_and_proposal_service.get_asset_bytes(session, context.tenant_id, asset_id)
    filename = (asset.metadata_ or {}).get("filename") or f"talox_{asset.kind}_v{asset.version}"
    return Response(
        content=raw_bytes,
        media_type=asset.content_type,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.post("/leads/{lead_id}/run-pipeline", status_code=status.HTTP_201_CREATED)
async def run_full_15_agent_pipeline(
    lead_id: uuid.UUID,
    request: PipelineRunRequest = PipelineRunRequest(),
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    res = await ri_outreach_and_orchestrator_service.run_full_prospect_intelligence_pipeline(
        session=session,
        tenant_id=context.tenant_id,
        lead_id=lead_id,
        demo_type=request.demo_type,
        demo_duration=request.demo_duration,
        use_ai_router=request.use_ai_router,
        created_by=context.user_id,
    )
    return {"success": True, "data": res}


@router.get("/approvals")
async def list_outreach_approval_queue(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    stmt = (
        select(RiOutreachItem, HunterLead)
        .join(HunterLead, HunterLead.id == RiOutreachItem.lead_id)
        .where(RiOutreachItem.tenant_id == context.tenant_id)
        .order_by(desc(RiOutreachItem.created_at))
    )
    if status_filter:
        stmt = stmt.where(RiOutreachItem.status == status_filter)
    res = await session.execute(stmt.limit(100))
    cards = []
    for item, lead in res.all():
        exec_res = item.execution_result or {}
        cards.append(
            {
                "id": str(item.id),
                "lead_id": str(lead.id),
                "business_name": lead.business_name,
                "specialty": lead.category,
                "city": lead.city,
                "country": lead.country,
                "website": lead.website,
                "lead_score": exec_res.get("lead_score", lead.interest_score),
                "evidence_summary": lead.pain_points or [],
                "recommended_service": exec_res.get("recommended_service", "Office Receptionist (AI Voice Agent)"),
                "pdf_report_asset_id": exec_res.get("audit_pdf_asset_id"),
                "video_demo_asset_id": exec_res.get("video_asset_id"),
                "channel": item.channel,
                "recipient": item.recipient,
                "subject": item.subject,
                "body": item.body,
                "status": item.status,
                "reviewer_id": str(item.reviewer_id) if item.reviewer_id else None,
                "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
                "approved_by": str(item.approved_by) if item.approved_by else None,
                "approved_at": item.approved_at.isoformat() if item.approved_at else None,
                "provider_message_id": item.provider_message_id,
                "error_message": item.error_message,
                "retry_count": item.retry_count,
                "is_dry_run": item.is_dry_run,
                "rejection_reason": item.rejection_reason,
                "scheduled_for": item.scheduled_for.isoformat() if item.scheduled_for else None,
                "sent_at": item.sent_at.isoformat() if item.sent_at else None,
                "history": item.history,
            }
        )
    return {"success": True, "total": len(cards), "data": cards}


@router.post("/approvals/{item_id}/decide")
async def decide_outreach_approval(
    item_id: uuid.UUID,
    request: ApprovalDecisionRequest,
    context: TenantContext = Depends(require_permission("leads.update")),
    session: AsyncSession = Depends(get_db),
):
    item = await ri_outreach_and_orchestrator_service.decide_approval(
        session=session,
        tenant_id=context.tenant_id,
        item_id=item_id,
        reviewer_id=context.user_id,
        decision=request.decision,
        edited_subject=request.edited_subject,
        edited_body=request.edited_body,
        rejection_reason=request.rejection_reason,
        scheduled_for=request.scheduled_for,
    )
    return {
        "success": True,
        "data": {
            "id": str(item.id),
            "status": item.status,
            "reviewer_id": str(item.reviewer_id) if item.reviewer_id else None,
            "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
            "subject": item.subject,
            "body": item.body,
            "rejection_reason": item.rejection_reason,
            "scheduled_for": item.scheduled_for.isoformat() if item.scheduled_for else None,
            "history": item.history,
        },
    }


@router.post("/approvals/{item_id}/send")
async def send_approved_outreach_item(
    item_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("leads.update")),
    session: AsyncSession = Depends(get_db),
):
    item = await ri_outreach_and_orchestrator_service.dispatch_approved_outreach(
        session=session, tenant_id=context.tenant_id, item_id=item_id
    )
    return {
        "success": True,
        "data": {
            "id": str(item.id),
            "status": item.status,
            "sent_at": item.sent_at.isoformat() if item.sent_at else None,
            "execution_result": item.execution_result,
        },
    }


@router.post("/suppression/opt-out", status_code=status.HTTP_201_CREATED)
async def record_opt_out_or_stop(
    request: SuppressionRequest,
    context: TenantContext = Depends(require_permission("leads.update")),
    session: AsyncSession = Depends(get_db),
):
    row = await ri_outreach_and_orchestrator_service.record_suppression(
        session=session,
        tenant_id=context.tenant_id,
        channel=request.channel,
        value=request.value,
        status="suppressed",
        reason=request.reason,
        source="opt_out_endpoint",
    )
    return {
        "success": True,
        "data": {
            "id": str(row.id),
            "channel": row.channel,
            "value_normalized": row.value_normalized,
            "status": row.status,
            "reason": row.reason,
        },
    }


@router.post("/suppression/opt-in", status_code=status.HTTP_201_CREATED)
async def record_compliant_opt_in(
    request: SuppressionRequest,
    context: TenantContext = Depends(require_permission("leads.update")),
    session: AsyncSession = Depends(get_db),
):
    # If inbound message contains STOP keyword, enforce immediate opt-out instead
    msg_words = set((request.inbound_message or "").lower().split())
    if msg_words & STOP_KEYWORDS:
        row = await ri_outreach_and_orchestrator_service.record_suppression(
            session=session,
            tenant_id=context.tenant_id,
            channel=request.channel,
            value=request.value,
            status="suppressed",
            reason="stop_keyword_detected",
            source="inbound_stop_guard",
        )
    else:
        row = await ri_outreach_and_orchestrator_service.record_suppression(
            session=session,
            tenant_id=context.tenant_id,
            channel=request.channel,
            value=request.value,
            status="opted_in",
            reason=request.reason,
            source="explicit_opt_in",
        )
    return {
        "success": True,
        "data": {
            "id": str(row.id),
            "channel": row.channel,
            "value_normalized": row.value_normalized,
            "status": row.status,
            "reason": row.reason,
        },
    }


@router.get("/suppression")
async def list_suppression_records(
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    res = await session.execute(
        select(RiSuppression).where(RiSuppression.tenant_id == context.tenant_id).order_by(desc(RiSuppression.created_at))
    )
    rows = list(res.scalars().all())
    return {
        "success": True,
        "total": len(rows),
        "data": [
            {
                "id": str(r.id),
                "channel": r.channel,
                "value_normalized": r.value_normalized,
                "status": r.status,
                "reason": r.reason,
                "source": r.source,
            }
            for r in rows
        ],
    }


@router.get("/jobs")
async def list_research_jobs(
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    res = await session.execute(
        select(RiResearchJob)
        .where(RiResearchJob.tenant_id == context.tenant_id)
        .order_by(desc(RiResearchJob.created_at))
        .limit(50)
    )
    rows = list(res.scalars().all())
    return {
        "success": True,
        "total": len(rows),
        "data": [
            {
                "id": str(j.id),
                "job_type": j.job_type,
                "status": j.status,
                "progress": j.progress,
                "cancel_requested": j.cancel_requested,
                "params": j.params,
                "result": j.result,
                "error": j.error,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            }
            for j in rows
        ],
    }


@router.post("/jobs/{job_id}/cancel")
async def cancel_research_job(
    job_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    res = await session.execute(
        select(RiResearchJob).where(RiResearchJob.id == job_id, RiResearchJob.tenant_id == context.tenant_id)
    )
    job = res.scalar_one_or_none()
    if not job:
        raise ResourceNotFoundError("RiResearchJob", str(job_id))
    job.cancel_requested = True
    if job.status in ("queued", "running"):
        job.status = "cancelled"
        job.finished_at = datetime.now(timezone.utc)
    await session.commit()
    return {"success": True, "data": {"id": str(job.id), "status": job.status, "cancel_requested": job.cancel_requested}}


@router.post("/jobs/{job_id}/retry")
async def retry_research_job(
    job_id: uuid.UUID,
    context: TenantContext = Depends(require_permission("marketing.research")),
    session: AsyncSession = Depends(get_db),
):
    res = await session.execute(
        select(RiResearchJob).where(RiResearchJob.id == job_id, RiResearchJob.tenant_id == context.tenant_id)
    )
    job = res.scalar_one_or_none()
    if not job:
        raise ResourceNotFoundError("RiResearchJob", str(job_id))
    lead_id_str = (job.params or {}).get("lead_id")
    if lead_id_str:
        out = await ri_outreach_and_orchestrator_service.run_full_prospect_intelligence_pipeline(
            session=session,
            tenant_id=context.tenant_id,
            lead_id=uuid.UUID(lead_id_str),
            demo_type=(job.params or {}).get("demo_type", "ai_receptionist"),
            demo_duration=int((job.params or {}).get("demo_duration", 60)),
            created_by=context.user_id,
        )
        return {"success": True, "data": out}
    job.status = "queued"
    job.cancel_requested = False
    job.error = None
    await session.commit()
    return {"success": True, "data": {"id": str(job.id), "status": job.status}}


@router.get("/agent-logs")
async def list_agent_activity_logs(
    job_id: Optional[uuid.UUID] = Query(default=None),
    lead_id: Optional[uuid.UUID] = Query(default=None),
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    stmt = select(RiAgentLog).where(RiAgentLog.tenant_id == context.tenant_id).order_by(desc(RiAgentLog.created_at))
    if job_id:
        stmt = stmt.where(RiAgentLog.job_id == job_id)
    if lead_id:
        stmt = stmt.where(RiAgentLog.lead_id == lead_id)
    res = await session.execute(stmt.limit(150))
    rows = list(res.scalars().all())
    return {
        "success": True,
        "total": len(rows),
        "data": [
            {
                "id": str(r.id),
                "job_id": str(r.job_id) if r.job_id else None,
                "lead_id": str(r.lead_id) if r.lead_id else None,
                "agent": r.agent,
                "status": r.status,
                "attempts": r.attempts,
                "duration_ms": r.duration_ms,
                "input_summary": r.input_summary,
                "output_summary": r.output_summary,
                "error": r.error,
                "ai_tokens": r.ai_tokens,
                "ai_cost_usd": r.ai_cost_usd,
                "storage_bytes": r.storage_bytes,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/settings")
async def get_ri_tenant_settings(
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    row = await ri_competitor_and_diagnosis_service.get_or_create_tenant_settings(session, context.tenant_id)
    return {
        "success": True,
        "data": {
            "qualify_threshold": row.qualify_threshold,
            "score_weights": row.score_weights,
            "industry_value_estimates": row.industry_value_estimates,
            "monthly_budget_usd": row.monthly_budget_usd,
            "max_pages_per_site": row.max_pages_per_site,
            "sender_identity": row.sender_identity,
        },
    }


class ApproveQueueRequest(BaseModel):
    item_ids: List[uuid.UUID] = Field(..., min_length=1, max_length=100)
    scheduled_for: Optional[datetime] = None


@router.post("/outreach/approve-queue")
async def approve_and_queue_cold_emails(
    request: ApproveQueueRequest,
    context: TenantContext = Depends(require_permission("approvals.review")),
    session: AsyncSession = Depends(get_db),
):
    """Human-in-the-loop approval: move selected email drafts to `queued` for paced delivery."""
    res = await cold_email_outreach_service.approve_and_queue_outreach(
        session,
        tenant_id=context.tenant_id,
        item_ids=request.item_ids,
        actor_id=context.user_id,
        scheduled_for=request.scheduled_for,
    )
    return {"success": True, "data": res}


@router.get("/outreach/stats")
async def get_cold_email_outreach_stats(
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    """Return daily email send count, limit, provider mode, and DRY_RUN flag for active tenant."""
    stats = await cold_email_outreach_service.get_outreach_stats(session, context.tenant_id)
    return {"success": True, "data": stats}


@router.post("/outreach/process-queue")
async def process_cold_email_queue_tick(
    ignore_jitter: bool = Query(default=False),
    context: TenantContext = Depends(require_permission("approvals.review")),
    session: AsyncSession = Depends(get_db),
):
    """Manually trigger one paced cold email worker sweep for the authenticated tenant."""
    res = await cold_email_outreach_service.process_queued_emails(
        session,
        tenant_id=context.tenant_id,
        ignore_jitter=ignore_jitter,
    )
    return {"success": True, "data": res}


@router.get("/outreach/unsubscribe", response_class=HTMLResponse)
async def unsubscribe_cold_email_get(
    token: str = Query(..., min_length=10),
    session: AsyncSession = Depends(get_db),
):
    """Public HMAC-verified 1-click unsubscribe landing page."""
    res = await cold_email_outreach_service.handle_unsubscribe(session, token)
    return HTMLResponse(
        content=(
            "<html><body style='font-family:sans-serif;padding:40px;max-width:520px;margin:auto'>"
            "<h2>You are unsubscribed</h2>"
            f"<p><strong>{res['email']}</strong> has been removed from future outreach emails.</p>"
            "</body></html>"
        ),
        status_code=200,
    )


@router.post("/outreach/unsubscribe")
async def unsubscribe_cold_email_post(
    token: str = Query(..., min_length=10),
    session: AsyncSession = Depends(get_db),
):
    """RFC 8058 One-Click List-Unsubscribe POST endpoint."""
    res = await cold_email_outreach_service.handle_unsubscribe(session, token)
    return {"success": True, "data": res}


@router.patch("/settings")
async def update_ri_tenant_settings(
    request: TenantSettingsUpdateRequest,
    context: TenantContext = Depends(require_permission("integrations.manage")),
    session: AsyncSession = Depends(get_db),
):
    row = await ri_competitor_and_diagnosis_service.get_or_create_tenant_settings(session, context.tenant_id)
    if request.qualify_threshold is not None:
        row.qualify_threshold = request.qualify_threshold
    if request.score_weights is not None:
        row.score_weights = request.score_weights
    if request.industry_value_estimates is not None:
        row.industry_value_estimates = request.industry_value_estimates
    if request.monthly_budget_usd is not None:
        row.monthly_budget_usd = request.monthly_budget_usd
    if request.max_pages_per_site is not None:
        row.max_pages_per_site = request.max_pages_per_site
    if request.sender_identity is not None:
        row.sender_identity = request.sender_identity
    await session.commit()
    await session.refresh(row)
    return {
        "success": True,
        "data": {
            "qualify_threshold": row.qualify_threshold,
            "score_weights": row.score_weights,
            "industry_value_estimates": row.industry_value_estimates,
            "monthly_budget_usd": row.monthly_budget_usd,
            "max_pages_per_site": row.max_pages_per_site,
            "sender_identity": row.sender_identity,
        },
    }


class ApproveQueueRequest(BaseModel):
    item_ids: List[uuid.UUID] = Field(..., min_length=1, max_length=100)
    scheduled_for: Optional[datetime] = None


@router.post("/outreach/approve-queue")
async def approve_and_queue_cold_emails(
    request: ApproveQueueRequest,
    context: TenantContext = Depends(require_permission("approvals.review")),
    session: AsyncSession = Depends(get_db),
):
    """Human-in-the-loop approval: move selected email drafts to `queued` for paced delivery."""
    res = await cold_email_outreach_service.approve_and_queue_outreach(
        session,
        tenant_id=context.tenant_id,
        item_ids=request.item_ids,
        actor_id=context.user_id,
        scheduled_for=request.scheduled_for,
    )
    return {"success": True, "data": res}


@router.get("/outreach/stats")
async def get_cold_email_outreach_stats(
    context: TenantContext = Depends(require_permission("tenant.read")),
    session: AsyncSession = Depends(get_db),
):
    """Return daily email send count, limit, provider mode, and DRY_RUN flag for active tenant."""
    stats = await cold_email_outreach_service.get_outreach_stats(session, context.tenant_id)
    return {"success": True, "data": stats}


@router.post("/outreach/process-queue")
async def process_cold_email_queue_tick(
    ignore_jitter: bool = Query(default=False),
    context: TenantContext = Depends(require_permission("approvals.review")),
    session: AsyncSession = Depends(get_db),
):
    """Manually trigger one paced cold email worker sweep for the authenticated tenant."""
    res = await cold_email_outreach_service.process_queued_emails(
        session,
        tenant_id=context.tenant_id,
        ignore_jitter=ignore_jitter,
    )
    return {"success": True, "data": res}


@router.get("/outreach/unsubscribe", response_class=HTMLResponse)
async def unsubscribe_cold_email_get(
    token: str = Query(..., min_length=10),
    session: AsyncSession = Depends(get_db),
):
    """Public HMAC-verified 1-click unsubscribe landing page."""
    res = await cold_email_outreach_service.handle_unsubscribe(session, token)
    return HTMLResponse(
        content=(
            "<html><body style='font-family:sans-serif;padding:40px;max-width:520px;margin:auto'>"
            "<h2>You are unsubscribed</h2>"
            f"<p><strong>{res['email']}</strong> has been removed from future outreach emails.</p>"
            "</body></html>"
        ),
        status_code=200,
    )


@router.post("/outreach/unsubscribe")
async def unsubscribe_cold_email_post(
    token: str = Query(..., min_length=10),
    session: AsyncSession = Depends(get_db),
):
    """RFC 8058 One-Click List-Unsubscribe POST endpoint."""
    res = await cold_email_outreach_service.handle_unsubscribe(session, token)
    return {"success": True, "data": res}
