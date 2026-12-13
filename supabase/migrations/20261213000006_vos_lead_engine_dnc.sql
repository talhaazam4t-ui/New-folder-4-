-- Phase 5: Voice OS Enterprise Lead Discovery, Global/Tenant DNC Registry & Campaign Controls
-- Target Supabase project: pmmduhflikdvddzpgwsi
-- Isolated via `vos_` prefix; preserves legacy leads and outreach tables cleanly.

-- 1. Global & Tenant Do-Not-Call (DNC) suppression ledger
CREATE TABLE IF NOT EXISTS public.vos_dnc_registry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    phone_e164 TEXT NOT NULL,
    reason TEXT NULL,
    source TEXT NOT NULL CHECK (
        source IN ('ai_call_opt_out', 'manual_admin', 'manual_client', 'invalid_number')
    ),
    created_by_user_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_vos_dnc_scope_phone
    ON public.vos_dnc_registry (
        COALESCE(tenant_id, '00000000-0000-0000-0000-000000000000'::uuid),
        phone_e164
    );
CREATE INDEX IF NOT EXISTS idx_vos_dnc_tenant ON public.vos_dnc_registry (tenant_id);
CREATE INDEX IF NOT EXISTS idx_vos_dnc_created_by ON public.vos_dnc_registry (created_by_user_id);

ALTER TABLE public.vos_dnc_registry ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS vos_dnc_select ON public.vos_dnc_registry;
CREATE POLICY vos_dnc_select ON public.vos_dnc_registry
    FOR SELECT TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR (
            tenant_id IS NOT NULL
            AND (SELECT public.is_tenant_member(tenant_id))
            AND (SELECT public.vos_has_enterprise_tier(tenant_id))
        )
    );

DROP POLICY IF EXISTS vos_dnc_insert ON public.vos_dnc_registry;
CREATE POLICY vos_dnc_insert ON public.vos_dnc_registry
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR (
            tenant_id IS NOT NULL
            AND (SELECT public.is_tenant_member(tenant_id))
            AND (SELECT public.vos_has_enterprise_tier(tenant_id))
        )
    );

DROP POLICY IF EXISTS vos_dnc_update ON public.vos_dnc_registry;
CREATE POLICY vos_dnc_update ON public.vos_dnc_registry
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()))
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_dnc_delete ON public.vos_dnc_registry;
CREATE POLICY vos_dnc_delete ON public.vos_dnc_registry
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- 2. Async OSM Overpass + ethical website enrichment discovery jobs
CREATE TABLE IF NOT EXISTS public.vos_lead_discovery_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    campaign_id UUID NULL REFERENCES public.vos_outreach_campaigns(id) ON DELETE SET NULL,
    niche_keyword TEXT NOT NULL,
    osm_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    location_query TEXT NOT NULL,
    radius_meters INT NOT NULL DEFAULT 5000 CHECK (radius_meters BETWEEN 500 AND 50000),
    max_results INT NOT NULL DEFAULT 50 CHECK (max_results BETWEEN 1 AND 500),
    enrich_websites BOOLEAN NOT NULL DEFAULT true,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    leads_found_count INT NOT NULL DEFAULT 0 CHECK (leads_found_count >= 0),
    leads_with_phone_count INT NOT NULL DEFAULT 0 CHECK (leads_with_phone_count >= 0),
    duplicates_skipped_count INT NOT NULL DEFAULT 0 CHECK (duplicates_skipped_count >= 0),
    error_message TEXT NULL,
    created_by_user_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    started_at TIMESTAMPTZ NULL,
    completed_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_vos_discovery_jobs_tenant
    ON public.vos_lead_discovery_jobs (tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_vos_discovery_jobs_campaign
    ON public.vos_lead_discovery_jobs (campaign_id);
CREATE INDEX IF NOT EXISTS idx_vos_discovery_jobs_created_by
    ON public.vos_lead_discovery_jobs (created_by_user_id);

ALTER TABLE public.vos_lead_discovery_jobs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS vos_discovery_jobs_select ON public.vos_lead_discovery_jobs;
CREATE POLICY vos_discovery_jobs_select ON public.vos_lead_discovery_jobs
    FOR SELECT TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_discovery_jobs_insert ON public.vos_lead_discovery_jobs;
CREATE POLICY vos_discovery_jobs_insert ON public.vos_lead_discovery_jobs
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_discovery_jobs_update ON public.vos_lead_discovery_jobs;
CREATE POLICY vos_discovery_jobs_update ON public.vos_lead_discovery_jobs
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()))
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_discovery_jobs_delete ON public.vos_lead_discovery_jobs;
CREATE POLICY vos_discovery_jobs_delete ON public.vos_lead_discovery_jobs
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- 3. Extend public.vos_leads & public.vos_outreach_campaigns cleanly
ALTER TABLE public.vos_leads
    ADD COLUMN IF NOT EXISTS email TEXT NULL,
    ADD COLUMN IF NOT EXISTS website_summary TEXT NULL,
    ADD COLUMN IF NOT EXISTS call_outcome TEXT NULL,
    ADD COLUMN IF NOT EXISTS next_eligible_call_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS approved_by_user_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ NULL;

CREATE INDEX IF NOT EXISTS idx_vos_leads_approved_by ON public.vos_leads (approved_by_user_id);

ALTER TABLE public.vos_outreach_campaigns
    ADD COLUMN IF NOT EXISTS timezone TEXT NOT NULL DEFAULT 'America/New_York',
    ADD COLUMN IF NOT EXISTS max_attempts_per_lead INT NOT NULL DEFAULT 2,
    ADD COLUMN IF NOT EXISTS cooldown_hours_between_attempts INT NOT NULL DEFAULT 24,
    ADD COLUMN IF NOT EXISTS calls_placed_today INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS calls_placed_date DATE NOT NULL DEFAULT CURRENT_DATE,
    ADD COLUMN IF NOT EXISTS offer_summary TEXT NULL,
    ADD COLUMN IF NOT EXISTS transfer_hot_leads_to_human BOOLEAN NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS allow_in_call_payment_link BOOLEAN NOT NULL DEFAULT false;

-- 4. DNC check helper (SECURITY INVOKER, pinned search_path)
CREATE OR REPLACE FUNCTION public.vos_is_phone_on_dnc(p_tenant_id UUID, p_phone_e164 TEXT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.vos_dnc_registry d
        WHERE d.phone_e164 = p_phone_e164
          AND (d.tenant_id IS NULL OR d.tenant_id = p_tenant_id)
    );
$$;
