-- Non-destructive migration for the native Cold Email Outreach & Sending Pipeline
-- Safe, additive, idempotent; preserves all existing rows and enforces strict RLS.

ALTER TABLE public.ri_outreach_queue
    ADD COLUMN IF NOT EXISTS approved_by UUID,
    ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS provider_message_id VARCHAR(255),
    ADD COLUMN IF NOT EXISTS error_message TEXT,
    ADD COLUMN IF NOT EXISTS retry_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS next_retry_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_attempt_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS is_dry_run BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE public.ri_outreach_queue
SET
    approved_by = COALESCE(approved_by, reviewer_id),
    approved_at = COALESCE(approved_at, reviewed_at)
WHERE reviewer_id IS NOT NULL
  AND (approved_by IS NULL OR approved_at IS NULL)
  AND status IN ('approved', 'scheduled', 'sent');

CREATE INDEX IF NOT EXISTS idx_ri_outreach_email_worker_poll
    ON public.ri_outreach_queue (status, scheduled_for, next_retry_at)
    WHERE channel = 'email';

CREATE INDEX IF NOT EXISTS idx_ri_outreach_tenant_daily_sent
    ON public.ri_outreach_queue (tenant_id, sent_at DESC)
    WHERE channel = 'email' AND status = 'sent';

CREATE TABLE IF NOT EXISTS public.ri_email_send_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    outreach_item_id UUID NOT NULL REFERENCES public.ri_outreach_queue(id) ON DELETE CASCADE,
    lead_id UUID REFERENCES public.hunter_leads(id) ON DELETE SET NULL,
    recipient VARCHAR(255) NOT NULL,
    provider VARCHAR(40) NOT NULL,
    dry_run BOOLEAN NOT NULL DEFAULT TRUE,
    attempt_number INTEGER NOT NULL DEFAULT 1,
    outcome VARCHAR(24) NOT NULL,
    provider_message_id VARCHAR(255),
    error_code VARCHAR(80),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ri_email_send_logs_tenant_created
    ON public.ri_email_send_logs (tenant_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ri_email_send_logs_item
    ON public.ri_email_send_logs (outreach_item_id, attempt_number);

CREATE INDEX IF NOT EXISTS idx_ri_email_send_logs_lead_id
    ON public.ri_email_send_logs (lead_id);

ALTER TABLE public.ri_outreach_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ri_suppression ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ri_email_send_logs ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'ri_email_send_logs'
          AND policyname = 'ri_email_send_logs_tenant_isolation_policy'
    ) THEN
        CREATE POLICY ri_email_send_logs_tenant_isolation_policy
            ON public.ri_email_send_logs
            FOR ALL
            TO authenticated
            USING (
                (SELECT public.is_tenant_member(tenant_id))
                OR (SELECT public.is_super_admin())
            )
            WITH CHECK (
                (SELECT public.is_tenant_member(tenant_id))
                OR (SELECT public.is_super_admin())
            );
    END IF;
END $$;

CREATE OR REPLACE FUNCTION public.touch_ri_outreach_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgname = 'trg_ri_outreach_queue_updated_at'
          AND tgrelid = 'public.ri_outreach_queue'::regclass
    ) THEN
        CREATE TRIGGER trg_ri_outreach_queue_updated_at
            BEFORE UPDATE ON public.ri_outreach_queue
            FOR EACH ROW
            EXECUTE FUNCTION public.touch_ri_outreach_updated_at();
    END IF;
END $$;
