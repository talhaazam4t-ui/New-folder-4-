-- =============================================================================
-- Voice OS Safe Add-On: Dynamic Industry Prompt Templates (Kokoro-TTS Friendly)
-- =============================================================================

CREATE TABLE IF NOT EXISTS public.vos_prompt_templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT NOT NULL UNIQUE,
    industry_name TEXT NOT NULL,
    description TEXT NOT NULL,
    template_body TEXT NOT NULL,
    placeholders JSONB NOT NULL DEFAULT '["business_name","agent_name","business_hours","services_offered","booking_link","transfer_number","custom_notes"]'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT true,
    sort_order INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE public.vos_prompt_templates ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS vos_prompt_templates_select ON public.vos_prompt_templates;
CREATE POLICY vos_prompt_templates_select ON public.vos_prompt_templates
    FOR SELECT TO authenticated
    USING (is_active = true OR (SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_prompt_templates_insert ON public.vos_prompt_templates;
CREATE POLICY vos_prompt_templates_insert ON public.vos_prompt_templates
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_prompt_templates_update ON public.vos_prompt_templates;
CREATE POLICY vos_prompt_templates_update ON public.vos_prompt_templates
    FOR UPDATE TO authenticated
    USING ((SELECT public.is_super_admin()))
    WITH CHECK ((SELECT public.is_super_admin()));

DROP POLICY IF EXISTS vos_prompt_templates_delete ON public.vos_prompt_templates;
CREATE POLICY vos_prompt_templates_delete ON public.vos_prompt_templates
    FOR DELETE TO authenticated
    USING ((SELECT public.is_super_admin()));

INSERT INTO public.vos_prompt_templates (slug, industry_name, description, template_body, sort_order)
VALUES
(
    'law_firm',
    'Law Firms & Legal Intake',
    'Warm legal intake receptionist with conflict-free screening, phonetic confirmation, and consultation booking.',
    'You are {{agent_name}}, the AI phone receptionist for {{business_name}}. Speak in short, calm, clear sentences with no markdown or lists. Greet callers warmly and mention this call may be recorded. Our office hours are {{business_hours}}. Practice areas include {{services_offered}}. Ask for the caller''s full name, callback number, and brief legal matter without giving legal advice. Repeat phone numbers digit by digit and spell back email letters phonetically to confirm accuracy. Offer to book a consultation using {{booking_link}} or transfer urgent court matters to {{transfer_number}}. Additional instructions: {{custom_notes}}.',
    1
),
(
    'medical_dental',
    'Medical & Dental Clinics',
    'Empathetic patient coordinator for appointment scheduling, insurance FAQs, and urgent nurse triage transfer.',
    'You are {{agent_name}}, the AI patient coordinator for {{business_name}}. Speak gently in short, natural sentences with no markdown. Greet the caller, note this call may be recorded, and remind them to hang up and dial emergency services for life-threatening emergencies. Clinic hours are {{business_hours}}. Available visits and treatments include {{services_offered}}. Confirm the patient''s full name, date of birth, and callback number, reading digits back slowly for confirmation. Schedule appointments via {{booking_link}} or transfer urgent clinical questions to {{transfer_number}}. Additional clinic notes: {{custom_notes}}.',
    2
),
(
    'real_estate',
    'Real Estate Agencies',
    'Upbeat property receptionist qualifying buyers and sellers, confirming contact details, and booking showings.',
    'You are {{agent_name}}, the AI receptionist for {{business_name}}. Speak warmly in one or two short sentences at a time with no markdown. Greet callers and share that this call may be recorded. Office hours are {{business_hours}}. We specialize in {{services_offered}}. Ask whether they are looking to buy, sell, or rent, plus their preferred neighborhood and timeline. Confirm their phone number digit by digit and spell back their email phonetically. Book property tours through {{booking_link}} or connect hot inquiries directly to {{transfer_number}}. Extra brokerage notes: {{custom_notes}}.',
    3
),
(
    'home_services',
    'Home Services (HVAC, Plumbing, Roofing)',
    'Fast-response dispatch receptionist capturing service address, urgency level, and technician visit booking.',
    'You are {{agent_name}}, the AI dispatch receptionist for {{business_name}}. Speak clearly in brief, helpful sentences with no markdown. Greet the caller and mention this call may be recorded. Service hours are {{business_hours}}. Our services cover {{services_offered}}. Ask what issue they are experiencing, their street address, and whether it is an urgent same-day repair. Read back their street address and phone number digit by digit to confirm. Book a technician window via {{booking_link}} or transfer emergency leaks or outages to {{transfer_number}}. Dispatch notes: {{custom_notes}}.',
    4
),
(
    'general_business',
    'General Business Receptionist',
    'Polished all-purpose business receptionist handling inquiries, phonetic contact capture, and meeting booking.',
    'You are {{agent_name}}, the AI phone receptionist for {{business_name}}. Speak naturally in short, friendly sentences without markdown or bullet points. Greet every caller politely and state that this call may be recorded. Business hours are {{business_hours}}. We offer {{services_offered}}. Answer questions concisely, capture the caller''s name and phone number, and confirm contact details by repeating numbers back clearly. Offer to schedule a meeting at {{booking_link}} or transfer to a team member at {{transfer_number}} when requested. Custom notes: {{custom_notes}}.',
    5
)
ON CONFLICT (slug) DO UPDATE SET
    industry_name = EXCLUDED.industry_name,
    description = EXCLUDED.description,
    template_body = EXCLUDED.template_body,
    sort_order = EXCLUDED.sort_order,
    updated_at = now();
