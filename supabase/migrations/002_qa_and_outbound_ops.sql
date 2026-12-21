-- Phase 1: Per-Turn QA Logs, LLM Judge Fields, DNC, 3-Layer Memory, Scheduler, HITL Drafts & Funnel View
-- Idempotent migration enforcing strict app_metadata.tenant_id RLS.

BEGIN;

-- 1. Per-turn latency & LLM-as-a-Judge QA table
CREATE TABLE IF NOT EXISTS public.call_turns (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id text NOT NULL CHECK (tenant_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
  call_id text NOT NULL,
  turn_index integer NOT NULL CHECK (turn_index >= 0),
  turn_offset_sec numeric(10,3) NOT NULL DEFAULT 0,
  user_transcript text NOT NULL DEFAULT '',
  agent_generated_text text NOT NULL DEFAULT '',
  agent_spoken_text text NOT NULL DEFAULT '',
  was_interrupted boolean NOT NULL DEFAULT false,
  vad_eou_ms integer,
  stt_final_ms integer,
  llm_ttft_ms integer,
  tts_ttfb_ms integer,
  total_perceived_latency_ms integer,
  llm_provider_model text,
  conversation_stage text,
  context_message_count integer,
  prompt_tokens integer,
  context_score smallint CHECK (context_score IS NULL OR context_score BETWEEN 1 AND 5),
  did_reset_topic boolean NOT NULL DEFAULT false,
  repeated_question boolean NOT NULL DEFAULT false,
  ignored_previous_fact boolean NOT NULL DEFAULT false,
  eval_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_call_turns_call_turn UNIQUE (call_id, turn_index)
);

CREATE INDEX IF NOT EXISTS idx_call_turns_tenant_call_turn
  ON public.call_turns (tenant_id, call_id, turn_index);

CREATE INDEX IF NOT EXISTS idx_call_turns_tenant_qa_latency
  ON public.call_turns (tenant_id, did_reset_topic, total_perceived_latency_ms);

ALTER TABLE public.call_turns ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "call_turns_tenant_select" ON public.call_turns;
CREATE POLICY "call_turns_tenant_select"
  ON public.call_turns
  FOR SELECT
  TO authenticated
  USING (
    tenant_id = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

-- 2. Tenant-scoped Do-Not-Call (DNC) suppression list
CREATE TABLE IF NOT EXISTS public.dnc_list (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id text NOT NULL CHECK (tenant_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
  phone text NOT NULL CHECK (phone ~ '^\+[1-9][0-9]{6,14}$'),
  reason text,
  source text NOT NULL DEFAULT 'operator',
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_dnc_list_tenant_phone UNIQUE (tenant_id, phone)
);

CREATE INDEX IF NOT EXISTS idx_dnc_list_tenant_phone
  ON public.dnc_list (tenant_id, phone);

ALTER TABLE public.dnc_list ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "dnc_list_tenant_select" ON public.dnc_list;
CREATE POLICY "dnc_list_tenant_select"
  ON public.dnc_list
  FOR SELECT
  TO authenticated
  USING (
    tenant_id = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

-- 3. Cross-call 3-layer memory snapshots
CREATE TABLE IF NOT EXISTS public.lead_memory_snapshots (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id text NOT NULL CHECK (tenant_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
  lead_id text,
  phone text NOT NULL,
  last_call_id text,
  summary_3lines text,
  live_state_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  objections_raised text[] NOT NULL DEFAULT '{}'::text[],
  preferred_slot text,
  last_outcome text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_lead_memory_tenant_phone UNIQUE (tenant_id, phone)
);

CREATE INDEX IF NOT EXISTS idx_lead_memory_tenant_lead
  ON public.lead_memory_snapshots (tenant_id, lead_id);

ALTER TABLE public.lead_memory_snapshots ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "lead_memory_snapshots_tenant_select" ON public.lead_memory_snapshots;
CREATE POLICY "lead_memory_snapshots_tenant_select"
  ON public.lead_memory_snapshots
  FOR SELECT
  TO authenticated
  USING (
    tenant_id = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

-- 4. Timezone-aware outbound retry scheduler attempts
CREATE TABLE IF NOT EXISTS public.call_attempts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id text NOT NULL CHECK (tenant_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
  lead_id text,
  phone text NOT NULL,
  attempt_number integer NOT NULL DEFAULT 1 CHECK (attempt_number >= 1),
  scheduled_for timestamptz NOT NULL,
  lead_timezone text NOT NULL DEFAULT 'America/New_York',
  status text NOT NULL DEFAULT 'scheduled' CHECK (
    status IN ('scheduled', 'dispatched', 'completed', 'skipped_dnc', 'skipped_cap', 'paused', 'failed')
  ),
  call_id text,
  max_attempts integer NOT NULL DEFAULT 5 CHECK (max_attempts >= 1),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_call_attempts_tenant_sched
  ON public.call_attempts (tenant_id, status, scheduled_for);

ALTER TABLE public.call_attempts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "call_attempts_tenant_select" ON public.call_attempts;
CREATE POLICY "call_attempts_tenant_select"
  ON public.call_attempts
  FOR SELECT
  TO authenticated
  USING (
    tenant_id = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

-- 5. HITL post-call follow-up drafts (never auto-sent without approval)
CREATE TABLE IF NOT EXISTS public.post_call_drafts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id text NOT NULL CHECK (tenant_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
  call_id text NOT NULL,
  channel text NOT NULL CHECK (channel IN ('email', 'whatsapp')),
  recipient text NOT NULL,
  subject text,
  body text NOT NULL,
  status text NOT NULL DEFAULT 'pending_approval' CHECK (
    status IN ('pending_approval', 'approved', 'sent', 'rejected')
  ),
  approved_by text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_post_call_drafts_tenant_status
  ON public.post_call_drafts (tenant_id, status, created_at DESC);

ALTER TABLE public.post_call_drafts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "post_call_drafts_tenant_select" ON public.post_call_drafts;
CREATE POLICY "post_call_drafts_tenant_select"
  ON public.post_call_drafts
  FOR SELECT
  TO authenticated
  USING (
    tenant_id = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

-- 6. Tenant Voice OS safety caps, consent announcement & fact-sheet guardrails
CREATE TABLE IF NOT EXISTS public.tenant_voice_config (
  tenant_id text PRIMARY KEY CHECK (tenant_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
  daily_call_cap integer NOT NULL DEFAULT 50 CHECK (daily_call_cap >= 0),
  max_call_duration_sec integer NOT NULL DEFAULT 360 CHECK (max_call_duration_sec >= 30),
  daily_spend_cap_usd numeric(10,2) NOT NULL DEFAULT 15.00 CHECK (daily_spend_cap_usd >= 0),
  consent_announcement_enabled boolean NOT NULL DEFAULT false,
  caller_id_numbers text[] NOT NULL DEFAULT '{}'::text[],
  campaigns_paused boolean NOT NULL DEFAULT false,
  allowed_fact_sheet jsonb NOT NULL DEFAULT '{}'::jsonb,
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.tenant_voice_config ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "tenant_voice_config_tenant_select" ON public.tenant_voice_config;
CREATE POLICY "tenant_voice_config_tenant_select"
  ON public.tenant_voice_config
  FOR SELECT
  TO authenticated
  USING (
    tenant_id = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

-- 7. Outbound funnel metrics view (security_invoker = true so caller RLS applies)
CREATE OR REPLACE VIEW public.v_outbound_funnel_metrics
WITH (security_invoker = true) AS
SELECT
  cr.tenant_id,
  (cr.recorded_at AT TIME ZONE 'UTC')::date AS call_date,
  COUNT(*)::integer AS total_calls,
  ROUND(
    COUNT(*) FILTER (
      WHERE cr.disposition IS DISTINCT FROM 'no_answer'
        AND COALESCE(cr.duration_sec, 0) > 5
    )::numeric / NULLIF(COUNT(*), 0),
    4
  ) AS connect_rate,
  ROUND(
    COUNT(*) FILTER (WHERE COALESCE(cr.duration_sec, 0) >= 30)::numeric
    / NULLIF(COUNT(*) FILTER (WHERE cr.disposition IS DISTINCT FROM 'no_answer' AND COALESCE(cr.duration_sec, 0) > 5), 0),
    4
  ) AS retention_30s_rate,
  ROUND(
    COUNT(*) FILTER (
      WHERE cr.disposition IN ('booked', 'callback', 'follow_up')
        AND COALESCE(array_length(lms.objections_raised, 1), 0) > 0
    )::numeric
    / NULLIF(COUNT(*) FILTER (WHERE COALESCE(array_length(lms.objections_raised, 1), 0) > 0), 0),
    4
  ) AS objection_recovery_rate,
  ROUND(
    COUNT(*) FILTER (WHERE cr.disposition = 'booked')::numeric / NULLIF(COUNT(*), 0),
    4
  ) AS booking_rate,
  ROUND(
    COUNT(*) FILTER (
      WHERE cr.disposition = 'booked'
        AND COALESCE(lms.live_state_json ->> 'showed_up', 'false') = 'true'
    )::numeric / NULLIF(COUNT(*) FILTER (WHERE cr.disposition = 'booked'), 0),
    4
  ) AS show_up_rate
FROM public.call_recordings cr
LEFT JOIN public.lead_memory_snapshots lms
  ON lms.tenant_id = cr.tenant_id
 AND (lms.last_call_id = cr.call_id OR lms.phone = cr.remote_number)
WHERE cr.direction = 'outbound'
GROUP BY cr.tenant_id, (cr.recorded_at AT TIME ZONE 'UTC')::date;

COMMIT;
