-- Phase 1: Voice OS Trigger Functions & Onboarding Application Helper
-- Target Supabase project: pmmduhflikdvddzpgwsi
-- All functions pin SET search_path = public and execute as SECURITY INVOKER.

-- 1. Automatic updated_at maintenance
CREATE OR REPLACE FUNCTION public.vos_touch_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_vos_tenant_configs_updated_at ON public.vos_tenant_configs;
CREATE TRIGGER trg_vos_tenant_configs_updated_at
    BEFORE UPDATE ON public.vos_tenant_configs
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();

DROP TRIGGER IF EXISTS trg_vos_phone_numbers_updated_at ON public.vos_phone_numbers;
CREATE TRIGGER trg_vos_phone_numbers_updated_at
    BEFORE UPDATE ON public.vos_phone_numbers
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();

DROP TRIGGER IF EXISTS trg_vos_onboarding_sessions_updated_at ON public.vos_onboarding_sessions;
CREATE TRIGGER trg_vos_onboarding_sessions_updated_at
    BEFORE UPDATE ON public.vos_onboarding_sessions
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();

DROP TRIGGER IF EXISTS trg_vos_payment_links_updated_at ON public.vos_payment_links;
CREATE TRIGGER trg_vos_payment_links_updated_at
    BEFORE UPDATE ON public.vos_payment_links
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();

DROP TRIGGER IF EXISTS trg_vos_outreach_campaigns_updated_at ON public.vos_outreach_campaigns;
CREATE TRIGGER trg_vos_outreach_campaigns_updated_at
    BEFORE UPDATE ON public.vos_outreach_campaigns
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();

DROP TRIGGER IF EXISTS trg_vos_leads_updated_at ON public.vos_leads;
CREATE TRIGGER trg_vos_leads_updated_at
    BEFORE UPDATE ON public.vos_leads
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();

-- 2. Protect restricted entitlement/quota/engine columns from non-admin authenticated updates
CREATE OR REPLACE FUNCTION public.vos_guard_restricted_tenant_columns()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
BEGIN
    IF auth.role() = 'authenticated' AND NOT public.is_super_admin() THEN
        IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
           OR NEW.plan_tier IS DISTINCT FROM OLD.plan_tier
           OR NEW.monthly_minute_limit IS DISTINCT FROM OLD.monthly_minute_limit
           OR NEW.minutes_used IS DISTINCT FROM OLD.minutes_used
           OR NEW.status IS DISTINCT FROM OLD.status
           OR NEW.primary_voice_provider IS DISTINCT FROM OLD.primary_voice_provider
           OR NEW.onboarding_voice_provider IS DISTINCT FROM OLD.onboarding_voice_provider
           OR NEW.retell_agent_id IS DISTINCT FROM OLD.retell_agent_id
           OR NEW.calcom_event_type_id IS DISTINCT FROM OLD.calcom_event_type_id THEN
            RAISE EXCEPTION 'Only super_admin may modify restricted tenant config columns'
                USING ERRCODE = '42501';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_vos_tenant_configs_guard_restricted ON public.vos_tenant_configs;
CREATE TRIGGER trg_vos_tenant_configs_guard_restricted
    BEFORE UPDATE ON public.vos_tenant_configs
    FOR EACH ROW EXECUTE FUNCTION public.vos_guard_restricted_tenant_columns();

-- 3. Atomically apply validated onboarding JSON to vos_tenant_configs + write audit record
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
        custom_system_prompt = COALESCE(NULLIF(v_data->>'custom_system_prompt', ''), custom_system_prompt),
        timezone = COALESCE(NULLIF(v_data->>'timezone', ''), timezone),
        language = COALESCE(NULLIF(v_data->>'language', ''), language),
        voice_id = COALESCE(NULLIF(v_data->>'voice_id', ''), voice_id),
        human_fallback_phone_e164 = COALESCE(NULLIF(v_data->>'human_fallback_phone_e164', ''), human_fallback_phone_e164),
        onboarding_status = 'completed'
    WHERE tenant_id = v_session.tenant_id
    RETURNING * INTO v_updated;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'vos_tenant_configs record missing for tenant %', v_session.tenant_id
            USING ERRCODE = 'P0002';
    END IF;

    UPDATE public.vos_onboarding_sessions
    SET status = 'applied',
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
