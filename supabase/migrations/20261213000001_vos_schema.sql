-- Phase 1: Voice OS isolated PostgreSQL schema (non-destructive, additive, idempotent)
-- Target Supabase project: pmmduhflikdvddzpgwsi
-- All tables use the `vos_` prefix to preserve existing public.* tables cleanly.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Idempotent ENUM definitions
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_plan_tier' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_plan_tier AS ENUM ('starter', 'growth', 'enterprise');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_voice_provider_mode' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_voice_provider_mode AS ENUM ('open_source', 'retell_ai');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_onboarding_status' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_onboarding_status AS ENUM ('pending', 'ai_calling', 'human_requested', 'completed');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_agent_mode' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_agent_mode AS ENUM ('ai_agent', 'human_rep', 'hybrid');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_call_direction' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_call_direction AS ENUM ('inbound', 'outbound_onboarding', 'outbound_lead');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_lead_status' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_lead_status AS ENUM ('new', 'approved_for_call', 'queued', 'calling', 'interested', 'not_interested', 'do_not_call', 'converted');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_campaign_status' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_campaign_status AS ENUM ('draft', 'pending_human_approval', 'approved', 'running', 'paused', 'completed');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_payment_link_status' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_payment_link_status AS ENUM ('pending', 'sent', 'paid', 'expired', 'failed');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vos_consent_jurisdiction' AND n.nspname = 'public') THEN
        CREATE TYPE public.vos_consent_jurisdiction AS ENUM ('us_tcpa', 'eu_gdpr', 'ca_casl', 'global_dnc');
    END IF;
END $$;

-- 2. Tenant voice configuration & tier entitlements (1:1 with public.tenants)
CREATE TABLE IF NOT EXISTS public.vos_tenant_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL UNIQUE REFERENCES public.tenants(id) ON DELETE CASCADE,
    business_name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    plan_tier public.vos_plan_tier NOT NULL DEFAULT 'starter',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended', 'trial')),
    monthly_minute_limit INT NOT NULL DEFAULT 300 CHECK (monthly_minute_limit >= 0),
    minutes_used NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (minutes_used >= 0),
    onboarding_status public.vos_onboarding_status NOT NULL DEFAULT 'pending',
    active_mode public.vos_agent_mode NOT NULL DEFAULT 'ai_agent',
    primary_voice_provider public.vos_voice_provider_mode NOT NULL DEFAULT 'open_source',
    onboarding_voice_provider public.vos_voice_provider_mode NOT NULL DEFAULT 'open_source',
    retell_agent_id TEXT NULL,
    human_fallback_phone_e164 TEXT NULL,
    business_phone_e164 TEXT NULL,
    business_hours JSONB NOT NULL DEFAULT '{}'::jsonb,
    services JSONB NOT NULL DEFAULT '[]'::jsonb,
    faqs JSONB NOT NULL DEFAULT '[]'::jsonb,
    greeting_message TEXT NULL,
    custom_system_prompt TEXT NULL,
    stt_engine TEXT NOT NULL DEFAULT 'groq_whisper',
    tts_engine TEXT NOT NULL DEFAULT 'kokoro',
    voice_id TEXT NOT NULL DEFAULT 'af_bella',
    llm_model TEXT NOT NULL DEFAULT 'deepseek-chat',
    language TEXT NOT NULL DEFAULT 'en',
    enable_rnnoise BOOLEAN NOT NULL DEFAULT true,
    enable_silero_vad BOOLEAN NOT NULL DEFAULT true,
    timezone TEXT NOT NULL DEFAULT 'America/New_York',
    calcom_event_type_id TEXT NULL,
    crm_dashboard_enabled BOOLEAN GENERATED ALWAYS AS (plan_tier IN ('growth', 'enterprise')) STORED,
    lead_gen_enabled BOOLEAN GENERATED ALWAYS AS (plan_tier = 'enterprise') STORED,
    payment_links_enabled BOOLEAN GENERATED ALWAYS AS (plan_tier IN ('growth', 'enterprise')) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Telecom DID / SIP trunk assignments (Telnyx primary, VoIP.ms fallback)
CREATE TABLE IF NOT EXISTS public.vos_phone_numbers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NULL REFERENCES public.tenants(id) ON DELETE SET NULL,
    e164_number TEXT NOT NULL UNIQUE,
    friendly_name TEXT NULL,
    sip_provider TEXT NOT NULL DEFAULT 'telnyx' CHECK (sip_provider IN ('telnyx', 'voipms')),
    sip_trunk_username TEXT NULL,
    stir_shaken_verified BOOLEAN NOT NULL DEFAULT false,
    a2p_10dlc_enabled BOOLEAN NOT NULL DEFAULT false,
    routing_purpose TEXT NOT NULL DEFAULT 'inbound_receptionist' CHECK (routing_purpose IN ('inbound_receptionist', 'onboarding_outbound', 'lead_outreach')),
    assigned_engine public.vos_voice_provider_mode NOT NULL DEFAULT 'open_source',
    is_active BOOLEAN NOT NULL DEFAULT true,
    assigned_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. AI/Human client onboarding sessions
CREATE TABLE IF NOT EXISTS public.vos_onboarding_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    requested_mode TEXT NOT NULL DEFAULT 'ai_call' CHECK (requested_mode IN ('ai_call', 'human_call', 'manual_form')),
    target_phone_e164 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'in_progress', 'awaiting_review', 'applied', 'failed')),
    livekit_room_name TEXT NULL,
    extracted_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    transcript JSONB NOT NULL DEFAULT '[]'::jsonb,
    auto_apply_to_profile BOOLEAN NOT NULL DEFAULT true,
    assigned_human_rep_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    completed_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 5. Voice OS calls & transcripts
CREATE TABLE IF NOT EXISTS public.vos_calls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    phone_number_id UUID NULL REFERENCES public.vos_phone_numbers(id) ON DELETE SET NULL,
    voice_provider public.vos_voice_provider_mode NOT NULL DEFAULT 'open_source',
    direction public.vos_call_direction NOT NULL,
    caller_e164 TEXT NOT NULL,
    callee_e164 TEXT NOT NULL,
    handled_by TEXT NOT NULL DEFAULT 'ai_agent' CHECK (handled_by IN ('ai_agent', 'human_rep', 'transferred_to_human')),
    livekit_room_name TEXT NULL,
    sip_call_id TEXT NULL,
    status TEXT NOT NULL DEFAULT 'ringing' CHECK (status IN ('ringing', 'in_progress', 'completed', 'failed', 'no_answer', 'busy', 'voicemail')),
    tcpa_disclosure_played BOOLEAN NOT NULL DEFAULT false,
    amd_result TEXT NULL CHECK (amd_result IS NULL OR amd_result IN ('human', 'machine', 'unknown')),
    dtmf_inputs JSONB NOT NULL DEFAULT '[]'::jsonb,
    transcript JSONB NOT NULL DEFAULT '[]'::jsonb,
    summary TEXT NULL,
    sentiment TEXT NULL,
    duration_seconds INT NOT NULL DEFAULT 0 CHECK (duration_seconds >= 0),
    estimated_cost_usd NUMERIC(10, 4) NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 6. PCI-safe hosted payment links (Lemon Squeezy / Stripe)
CREATE TABLE IF NOT EXISTS public.vos_payment_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    call_id UUID NULL REFERENCES public.vos_calls(id) ON DELETE SET NULL,
    provider TEXT NOT NULL DEFAULT 'lemon_squeezy' CHECK (provider IN ('lemon_squeezy', 'stripe')),
    checkout_url TEXT NOT NULL,
    external_checkout_id TEXT NULL,
    amount_cents INT NOT NULL CHECK (amount_cents > 0),
    currency TEXT NOT NULL DEFAULT 'USD',
    customer_phone_e164 TEXT NULL,
    customer_email TEXT NULL,
    status public.vos_payment_link_status NOT NULL DEFAULT 'pending',
    paid_at TIMESTAMPTZ NULL,
    expires_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 7. Enterprise outbound campaigns (human-approval gated)
CREATE TABLE IF NOT EXISTS public.vos_outreach_campaigns (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    niche_keyword TEXT NOT NULL,
    location_query TEXT NOT NULL,
    status public.vos_campaign_status NOT NULL DEFAULT 'draft',
    calling_window_start TIME NOT NULL DEFAULT '09:00:00',
    calling_window_end TIME NOT NULL DEFAULT '17:30:00',
    daily_call_cap INT NOT NULL DEFAULT 50 CHECK (daily_call_cap > 0),
    script_prompt TEXT NULL,
    approved_by_user_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    approved_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 8. Enterprise voice leads (OSM discovery + human-approved dialing)
CREATE TABLE IF NOT EXISTS public.vos_leads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    campaign_id UUID NULL REFERENCES public.vos_outreach_campaigns(id) ON DELETE SET NULL,
    business_name TEXT NOT NULL,
    phone_e164 TEXT NOT NULL,
    website_url TEXT NULL,
    address TEXT NULL,
    city TEXT NULL,
    state_or_country TEXT NULL,
    category TEXT NULL,
    source TEXT NOT NULL DEFAULT 'osm_overpass',
    status public.vos_lead_status NOT NULL DEFAULT 'new',
    dnc_flag BOOLEAN NOT NULL DEFAULT false,
    lead_score INT NOT NULL DEFAULT 0 CHECK (lead_score BETWEEN 0 AND 100),
    attempt_count INT NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    last_called_at TIMESTAMPTZ NULL,
    notes TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_vos_leads_tenant_phone UNIQUE (tenant_id, phone_e164)
);

-- 9. GDPR / TCPA / CASL / DNC consent evidence ledger
CREATE TABLE IF NOT EXISTS public.vos_consent_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    phone_e164 TEXT NULL,
    email TEXT NULL,
    jurisdiction public.vos_consent_jurisdiction NOT NULL,
    consent_type TEXT NOT NULL CHECK (consent_type IN ('opt_in', 'opt_out', 'erasure_request', 'tcpa_recording_disclosure')),
    consent_granted BOOLEAN NOT NULL,
    evidence_source TEXT NOT NULL,
    ip_address TEXT NULL,
    recorded_by_user_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 10. Append-only Voice OS audit log
CREATE TABLE IF NOT EXISTS public.vos_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    tenant_id UUID NULL REFERENCES public.tenants(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    target_table TEXT NOT NULL,
    target_id TEXT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 11. Performance & FK covering indexes
CREATE INDEX IF NOT EXISTS idx_vos_tenant_configs_tier ON public.vos_tenant_configs (plan_tier, status);
CREATE INDEX IF NOT EXISTS idx_vos_phone_numbers_tenant ON public.vos_phone_numbers (tenant_id);
CREATE INDEX IF NOT EXISTS idx_vos_phone_numbers_active_did ON public.vos_phone_numbers (e164_number) WHERE is_active = true;
CREATE INDEX IF NOT EXISTS idx_vos_onboarding_tenant_status ON public.vos_onboarding_sessions (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_vos_onboarding_rep ON public.vos_onboarding_sessions (assigned_human_rep_id);
CREATE INDEX IF NOT EXISTS idx_vos_calls_tenant_started ON public.vos_calls (tenant_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_vos_calls_phone_number ON public.vos_calls (phone_number_id);
CREATE INDEX IF NOT EXISTS idx_vos_payment_links_tenant_status ON public.vos_payment_links (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_vos_payment_links_call ON public.vos_payment_links (call_id);
CREATE INDEX IF NOT EXISTS idx_vos_campaigns_tenant_status ON public.vos_outreach_campaigns (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_vos_campaigns_approved_by ON public.vos_outreach_campaigns (approved_by_user_id);
CREATE INDEX IF NOT EXISTS idx_vos_leads_tenant_status ON public.vos_leads (tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_vos_leads_campaign ON public.vos_leads (campaign_id);
CREATE INDEX IF NOT EXISTS idx_vos_consent_tenant_phone ON public.vos_consent_records (tenant_id, phone_e164);
CREATE INDEX IF NOT EXISTS idx_vos_consent_recorded_by ON public.vos_consent_records (recorded_by_user_id);
CREATE INDEX IF NOT EXISTS idx_vos_audit_tenant_created ON public.vos_audit_logs (tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_vos_audit_actor ON public.vos_audit_logs (actor_user_id);
