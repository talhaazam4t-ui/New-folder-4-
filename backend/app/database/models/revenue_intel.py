"""Revenue Intelligence Network ORM models.

Reuses existing tables wherever possible:
- `hunter_leads`   -> canonical prospect / CRM record (linked by `lead_id`).
- `website_audits` -> raw SEO/performance audits (web_auditor_service).
- `services`       -> dynamic service catalog + package pricing.

New tables are prefixed `ri_` to avoid collisions. Every tenant-owned table carries
`tenant_id` and is protected by RLS in migration
`20261129000001_revenue_intelligence_network.sql`.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from app.database.models.base import Base, TimestampMixin
from app.database.models.tenant import GUID
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column


def _tenant_fk() -> Mapped[uuid.UUID]:
    return mapped_column(GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)


def _lead_fk(nullable: bool = False) -> Mapped[Optional[uuid.UUID]]:
    return mapped_column(GUID(), ForeignKey("hunter_leads.id", ondelete="CASCADE"), nullable=nullable, index=True)


class RiDiscoverySource(Base, TimestampMixin):
    """Global (non-tenant) registry of research sources with access/compliance status."""

    __tablename__ = "ri_discovery_sources"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    region: Mapped[str] = mapped_column(String(60), nullable=False)
    vertical: Mapped[str] = mapped_column(String(40), nullable=False)  # healthcare | legal | general
    base_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    access_method: Mapped[str] = mapped_column(String(40), nullable=False)
    availability: Mapped[str] = mapped_column(String(40), nullable=False)
    terms_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    robots_status: Mapped[str] = mapped_column(String(40), default="unchecked", nullable=False)
    requires_credentials: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    extraction_limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)


class RiResearchJob(Base, TimestampMixin):
    """Orchestrator job (discovery run or per-prospect intelligence pipeline)."""

    __tablename__ = "ri_research_jobs"
    __table_args__ = (Index("idx_ri_jobs_tenant_status", "tenant_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)  # discovery | prospect_pipeline | market_report
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    params: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)


class RiAgentLog(Base):
    """Per-agent execution log with retries, timing and usage/cost tracking."""

    __tablename__ = "ri_agent_logs"
    __table_args__ = (Index("idx_ri_agent_logs_job", "tenant_id", "job_id"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    job_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("ri_research_jobs.id", ondelete="CASCADE"), nullable=True, index=True
    )
    lead_id: Mapped[Optional[uuid.UUID]] = _lead_fk(nullable=True)
    agent: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # succeeded | failed | skipped
    attempts: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    input_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    output_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    browser_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    http_requests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    render_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.utcnow())


class RiEvidence(Base):
    """Evidence ledger. `kind` keeps verified facts, observations and AI inferences separate."""

    __tablename__ = "ri_evidence"
    __table_args__ = (
        Index("idx_ri_evidence_lead", "tenant_id", "lead_id"),
        UniqueConstraint("tenant_id", "lead_id", "field", "value_hash", name="uq_ri_evidence_dedupe"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # fact | observation | inference
    field: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    value_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.utcnow())


class RiCompetitorProfile(Base, TimestampMixin):
    __tablename__ = "ri_competitor_profiles"
    __table_args__ = (UniqueConstraint("tenant_id", "lead_id", "name_key", name="uq_ri_competitor"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_key: Mapped[str] = mapped_column(String(255), nullable=False)
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    profile: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    opportunity_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class RiDiagnosis(Base, TimestampMixin):
    """Business diagnosis + missed-call vulnerability + revenue-loss score (one current row per lead)."""

    __tablename__ = "ri_diagnoses"
    __table_args__ = (UniqueConstraint("tenant_id", "lead_id", name="uq_ri_diagnosis_lead"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    audit_label: Mapped[str] = mapped_column(String(160), nullable=False)
    website_audit: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    diagnosis: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    missed_call_signals: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    qualified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    service_matches: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    revenue_scenarios: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class RiSecretShopperTest(Base, TimestampMixin):
    """Authorized-line call test results only (never auto-dials prospects)."""

    __tablename__ = "ri_secret_shopper_tests"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    tested_number_e164: Mapped[str] = mapped_column(String(32), nullable=False)
    authorization_basis: Mapped[str] = mapped_column(String(60), nullable=False)
    authorized_by: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    scenario: Mapped[str] = mapped_column(String(80), nullable=False)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    after_hours: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    rings_before_answer: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    response_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    human_handoff_ok: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    recording_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class RiGeneratedAsset(Base, TimestampMixin):
    """Versioned PDFs, videos, scripts and subtitles stored in tenant-scoped storage."""

    __tablename__ = "ri_generated_assets"
    __table_args__ = (Index("idx_ri_assets_lead_kind", "tenant_id", "lead_id", "kind"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    demo_id: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # audit_pdf | proposal_pdf | video | storyboard | subtitles | audio
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(24), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(600), nullable=False)
    content_type: Mapped[str] = mapped_column(String(80), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)


class RiDemoProject(Base, TimestampMixin):
    __tablename__ = "ri_demo_projects"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    demo_type: Mapped[str] = mapped_column(String(48), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    voice: Mapped[str] = mapped_column(String(60), default="auto", nullable=False)
    script: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    render_info: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_simulation: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RiProposal(Base, TimestampMixin):
    __tablename__ = "ri_proposals"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    content: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    email_subject: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    email_body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    whatsapp_optin_draft: Mapped[str] = mapped_column(Text, default="", nullable=False)
    generated_by: Mapped[str] = mapped_column(String(60), default="deterministic_template", nullable=False)


OUTREACH_STATUSES = ("draft", "pending_approval", "approved", "rejected", "scheduled", "sent", "failed", "suppressed")


class RiOutreachItem(Base, TimestampMixin):
    """Human-in-the-loop approval queue. Nothing is sent without status=approved by a reviewer."""

    __tablename__ = "ri_outreach_queue"
    __table_args__ = (Index("idx_ri_outreach_tenant_status", "tenant_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    lead_id: Mapped[uuid.UUID] = _lead_fk()
    proposal_id: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)  # email | whatsapp
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending_approval", nullable=False)
    reviewer_id: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scheduled_for: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_dry_run: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    execution_result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    history: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class RiEmailSendLog(Base):
    """Per-attempt audit log for cold email outreach sends and dry-run simulations."""

    __tablename__ = "ri_email_send_logs"
    __table_args__ = (
        Index("idx_ri_email_send_logs_tenant_created", "tenant_id", "created_at"),
        Index("idx_ri_email_send_logs_item", "outreach_item_id", "attempt_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    outreach_item_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("ri_outreach_queue.id", ondelete="CASCADE"), nullable=False, index=True
    )
    lead_id: Mapped[Optional[uuid.UUID]] = _lead_fk(nullable=True)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)  # sent | dry_run | transient_error | permanent_error | opted_out
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class RiSuppression(Base, TimestampMixin):
    """Permanent suppression / opt-out / opt-in ledger, checked before every send."""

    __tablename__ = "ri_suppression"
    __table_args__ = (UniqueConstraint("tenant_id", "channel", "value_normalized", name="uq_ri_suppression"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    channel: Mapped[str] = mapped_column(String(16), nullable=False)  # email | whatsapp | domain | any
    value_normalized: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # suppressed | opted_in
    reason: Mapped[str] = mapped_column(String(120), nullable=False)
    source: Mapped[str] = mapped_column(String(60), default="manual", nullable=False)


class RiTenantSettings(Base, TimestampMixin):
    __tablename__ = "ri_tenant_settings"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    qualify_threshold: Mapped[int] = mapped_column(Integer, default=70, nullable=False)
    score_weights: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    industry_value_estimates: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    monthly_budget_usd: Mapped[float] = mapped_column(Float, default=20.0, nullable=False)
    max_pages_per_site: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    sender_identity: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
