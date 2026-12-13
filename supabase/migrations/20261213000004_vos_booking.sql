-- Phase 3: Voice OS 100% Open-Source Native Appointment Booking Engine
-- Target Supabase project: pmmduhflikdvddzpgwsi
-- Isolated via `vos_` prefix to preserve legacy public.appointments & public.tenants cleanly.

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA extensions;

-- 1. Extend public.vos_tenant_configs idempotently for open-source scheduling & Radicale CalDAV
ALTER TABLE public.vos_tenant_configs
    ADD COLUMN IF NOT EXISTS booking_provider TEXT NOT NULL DEFAULT 'native_open_source',
    ADD COLUMN IF NOT EXISTS booking_enabled BOOLEAN NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS booking_slot_duration_minutes INT NOT NULL DEFAULT 30,
    ADD COLUMN IF NOT EXISTS booking_buffer_minutes INT NOT NULL DEFAULT 10,
    ADD COLUMN IF NOT EXISTS booking_max_advance_days INT NOT NULL DEFAULT 30,
    ADD COLUMN IF NOT EXISTS caldav_enabled BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS caldav_calendar_url TEXT NULL,
    ADD COLUMN IF NOT EXISTS caldav_username TEXT NULL;

DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_vos_tenant_booking_slot_duration'
    ) THEN
        ALTER TABLE public.vos_tenant_configs
            ADD CONSTRAINT chk_vos_tenant_booking_slot_duration
            CHECK (booking_slot_duration_minutes BETWEEN 5 AND 480);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_vos_tenant_booking_buffer'
    ) THEN
        ALTER TABLE public.vos_tenant_configs
            ADD CONSTRAINT chk_vos_tenant_booking_buffer
            CHECK (booking_buffer_minutes BETWEEN 0 AND 120);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_vos_tenant_booking_max_days'
    ) THEN
        ALTER TABLE public.vos_tenant_configs
            ADD CONSTRAINT chk_vos_tenant_booking_max_days
            CHECK (booking_max_advance_days BETWEEN 1 AND 365);
    END IF;
END $$;

-- 2. Idempotent appointment status ENUM
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_type t
        JOIN pg_namespace n ON n.oid = t.typnamespace
        WHERE t.typname = 'vos_appointment_status' AND n.nspname = 'public'
    ) THEN
        CREATE TYPE public.vos_appointment_status AS ENUM (
            'confirmed',
            'rescheduled',
            'cancelled',
            'completed',
            'no_show'
        );
    END IF;
END $$;

-- 3. Native Voice OS appointments table with PostgreSQL GIST double-booking exclusion
CREATE TABLE IF NOT EXISTS public.vos_appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE,
    call_id UUID NULL REFERENCES public.vos_calls(id) ON DELETE SET NULL,
    customer_name TEXT NOT NULL,
    customer_phone_e164 TEXT NOT NULL,
    customer_email TEXT NULL,
    service_name TEXT NOT NULL,
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    slot_range TSTZRANGE GENERATED ALWAYS AS (tstzrange(start_time, end_time, '[)')) STORED,
    timezone TEXT NOT NULL DEFAULT 'America/New_York',
    status public.vos_appointment_status NOT NULL DEFAULT 'confirmed',
    notes TEXT NULL,
    ics_uid TEXT NOT NULL UNIQUE,
    caldav_etag TEXT NULL,
    created_by TEXT NOT NULL DEFAULT 'ai_agent',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_vos_appointments_end_after_start CHECK (end_time > start_time),
    CONSTRAINT no_overlapping_vos_tenant_appointments EXCLUDE USING gist (
        tenant_id WITH =,
        slot_range WITH &&
    ) WHERE (status IN ('confirmed', 'rescheduled'))
);

-- 4. Covering indexes
CREATE INDEX IF NOT EXISTS idx_vos_appointments_tenant_start
    ON public.vos_appointments (tenant_id, start_time);
CREATE INDEX IF NOT EXISTS idx_vos_appointments_tenant_phone
    ON public.vos_appointments (tenant_id, customer_phone_e164);
CREATE INDEX IF NOT EXISTS idx_vos_appointments_call
    ON public.vos_appointments (call_id);

-- 5. Strict Multi-Tenant Row-Level Security (single combined policy per command)
ALTER TABLE public.vos_appointments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS vos_appointments_select ON public.vos_appointments;
CREATE POLICY vos_appointments_select ON public.vos_appointments
    FOR SELECT TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_appointments_insert ON public.vos_appointments;
CREATE POLICY vos_appointments_insert ON public.vos_appointments
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_appointments_update ON public.vos_appointments;
CREATE POLICY vos_appointments_update ON public.vos_appointments
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)))
    WITH CHECK ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

DROP POLICY IF EXISTS vos_appointments_delete ON public.vos_appointments;
CREATE POLICY vos_appointments_delete ON public.vos_appointments
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()) OR (SELECT public.is_tenant_member(tenant_id)));

-- 6. Automatic updated_at maintenance trigger
DROP TRIGGER IF EXISTS trg_vos_appointments_updated_at ON public.vos_appointments;
CREATE TRIGGER trg_vos_appointments_updated_at
    BEFORE UPDATE ON public.vos_appointments
    FOR EACH ROW EXECUTE FUNCTION public.vos_touch_updated_at();
