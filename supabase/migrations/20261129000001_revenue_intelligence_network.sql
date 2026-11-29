-- Talox Autonomous Revenue Intelligence Network (Additive & Reversible Migration)
-- Reuses hunter_leads, website_audits, and services.
-- Every tenant-owned table enforces strict Row Level Security (RLS) via public.is_tenant_member(tenant_id) OR public.is_super_admin().

CREATE TABLE IF NOT EXISTS public.ri_discovery_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    key VARCHAR(80) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    region VARCHAR(60) NOT NULL,
    vertical VARCHAR(40) NOT NULL,
    base_url VARCHAR(300),
    access_method VARCHAR(40) NOT NULL,
    availability VARCHAR(40) NOT NULL,
    terms_notes TEXT NOT NULL DEFAULT '',
    robots_status VARCHAR(40) NOT NULL DEFAULT 'unchecked',
    requires_credentials BOOLEAN NOT NULL DEFAULT FALSE,
    extraction_limitations TEXT NOT NULL DEFAULT '',
    last_checked_at TIMESTAMPTZ,
    last_success_at TIMESTAMPTZ,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.ri_discovery_sources ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'ri_discovery_sources' AND policyname = 'ri_discovery_sources_read_policy'
    ) THEN
        CREATE POLICY ri_discovery_sources_read_policy
            ON public.ri_discovery_sources FOR SELECT TO authenticated USING (true);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'ri_discovery_sources' AND policyname = 'ri_discovery_sources_admin_write_policy'
    ) THEN
        CREATE POLICY ri_discovery_sources_admin_write_policy
            ON public.ri_discovery_sources FOR ALL TO authenticated
            USING (public.is_super_admin()) WITH CHECK (public.is_super_admin());
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS public.ri_research_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    job_type VARCHAR(40) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'queued',
    params JSONB NOT NULL DEFAULT '{}'::jsonb,
    result JSONB NOT NULL DEFAULT '{}'::jsonb,
    error TEXT,
    progress INTEGER NOT NULL DEFAULT 0,
    cancel_requested BOOLEAN NOT NULL DEFAULT FALSE,
    cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_by UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ri_jobs_tenant_status ON public.ri_research_jobs(tenant_id, status);
ALTER TABLE public.ri_research_jobs ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_agent_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    job_id UUID REFERENCES public.ri_research_jobs(id) ON DELETE CASCADE,
    lead_id UUID REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    agent VARCHAR(60) NOT NULL,
    status VARCHAR(24) NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 1,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    input_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    output_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    error TEXT,
    ai_tokens INTEGER NOT NULL DEFAULT 0,
    ai_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    browser_pages INTEGER NOT NULL DEFAULT 0,
    http_requests INTEGER NOT NULL DEFAULT 0,
    storage_bytes INTEGER NOT NULL DEFAULT 0,
    render_seconds DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ri_agent_logs_job ON public.ri_agent_logs(tenant_id, job_id);
ALTER TABLE public.ri_agent_logs ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    kind VARCHAR(16) NOT NULL,
    field VARCHAR(80) NOT NULL,
    value TEXT NOT NULL,
    value_hash VARCHAR(64) NOT NULL,
    evidence_url VARCHAR(1000),
    source_type VARCHAR(40) NOT NULL,
    method VARCHAR(40) NOT NULL,
    confidence DOUBLE PRECISION NOT NULL DEFAULT 0.5,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ri_evidence_dedupe UNIQUE (tenant_id, lead_id, field, value_hash)
);
CREATE INDEX IF NOT EXISTS idx_ri_evidence_lead ON public.ri_evidence(tenant_id, lead_id);
ALTER TABLE public.ri_evidence ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_competitor_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    name_key VARCHAR(255) NOT NULL,
    website VARCHAR(500),
    source VARCHAR(40) NOT NULL,
    profile JSONB NOT NULL DEFAULT '{}'::jsonb,
    opportunity_score INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ri_competitor UNIQUE (tenant_id, lead_id, name_key)
);
CREATE INDEX IF NOT EXISTS idx_ri_competitors_tenant_lead ON public.ri_competitor_profiles(tenant_id, lead_id);
ALTER TABLE public.ri_competitor_profiles ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_diagnoses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    audit_label VARCHAR(160) NOT NULL,
    website_audit JSONB NOT NULL DEFAULT '{}'::jsonb,
    diagnosis JSONB NOT NULL DEFAULT '{}'::jsonb,
    missed_call_signals JSONB NOT NULL DEFAULT '[]'::jsonb,
    score INTEGER NOT NULL DEFAULT 0,
    score_breakdown JSONB NOT NULL DEFAULT '{}'::jsonb,
    qualified BOOLEAN NOT NULL DEFAULT FALSE,
    service_matches JSONB NOT NULL DEFAULT '[]'::jsonb,
    revenue_scenarios JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ri_diagnosis_lead UNIQUE (tenant_id, lead_id)
);
CREATE INDEX IF NOT EXISTS idx_ri_diagnoses_tenant_score ON public.ri_diagnoses(tenant_id, score);
ALTER TABLE public.ri_diagnoses ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_secret_shopper_tests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    tested_number_e164 VARCHAR(32) NOT NULL,
    authorization_basis VARCHAR(60) NOT NULL,
    authorized_by UUID,
    scenario VARCHAR(80) NOT NULL,
    performed_at TIMESTAMPTZ NOT NULL,
    after_hours BOOLEAN NOT NULL DEFAULT FALSE,
    outcome VARCHAR(40) NOT NULL,
    rings_before_answer INTEGER,
    response_seconds DOUBLE PRECISION,
    human_handoff_ok BOOLEAN,
    recording_consent BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ri_shopper_tenant_lead ON public.ri_secret_shopper_tests(tenant_id, lead_id);
ALTER TABLE public.ri_secret_shopper_tests ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_generated_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    demo_id UUID,
    kind VARCHAR(32) NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    storage_backend VARCHAR(24) NOT NULL,
    storage_path VARCHAR(600) NOT NULL,
    content_type VARCHAR(80) NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    sha256 VARCHAR(64) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ri_assets_lead_kind ON public.ri_generated_assets(tenant_id, lead_id, kind);
ALTER TABLE public.ri_generated_assets ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_demo_projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    demo_type VARCHAR(48) NOT NULL,
    duration_seconds INTEGER NOT NULL DEFAULT 60,
    voice VARCHAR(60) NOT NULL DEFAULT 'auto',
    script JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'draft',
    render_info JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_simulation BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ri_demos_tenant_lead ON public.ri_demo_projects(tenant_id, lead_id);
ALTER TABLE public.ri_demo_projects ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_proposals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    status VARCHAR(24) NOT NULL DEFAULT 'draft',
    content JSONB NOT NULL DEFAULT '{}'::jsonb,
    email_subject VARCHAR(300) NOT NULL DEFAULT '',
    email_body TEXT NOT NULL DEFAULT '',
    whatsapp_optin_draft TEXT NOT NULL DEFAULT '',
    generated_by VARCHAR(60) NOT NULL DEFAULT 'deterministic_template',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ri_proposals_tenant_lead ON public.ri_proposals(tenant_id, lead_id);
ALTER TABLE public.ri_proposals ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_outreach_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    lead_id UUID NOT NULL REFERENCES public.hunter_leads(id) ON DELETE CASCADE,
    proposal_id UUID,
    channel VARCHAR(16) NOT NULL,
    recipient VARCHAR(255) NOT NULL,
    subject VARCHAR(300) NOT NULL DEFAULT '',
    body TEXT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'pending_approval',
    reviewer_id UUID,
    reviewed_at TIMESTAMPTZ,
    rejection_reason TEXT,
    scheduled_for TIMESTAMPTZ,
    sent_at TIMESTAMPTZ,
    execution_result JSONB NOT NULL DEFAULT '{}'::jsonb,
    history JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ri_outreach_tenant_status ON public.ri_outreach_queue(tenant_id, status);
ALTER TABLE public.ri_outreach_queue ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_suppression (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    channel VARCHAR(16) NOT NULL,
    value_normalized VARCHAR(255) NOT NULL,
    status VARCHAR(16) NOT NULL,
    reason VARCHAR(120) NOT NULL,
    source VARCHAR(60) NOT NULL DEFAULT 'manual',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ri_suppression UNIQUE (tenant_id, channel, value_normalized)
);
CREATE INDEX IF NOT EXISTS idx_ri_suppression_tenant ON public.ri_suppression(tenant_id, channel);
ALTER TABLE public.ri_suppression ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.ri_tenant_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL UNIQUE REFERENCES public.tenants(id) ON DELETE CASCADE,
    qualify_threshold INTEGER NOT NULL DEFAULT 70,
    score_weights JSONB NOT NULL DEFAULT '{}'::jsonb,
    industry_value_estimates JSONB NOT NULL DEFAULT '{}'::jsonb,
    monthly_budget_usd DOUBLE PRECISION NOT NULL DEFAULT 20.0,
    max_pages_per_site INTEGER NOT NULL DEFAULT 8,
    sender_identity JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE public.ri_tenant_settings ENABLE ROW LEVEL SECURITY;

-- Apply uniform strict tenant RLS policy across all 12 tenant-owned ri_ tables
DO $$
DECLARE
    tbl TEXT;
    pol TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'ri_research_jobs',
        'ri_agent_logs',
        'ri_evidence',
        'ri_competitor_profiles',
        'ri_diagnoses',
        'ri_secret_shopper_tests',
        'ri_generated_assets',
        'ri_demo_projects',
        'ri_proposals',
        'ri_outreach_queue',
        'ri_suppression',
        'ri_tenant_settings'
    ]
    LOOP
        pol := tbl || '_tenant_isolation_policy';
        IF NOT EXISTS (
            SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = tbl AND policyname = pol
        ) THEN
            EXECUTE format(
                'CREATE POLICY %I ON public.%I FOR ALL TO authenticated USING (public.is_tenant_member(tenant_id) OR public.is_super_admin()) WITH CHECK (public.is_tenant_member(tenant_id) OR public.is_super_admin())',
                pol, tbl
            );
        END IF;
    END LOOP;
END $$;

-- Reversible Down Migration Reference (commented for safety):
-- DROP TABLE IF EXISTS public.ri_tenant_settings, public.ri_suppression, public.ri_outreach_queue,
--   public.ri_proposals, public.ri_demo_projects, public.ri_generated_assets, public.ri_secret_shopper_tests,
--   public.ri_diagnoses, public.ri_competitor_profiles, public.ri_evidence, public.ri_agent_logs,
--   public.ri_research_jobs, public.ri_discovery_sources;
