-- Phase 1: Private Call Recordings Bucket, Table & Multi-Tenant RLS (app_metadata.tenant_id)
-- Idempotent migration. Do NOT run destructively; writes are performed by backend service_role only.

BEGIN;

-- 1. Private Supabase Storage bucket for stereo call recordings
INSERT INTO storage.buckets (id, name, public)
VALUES ('call-recordings', 'call-recordings', false)
ON CONFLICT (id) DO UPDATE
SET public = false;

-- 2. Storage RLS policy: authenticated users may SELECT only objects under tenants/<app_metadata.tenant_id>/...
DROP POLICY IF EXISTS "call_recordings_storage_tenant_select" ON storage.objects;
CREATE POLICY "call_recordings_storage_tenant_select"
  ON storage.objects
  FOR SELECT
  TO authenticated
  USING (
    bucket_id = 'call-recordings'
    AND (storage.foldername(name))[1] = 'tenants'
    AND (storage.foldername(name))[2] = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

-- 3. Stereo Call Recordings metadata table
CREATE TABLE IF NOT EXISTS public.call_recordings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id text NOT NULL CHECK (tenant_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
  call_id text NOT NULL UNIQUE,
  direction text NOT NULL CHECK (direction IN ('inbound', 'outbound')),
  source_mode text NOT NULL DEFAULT 'ai_agent' CHECK (source_mode IN ('ai_agent', 'manual_browser', 'manual_bridge')),
  remote_number text,
  local_number text,
  storage_backend text NOT NULL DEFAULT 'supabase' CHECK (storage_backend IN ('supabase', 's3')),
  storage_bucket text NOT NULL DEFAULT 'call-recordings',
  storage_path text NOT NULL,
  channel_map jsonb NOT NULL DEFAULT '{"left":"remote_pstn","right":"agent"}'::jsonb,
  sample_rate_hz integer CHECK (sample_rate_hz IS NULL OR sample_rate_hz > 0),
  duration_sec numeric(10,2),
  size_bytes bigint,
  sha256_hex text,
  disposition text CHECK (
    disposition IS NULL
    OR disposition IN ('booked', 'callback', 'follow_up', 'voicemail', 'not_interested', 'dnc', 'no_answer')
  ),
  operator_notes text,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_call_recordings_tenant_recorded_at
  ON public.call_recordings (tenant_id, recorded_at DESC);

ALTER TABLE public.call_recordings ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "call_recordings_tenant_select" ON public.call_recordings;
CREATE POLICY "call_recordings_tenant_select"
  ON public.call_recordings
  FOR SELECT
  TO authenticated
  USING (
    tenant_id = ((SELECT auth.jwt()) -> 'app_metadata' ->> 'tenant_id')
  );

COMMIT;
