-- Phase 4: Voice OS AI Onboarding Progress, Human Handoff Queue & Atomic Profile Apply
-- Target Supabase project: pmmduhflikdvddzpgwsi
-- Isolated via `vos_` prefix; preserves retell_agent_id and calcom_event_type_id cleanly.

-- 1. Extend vos_onboarding_sessions for progressive save, retry caps & validation
ALTER TABLE public.vos_onboarding_sessions
    ADD COLUMN IF NOT EXISTS attempt_count INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS max_attempts INT NOT NULL DEFAULT 2,
    ADD COLUMN IF NOT EXISTS last_attempt_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS current_stage TEXT NOT NULL DEFAULT 'greeting',
    ADD COLUMN IF NOT EXISTS client_confirmed_verbally BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS human_handoff_requested BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS handoff_reason TEXT NULL,
    ADD COLUMN IF NOT EXISTS generated_system_prompt TEXT NULL,
    ADD COLUMN IF NOT EXISTS validation_errors JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS consent_confirmed_at TIMESTAMPTZ NOT NULL DEFAULT now();

-- 2. Human representative onboarding & live-escalation queue
CREATE TABLE IF NOT EXISTS public.vos_human_handoff_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    onboarding_session_id UUID NULL REFERENCES public.vos_onboarding_sessions(id) ON DELETE SET NULL,
    call_id UUID NULL REFERENCES public.vos_calls(id) ON DELETE SET NULL,
    request_type TEXT NOT NULL CHECK (
        request_type IN (
            'onboarding_human_call',
            'onboarding_midcall_escalation',
            'live_receptionist_takeover'
        )
    ),
    priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal', 'urgent')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'claimed', 'in_call', 'resolved', 'cancelled')
    ),
    target_phone_e164 TEXT NOT NULL,
    livekit_room_name TEXT NULL,
    assigned_rep_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    context_summary TEXT NOT NULL DEFAULT '',
    claimed_at TIMESTAMPTZ NULL,
    resolved_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_vos_handoff_status_priority
    ON public.vos_human_handoff_queue (status, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_vos_handoff_tenant
    ON public.vos_human_handoff_queue (tenant_id);
CREATE INDEX IF NOT EXISTS idx_vos_handoff_session
    ON public.vos_human_handoff_queue (onboarding_session_id);
CREATE INDEX IF NOT EXISTS idx_vos_handoff_call
    ON public.vos_human_handoff_queue (call_id);
CREATE INDEX IF NOT EXISTS idx_vos_handoff_rep
    ON public.vos_human_handoff_queue (assigned_rep_id);

-- 3. Strict Multi-Tenant + Human Rep RLS on vos_human_handoff_queue
ALTER TABLE public.vos_human_handoff_queue ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS vos_handoff_select ON public.vos_human_handoff_queue;
CREATE POLICY vos_handoff_select ON public.vos_human_handoff_queue
    FOR SELECT TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR (
            (((SELECT auth.jwt()) -> 'app_metadata' ->> 'role') = 'human_rep')
            AND (status = 'pending' OR assigned_rep_id = (SELECT auth.uid()))
        )
        OR (SELECT public.is_tenant_member(tenant_id))
    );

DROP POLICY IF EXISTS vos_handoff_insert ON public.vos_human_handoff_queue;
CREATE POLICY vos_handoff_insert ON public.vos_human_handoff_queue
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR (((SELECT auth.jwt()) -> 'app_metadata' ->> 'role') = 'human_rep')
        OR (SELECT public.is_tenant_member(tenant_id))
    );

DROP POLICY IF EXISTS vos_handoff_update ON public.vos_human_handoff_queue;
CREATE POLICY vos_handoff_update ON public.vos_human_handoff_queue
    FOR UPDATE TO authenticated
    USING (
        (SELECT public.is_super_admin())
        OR (
            (((SELECT auth.jwt()) -> 'app_metadata' ->> 'role') = 'human_rep')
            AND (status = 'pending' OR assigned_rep_id = (SELECT auth.uid()))
        )
    )
    WITH CHECK (
        (SELECT public.is_super_admin())
        OR (
            (((SELECT auth.jwt()) -> 'app_metadata' ->> 'role') = 'human_rep')
            AND (status IN ('pending', 'claimed', 'in_call', 'resolved', 'cancelled') AND assigned_rep_id = (SELECT auth.uid()))
        )
    );

DROP POLICY IF EXISTS vos_handoff_delete ON public.vos_human_handoff_queue;
CREATE POLICY vos_handoff_delete ON public.vos_human_handoff_queue
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

DROP TRIGGER IF EXISTS trg_vos_human_handoff_queue_updated_at ON public.vos_human_handoff_queue;
CREATE TRIGGER trg_vos_human_handoff_queue_updated_at
    BEFORE UPDATE ON public.vos_human_handoff_queue
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();

-- 4. Upgrade atomic onboarding apply helper (preserves retell_agent_id & calcom_event_type_id)
CREATE OR REPLACE FUNCTION public.vos_apply_onboarding_data_to_tenant(p_session_id UUID)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
    v_session public.vos_onboarding_sessions%ROWTYPE;
    v_updated public.vos_tenant_configs%ROWTYPE;
    v_data JSONB;
BEGIN
    SELECT * INTO v_session
    FROM public.vos_onboarding_sessions
    WHERE id = p_session_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Onboarding session % not found', p_session_id
            USING ERRCODE = 'P0002';
    END IF;

    IF auth.role() = 'authenticated'
       AND NOT public.is_super_admin()
       AND (((auth.jwt()) -> 'app_metadata' ->> 'role') IS DISTINCT FROM 'human_rep')
       AND NOT public.is_tenant_member(v_session.tenant_id) THEN
        RAISE EXCEPTION 'Unauthorized to apply onboarding session %', p_session_id
            USING ERRCODE = '42501';
    END IF;

    v_data := COALESCE(v_session.extracted_data, '{}'::jsonb);

    UPDATE public.vos_tenant_configs
    SET
        business_name = COALESCE(NULLIF(trim(v_data->>'business_name'), ''), business_name),
        business_hours = COALESCE(v_data->'business_hours', business_hours),
        services = COALESCE(v_data->'services', services),
        faqs = COALESCE(v_data->'faqs', faqs),
        greeting_message = COALESCE(NULLIF(v_data->>'greeting_message', ''), greeting_message),
        timezone = COALESCE(NULLIF(v_data->>'timezone', ''), timezone),
        language = COALESCE(NULLIF(v_data->>'language', ''), language),
        voice_id = COALESCE(NULLIF(v_data->>'voice_id', ''), voice_id),
        human_fallback_phone_e164 = COALESCE(NULLIF(v_data->>'human_fallback_phone_e164', ''), human_fallback_phone_e164),
        booking_provider = COALESCE(NULLIF(v_data->>'booking_provider', ''), booking_provider),
        booking_enabled = COALESCE((v_data->>'booking_enabled')::boolean, booking_enabled),
        booking_slot_duration_minutes = COALESCE((v_data->>'booking_slot_duration_minutes')::int, booking_slot_duration_minutes),
        booking_buffer_minutes = COALESCE((v_data->>'booking_buffer_minutes')::int, booking_buffer_minutes),
        custom_system_prompt = COALESCE(
            NULLIF(v_data->>'custom_system_prompt', ''),
            NULLIF(v_session.generated_system_prompt, ''),
            custom_system_prompt
        ),
        onboarding_status = 'completed'
    WHERE tenant_id = v_session.tenant_id
    RETURNING * INTO v_updated;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'vos_tenant_configs record missing for tenant %', v_session.tenant_id
            USING ERRCODE = 'P0002';
    END IF;

    UPDATE public.vos_onboarding_sessions
    SET status = 'applied',
        current_stage = 'completed',
        completed_at = COALESCE(completed_at, now())
    WHERE id = p_session_id;

    INSERT INTO public.vos_audit_logs (actor_user_id, tenant_id, action, target_table, target_id, details)
    VALUES (
        auth.uid(),
        v_session.tenant_id,
        'vos_onboarding_profile_applied',
        'vos_tenant_configs',
        v_updated.id::text,
        jsonb_build_object('onboarding_session_id', p_session_id)
    );

    RETURN to_jsonb(v_updated);
END;
$$;
