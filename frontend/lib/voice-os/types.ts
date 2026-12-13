export type VosPlanTier = "starter" | "growth" | "enterprise";
export type VosVoiceProviderMode = "open_source" | "retell_ai";
export type VosAgentMode = "ai_agent" | "human_rep" | "hybrid";
export type VosOnboardingStatus = "pending" | "ai_calling" | "human_requested" | "completed";
export type VosAppointmentStatus = "confirmed" | "rescheduled" | "cancelled" | "completed" | "no_show";

export interface VosDaySchedule {
  open: string;
  close: string;
  closed: boolean;
}

export interface VosServiceItem {
  name: string;
  price?: string | null;
  description?: string | null;
}

export interface VosFaqItem {
  question: string;
  answer: string;
}

export interface VosTenantConfig {
  id: string;
  tenant_id: string;
  business_name: string;
  slug: string;
  plan_tier: VosPlanTier;
  status: "active" | "suspended" | "trial";
  monthly_minute_limit: number;
  minutes_used: number;
  onboarding_status: VosOnboardingStatus;
  active_mode: VosAgentMode;
  primary_voice_provider: VosVoiceProviderMode;
  onboarding_voice_provider: VosVoiceProviderMode;
  retell_agent_id?: string | null;
  human_fallback_phone_e164?: string | null;
  business_phone_e164?: string | null;
  business_hours: Record<string, VosDaySchedule>;
  services: VosServiceItem[];
  faqs: VosFaqItem[];
  greeting_message?: string | null;
  custom_system_prompt?: string | null;
  stt_engine: string;
  tts_engine: string;
  voice_id: string;
  llm_model: string;
  language: string;
  enable_rnnoise: boolean;
  enable_silero_vad: boolean;
  timezone: string;
  booking_provider: string;
  booking_enabled: boolean;
  booking_slot_duration_minutes: number;
  booking_buffer_minutes: number;
  booking_max_advance_days: number;
  caldav_enabled: boolean;
  caldav_calendar_url?: string | null;
  caldav_username?: string | null;
  crm_dashboard_enabled: boolean;
  lead_gen_enabled: boolean;
  payment_links_enabled: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface VosPhoneNumber {
  id: string;
  tenant_id?: string | null;
  e164_number: string;
  friendly_name?: string | null;
  sip_provider: "telnyx" | "voipms";
  sip_trunk_username?: string | null;
  stir_shaken_verified: boolean;
  a2p_10dlc_enabled: boolean;
  routing_purpose: "inbound_receptionist" | "onboarding_outbound" | "lead_outreach";
  assigned_engine: VosVoiceProviderMode;
  is_active: boolean;
  assigned_at?: string | null;
  created_at?: string;
}

export interface VosDtmfInput {
  digit: string;
  at_offset_sec?: number;
  at?: string;
}

export interface VosTranscriptTurn {
  role: string;
  content: string;
}

export interface VosCall {
  id: string;
  tenant_id: string;
  phone_number_id?: string | null;
  voice_provider: VosVoiceProviderMode;
  direction: "inbound" | "outbound_onboarding" | "outbound_lead";
  caller_e164: string;
  callee_e164: string;
  handled_by: "ai_agent" | "human_rep" | "transferred_to_human";
  livekit_room_name?: string | null;
  sip_call_id?: string | null;
  status: "ringing" | "in_progress" | "completed" | "failed" | "no_answer" | "busy" | "voicemail";
  tcpa_disclosure_played: boolean;
  amd_result?: "human" | "machine" | "unknown" | null;
  dtmf_inputs: VosDtmfInput[];
  transcript: VosTranscriptTurn[];
  summary?: string | null;
  sentiment?: string | null;
  duration_seconds: number;
  estimated_cost_usd: number;
  started_at: string;
  ended_at?: string | null;
}

export interface VosAppointment {
  id: string;
  tenant_id: string;
  call_id?: string | null;
  customer_name: string;
  customer_phone_e164: string;
  customer_email?: string | null;
  service_name: string;
  start_time: string;
  end_time: string;
  timezone: string;
  status: VosAppointmentStatus;
  notes?: string | null;
  ics_uid: string;
  created_by: string;
}

export interface VosOpenSlot {
  start_iso: string;
  end_iso: string;
  display_local: string;
}

export interface VosPaymentLink {
  id: string;
  tenant_id: string;
  call_id?: string | null;
  provider: "lemon_squeezy" | "stripe";
  checkout_url: string;
  external_checkout_id?: string | null;
  amount_cents: number;
  currency: string;
  customer_phone_e164?: string | null;
  customer_email?: string | null;
  status: "pending" | "sent" | "paid" | "expired" | "failed";
  paid_at?: string | null;
  expires_at?: string | null;
  created_at: string;
}

export interface VosOnboardingSession {
  id: string;
  tenant_id: string;
  requested_mode: "ai_call" | "human_call" | "manual_form";
  target_phone_e164: string;
  status: "scheduled" | "in_progress" | "awaiting_review" | "applied" | "failed";
  current_stage: string;
  livekit_room_name?: string | null;
  extracted_data: Record<string, unknown>;
  transcript: VosTranscriptTurn[];
  validation_errors: string[];
  client_confirmed_verbally: boolean;
  human_handoff_requested: boolean;
  handoff_reason?: string | null;
  attempt_count: number;
  max_attempts: number;
  created_at: string;
}

export interface VosHandoffItem {
  id: string;
  tenant_id: string;
  onboarding_session_id?: string | null;
  call_id?: string | null;
  request_type: "onboarding_human_call" | "onboarding_midcall_escalation" | "live_receptionist_takeover";
  priority: "normal" | "urgent";
  status: "pending" | "claimed" | "in_call" | "resolved" | "cancelled";
  target_phone_e164: string;
  livekit_room_name?: string | null;
  assigned_rep_id?: string | null;
  context_summary: string;
  created_at: string;
  onboarding_session?: Partial<VosOnboardingSession> | null;
}

export interface VosLead {
  id: string;
  tenant_id: string;
  campaign_id?: string | null;
  business_name: string;
  phone_e164: string;
  email?: string | null;
  website_url?: string | null;
  website_summary?: string | null;
  address?: string | null;
  city?: string | null;
  state_or_country?: string | null;
  category?: string | null;
  source: string;
  status: "new" | "approved_for_call" | "queued" | "calling" | "interested" | "not_interested" | "do_not_call" | "converted";
  dnc_flag: boolean;
  lead_score: number;
  attempt_count: number;
  call_outcome?: string | null;
  notes?: string | null;
  created_at: string;
}

export interface VosDiscoveryJob {
  id: string;
  tenant_id: string;
  campaign_id?: string | null;
  niche_keyword: string;
  location_query: string;
  radius_meters: number;
  max_results: number;
  enrich_websites: boolean;
  status: "queued" | "running" | "completed" | "failed";
  leads_found_count: number;
  leads_with_phone_count: number;
  duplicates_skipped_count: number;
  error_message?: string | null;
  created_at: string;
}

export interface VosDncEntry {
  id: string;
  tenant_id?: string | null;
  phone_e164: string;
  reason?: string | null;
  source: string;
  created_at: string;
}

export interface VosCampaignFunnel {
  total_leads: number;
  approved_for_call: number;
  called: number;
  interested: number;
  booked_meeting: number;
  paid_deposit: number;
  dnc: number;
}

export interface VosCampaign {
  id: string;
  tenant_id: string;
  name: string;
  niche_keyword: string;
  location_query: string;
  timezone: string;
  status: "draft" | "pending_human_approval" | "approved" | "running" | "paused" | "completed";
  calling_window_start: string;
  calling_window_end: string;
  daily_call_cap: number;
  calls_placed_today: number;
  max_attempts_per_lead: number;
  cooldown_hours_between_attempts: number;
  offer_summary?: string | null;
  script_prompt?: string | null;
  transfer_hot_leads_to_human: boolean;
  allow_in_call_payment_link: boolean;
  approved_by_user_id?: string | null;
  approved_at?: string | null;
  created_at: string;
}

export interface VosAnalyticsSummary {
  tenant_id: string;
  total_calls: number;
  completed_calls: number;
  answer_rate_pct: number;
  avg_duration_seconds: number;
  appointments_booked: number;
  payments_collected_usd: number;
  daily_series: Array<{ date: string; calls: number; minutes: number }>;
  sentiment_breakdown: Array<{ name: string; value: number }>;
  handled_by_breakdown: Array<{ name: string; value: number }>;
}

export interface VosAuditLog {
  id: string;
  actor_user_id?: string | null;
  tenant_id?: string | null;
  action: string;
  target_table: string;
  target_id?: string | null;
  details: Record<string, unknown>;
  ip_address?: string | null;
  created_at: string;
}

export interface VosSystemHealth {
  supabase: { ok: boolean; configured: boolean; detail?: string };
  redis: { ok: boolean; configured: boolean; detail?: string };
  livekit: { ok: boolean; configured: boolean; detail?: string };
  sip_trunk?: {
    ok: boolean;
    configured: boolean;
    inbound_trunks?: number;
    outbound_trunks?: number;
    detail?: string;
  };
  overall_ready: boolean;
}

export interface VosAdminCallLog extends VosCall {
  tenant_name: string;
  transcript_preview: string;
}

export interface VosAdminCallAlert {
  call_id: string;
  tenant_name: string;
  direction: string;
  caller_e164: string;
  callee_e164: string;
  status: string;
  reason: string;
  started_at: string;
}

export interface VosAdminCallMonitoringResponse {
  calls: VosAdminCallLog[];
  analytics: {
    total_calls: number;
    completed_calls: number;
    failed_calls: number;
    avg_duration_seconds: number;
    success_rate_pct: number;
    failed_rate_pct: number;
  };
  alerts: VosAdminCallAlert[];
  sip_trunk: {
    ok: boolean;
    configured: boolean;
    inbound_trunks?: number;
    outbound_trunks?: number;
    detail?: string;
  };
}

export interface VosPromptTemplate {
  id?: string;
  slug: string;
  industry_name: string;
  description: string;
  template_body: string;
  placeholders: string[];
  sort_order: number;
}

export interface VosPromptVariables {
  business_name: string;
  agent_name: string;
  business_hours: string;
  services_offered: string;
  booking_link: string;
  transfer_number: string;
  custom_notes: string;
}

export interface VosMeResponse {
  user: {
    id: string;
    email?: string | null;
    role: string;
    is_super_admin: boolean;
  };
  tenant_id?: string | null;
  tenant_config?: VosTenantConfig | null;
  phone_numbers: VosPhoneNumber[];
}
