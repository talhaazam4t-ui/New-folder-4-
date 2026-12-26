-- =============================================================================
-- Migration 003: Modular 1-Click Prompt & Playbook Box Storage (Inbound + Outbound)
-- Idempotent, additive DDL with strict RLS (public.is_super_admin() scoped)
-- =============================================================================

-- 1. Add structured Inbound modular prompt boxes JSON to public.vos_tenant_configs
ALTER TABLE public.vos_tenant_configs
    ADD COLUMN IF NOT EXISTS prompt_blocks_json jsonb NOT NULL DEFAULT '{}'::jsonb;

COMMENT ON COLUMN public.vos_tenant_configs.prompt_blocks_json IS
    'Structured 1-click Inbound Receptionist boxes (industry, 4-option tone/goal, ON/OFF services & prices, custom rules).';

-- 2. Admin-managed Outbound Sales Closer industry playbook boxes
CREATE TABLE IF NOT EXISTS public.outbound_playbook_boxes (
    niche_slug text PRIMARY KEY CHECK (niche_slug ~ '^[a-z0-9_-]{2,64}$'),
    display_name text NOT NULL,
    keywords text[] NOT NULL DEFAULT '{}',
    opening_hooks jsonb NOT NULL DEFAULT '[]'::jsonb,
    roi_anchor text NOT NULL DEFAULT '',
    diagnostic_question text NOT NULL DEFAULT '',
    closing_tricks jsonb NOT NULL DEFAULT '[]'::jsonb,
    objection_cards jsonb NOT NULL DEFAULT '[]'::jsonb,
    rate_card jsonb NOT NULL DEFAULT '{"starter_price":"$199/month","pro_price":"$299/month","setup_fee":"$0 setup fee","trial_offer":"7-day risk-free live test"}'::jsonb,
    custom_instructions text NOT NULL DEFAULT '',
    active boolean NOT NULL DEFAULT true,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_outbound_playbook_boxes_active
    ON public.outbound_playbook_boxes (active, updated_at DESC);

-- Auto-update updated_at with pinned search_path
CREATE OR REPLACE FUNCTION public.touch_outbound_playbook_boxes_updated_at()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_outbound_playbook_boxes_updated_at ON public.outbound_playbook_boxes;
CREATE TRIGGER trg_outbound_playbook_boxes_updated_at
    BEFORE UPDATE ON public.outbound_playbook_boxes
    FOR EACH ROW
    EXECUTE FUNCTION public.touch_outbound_playbook_boxes_updated_at();

-- Strict Row Level Security: Super Admin only (service_role bypasses for backend worker)
ALTER TABLE public.outbound_playbook_boxes ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'outbound_playbook_boxes'
          AND policyname = 'outbound_playbook_boxes_super_admin_all'
    ) THEN
        CREATE POLICY outbound_playbook_boxes_super_admin_all
            ON public.outbound_playbook_boxes
            FOR ALL
            TO authenticated
            USING (public.is_super_admin())
            WITH CHECK (public.is_super_admin());
    END IF;
END;
$$;
