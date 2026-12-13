-- Phase 1: Voice OS Multi-Tenant Row-Level Security & Tier Helpers
-- Target Supabase project: pmmduhflikdvddzpgwsi
-- Uses SECURITY INVOKER + SET search_path = public and (SELECT ...) initPlan caching.

-- 1. Tier entitlement helpers (RLS-safe, SECURITY INVOKER)
CREATE OR REPLACE FUNCTION public.vos_has_growth_or_enterprise_tier(p_tenant_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.vos_tenant_configs c
        WHERE c.tenant_id = p_tenant_id
          AND c.crm_dashboard_enabled = true
          AND c.status = 'active'
    );
$$;

CREATE OR REPLACE FUNCTION public.vos_has_enterprise_tier(p_tenant_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.vos_tenant_configs c
        WHERE c.tenant_id = p_tenant_id
          AND c.lead_gen_enabled = true
          AND c.status = 'active'
    );
$$;

-- 2. Enable RLS on every Voice OS table
ALTER TABLE public.vos_tenant_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_phone_numbers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_onboarding_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_calls ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_payment_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_outreach_campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vos_audit_logs ENABLE ROW LEVEL SECURITY;

-- 3. Drop/recreate policies idempotently (single combined permissive policy per command)

-- vos_tenant_configs
DROP POLICY IF EXISTS vos_tenant_configs_select ON public.vos_tenant_configs;
CREATE POLICY vos_tenant_configs_select ON public.vos_tenant_configs
    FOR SELECT TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_tenant_configs_insert ON public.vos_tenant_configs;
CREATE POLICY vos_tenant_configs_insert ON public.vos_tenant_configs
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_tenant_configs_update ON public.vos_tenant_configs;
CREATE POLICY vos_tenant_configs_update ON public.vos_tenant_configs
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)))
    WITH CHECK ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_tenant_configs_delete ON public.vos_tenant_configs;
CREATE POLICY vos_tenant_configs_delete ON public.vos_tenant_configs
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_phone_numbers
DROP POLICY IF EXISTS vos_phone_numbers_select ON public.vos_phone_numbers;
CREATE POLICY vos_phone_numbers_select ON public.vos_phone_numbers
    FOR SELECT TO authenticated
    USING ((SELECT public.is_super_admin()) OR (tenant_id IS NOT NULL AND (SELECT public.is_tenant_member(tenant_id))));

DROP POLICY IF EXISTS vos_phone_numbers_insert ON public.vos_phone_numbers;
CREATE POLICY vos_phone_numbers_insert ON public.vos_phone_numbers
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_phone_numbers_update ON public.vos_phone_numbers;
CREATE POLICY vos_phone_numbers_update ON public.vos_phone_numbers
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()))
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_phone_numbers_delete ON public.vos_phone_numbers;
CREATE POLICY vos_phone_numbers_delete ON public.vos_phone_numbers
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_onboarding_sessions
DROP POLICY IF EXISTS vos_onboarding_sessions_select ON public.vos_onboarding_sessions;
CREATE POLICY vos_onboarding_sessions_select ON public.vos_onboarding_sessions
    FOR SELECT TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_onboarding_sessions_insert ON public.vos_onboarding_sessions;
CREATE POLICY vos_onboarding_sessions_insert ON public.vos_onboarding_sessions
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_onboarding_sessions_update ON public.vos_onboarding_sessions;
CREATE POLICY vos_onboarding_sessions_update ON public.vos_onboarding_sessions
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)))
    WITH CHECK ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_onboarding_sessions_delete ON public.vos_onboarding_sessions;
CREATE POLICY vos_onboarding_sessions_delete ON public.vos_onboarding_sessions
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_calls
DROP POLICY IF EXISTS vos_calls_select ON public.vos_calls;
CREATE POLICY vos_calls_select ON public.vos_calls
    FOR SELECT TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_calls_insert ON public.vos_calls;
CREATE POLICY vos_calls_insert ON public.vos_calls
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_calls_update ON public.vos_calls;
CREATE POLICY vos_calls_update ON public.vos_calls
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()))
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_calls_delete ON public.vos_calls;
CREATE POLICY vos_calls_delete ON public.vos_calls
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_payment_links (Growth + Enterprise only for tenant members)
DROP POLICY IF EXISTS vos_payment_links_select ON public.vos_payment_links;
CREATE POLICY vos_payment_links_select ON public.vos_payment_links
    FOR SELECT TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_growth_or_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_payment_links_insert ON public.vos_payment_links;
CREATE POLICY vos_payment_links_insert ON public.vos_payment_links
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_growth_or_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_payment_links_update ON public.vos_payment_links;
CREATE POLICY vos_payment_links_update ON public.vos_payment_links
    FOR UPDATE TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_growth_or_enterprise_tier(tenant_id)))
    )
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_growth_or_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_payment_links_delete ON public.vos_payment_links;
CREATE POLICY vos_payment_links_delete ON public.vos_payment_links
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_outreach_campaigns (Enterprise only for tenant members)
DROP POLICY IF EXISTS vos_outreach_campaigns_select ON public.vos_outreach_campaigns;
CREATE POLICY vos_outreach_campaigns_select ON public.vos_outreach_campaigns
    FOR SELECT TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_outreach_campaigns_insert ON public.vos_outreach_campaigns;
CREATE POLICY vos_outreach_campaigns_insert ON public.vos_outreach_campaigns
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_outreach_campaigns_update ON public.vos_outreach_campaigns;
CREATE POLICY vos_outreach_campaigns_update ON public.vos_outreach_campaigns
    FOR UPDATE TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    )
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_outreach_campaigns_delete ON public.vos_outreach_campaigns;
CREATE POLICY vos_outreach_campaigns_delete ON public.vos_outreach_campaigns
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_leads (Enterprise only for tenant members)
DROP POLICY IF EXISTS vos_leads_select ON public.vos_leads;
CREATE POLICY vos_leads_select ON public.vos_leads
    FOR SELECT TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_leads_insert ON public.vos_leads;
CREATE POLICY vos_leads_insert ON public.vos_leads
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_leads_update ON public.vos_leads;
CREATE POLICY vos_leads_update ON public.vos_leads
    FOR UPDATE TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    )
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR ((SELECT public.is_tenant_member(tenant_id)) AND (SELECT public.vos_has_enterprise_tier(tenant_id)))
    );

DROP POLICY IF EXISTS vos_leads_delete ON public.vos_leads;
CREATE POLICY vos_leads_delete ON public.vos_leads
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_consent_records
DROP POLICY IF EXISTS vos_consent_records_select ON public.vos_consent_records;
CREATE POLICY vos_consent_records_select ON public.vos_consent_records
    FOR SELECT TO authenticated
    USING ((SELECT public.is_super_admin()) OR (tenant_id IS NOT NULL AND (SELECT public.is_tenant_member(tenant_id))));

DROP POLICY IF EXISTS vos_consent_records_insert ON public.vos_consent_records;
CREATE POLICY vos_consent_records_insert ON public.vos_consent_records
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()) OR (tenant_id IS NOT NULL AND (SELECT public.is_tenant_member(tenant_id))));

DROP POLICY IF EXISTS vos_consent_records_update ON public.vos_consent_records;
CREATE POLICY vos_consent_records_update ON public.vos_consent_records
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()))
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_consent_records_delete ON public.vos_consent_records;
CREATE POLICY vos_consent_records_delete ON public.vos_consent_records
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

-- vos_audit_logs (append-only for authenticated users; no UPDATE/DELETE policies)
DROP POLICY IF EXISTS vos_audit_logs_select ON public.vos_audit_logs;
CREATE POLICY vos_audit_logs_select ON public.vos_audit_logs
    FOR SELECT TO authenticated
    USING ((SELECT public.is_super_admin()) OR (tenant_id IS NOT NULL AND (SELECT public.is_tenant_member(tenant_id))));

DROP POLICY IF EXISTS vos_audit_logs_insert ON public.vos_audit_logs;
CREATE POLICY vos_audit_logs_insert ON public.vos_audit_logs
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()) OR (tenant_id IS NOT NULL AND (SELECT public.is_tenant_member(tenant_id))));
