"""Strict Pydantic v2 schemas for Voice OS Phase 2 endpoints."""

import re
from enum import Enum
from typing import Annotated, Any, Dict, List, Literal, Optional
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

E164_REGEX = r"^\+[1-9]\d{6,14}$"
E164Phone = Annotated[str, Field(pattern=E164_REGEX, description="E.164 phone number e.g. +14155550100")]
SLUG_REGEX = r"^[a-z0-9][a-z0-9\-]{1,62}[a-z0-9]$"
_VALID_TIMEZONES = available_timezones()
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


class PlanTier(str, Enum):
    STARTER = "starter"
    GROWTH = "growth"
    ENTERPRISE = "enterprise"


class VoiceProviderMode(str, Enum):
    OPEN_SOURCE = "open_source"
    RETELL_AI = "retell_ai"


class AgentMode(str, Enum):
    AI_AGENT = "ai_agent"
    HUMAN_REP = "human_rep"
    HYBRID = "hybrid"


class ConsentJurisdiction(str, Enum):
    US_TCPA = "us_tcpa"
    EU_GDPR = "eu_gdpr"
    CA_CASL = "ca_casl"
    GLOBAL_DNC = "global_dnc"


class DaySchedule(BaseModel):
    """Single day open/close window in 24-hour HH:MM format."""

    open: str = Field(default="09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    close: str = Field(default="17:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    closed: bool = False


class ServiceItem(BaseModel):
    """Business service offered by the tenant."""

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=600)
    price: Optional[str] = Field(default=None, max_length=60)


class FaqItem(BaseModel):
    """Structured FAQ item answered by the AI receptionist."""

    question: str = Field(min_length=2, max_length=300)
    answer: str = Field(min_length=2, max_length=1200)


class TenantCreateRequest(BaseModel):
    """Super Admin request to provision a new Voice OS tenant config."""

    tenant_id: Optional[str] = Field(default=None, description="Existing public.tenants UUID; auto-created if omitted")
    business_name: str = Field(min_length=2, max_length=160)
    slug: str = Field(pattern=SLUG_REGEX)
    plan_tier: PlanTier = PlanTier.STARTER
    monthly_minute_limit: int = Field(default=300, ge=0, le=500000)
    primary_voice_provider: VoiceProviderMode = VoiceProviderMode.OPEN_SOURCE
    onboarding_voice_provider: VoiceProviderMode = VoiceProviderMode.OPEN_SOURCE
    timezone: str = "America/New_York"
    language: str = Field(default="en", min_length=2, max_length=16)
    owner_email: Optional[EmailStr] = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        if value not in _VALID_TIMEZONES:
            raise ValueError(f"Unknown IANA timezone: {value}")
        return value


class TenantUpdateRequest(BaseModel):
    """Super Admin update for Voice OS tenant entitlements, voice engines, or prompts."""

    business_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    plan_tier: Optional[PlanTier] = None
    status: Optional[Literal["active", "suspended", "trial"]] = None
    monthly_minute_limit: Optional[int] = Field(default=None, ge=0, le=500000)
    primary_voice_provider: Optional[VoiceProviderMode] = None
    onboarding_voice_provider: Optional[VoiceProviderMode] = None
    active_mode: Optional[AgentMode] = None
    human_fallback_phone_e164: Optional[E164Phone] = None
    business_phone_e164: Optional[E164Phone] = None
    stt_engine: Optional[Literal["groq_whisper", "faster_whisper"]] = None
    tts_engine: Optional[Literal["kokoro", "xtts", "piper", "edge_tts"]] = None
    voice_id: Optional[str] = Field(default=None, min_length=2, max_length=80)
    llm_model: Optional[str] = Field(default=None, min_length=2, max_length=80)
    language: Optional[str] = Field(default=None, min_length=2, max_length=16)
    enable_rnnoise: Optional[bool] = None
    enable_silero_vad: Optional[bool] = None
    greeting_message: Optional[str] = Field(default=None, max_length=1000)
    custom_system_prompt: Optional[str] = Field(default=None, max_length=8000)
    timezone: Optional[str] = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in _VALID_TIMEZONES:
            raise ValueError(f"Unknown IANA timezone: {value}")
        return value


class ClientSettingsUpdateRequest(BaseModel):
    """Tenant owner/member editable Voice OS receptionist profile & audio preferences."""

    business_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    active_mode: Optional[AgentMode] = None
    human_fallback_phone_e164: Optional[E164Phone] = None
    business_phone_e164: Optional[E164Phone] = None
    business_hours: Optional[Dict[str, DaySchedule]] = None
    services: Optional[List[ServiceItem]] = None
    faqs: Optional[List[FaqItem]] = None
    greeting_message: Optional[str] = Field(default=None, max_length=1000)
    custom_system_prompt: Optional[str] = Field(default=None, max_length=8000)
    voice_id: Optional[str] = Field(default=None, min_length=2, max_length=80)
    language: Optional[str] = Field(default=None, min_length=2, max_length=16)
    enable_rnnoise: Optional[bool] = None
    enable_silero_vad: Optional[bool] = None
    timezone: Optional[str] = None
    booking_enabled: Optional[bool] = None
    booking_slot_duration_minutes: Optional[Literal[15, 30, 45, 60]] = None
    booking_buffer_minutes: Optional[int] = Field(default=None, ge=0, le=120)
    booking_max_advance_days: Optional[int] = Field(default=None, ge=1, le=365)
    caldav_enabled: Optional[bool] = None
    caldav_calendar_url: Optional[str] = Field(default=None, max_length=500)
    caldav_username: Optional[str] = Field(default=None, max_length=120)

    @field_validator("business_hours")
    @classmethod
    def validate_business_hours(
        cls, value: Optional[Dict[str, DaySchedule]]
    ) -> Optional[Dict[str, DaySchedule]]:
        if value is None:
            return None
        normalized: Dict[str, DaySchedule] = {}
        for day, sched in value.items():
            key = day.strip().lower()
            if key not in _WEEKDAYS:
                raise ValueError(f"Invalid weekday key '{day}'; expected one of {_WEEKDAYS}")
            normalized[key] = sched
        return normalized

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in _VALID_TIMEZONES:
            raise ValueError(f"Unknown IANA timezone: {value}")
        return value


class ModeToggleRequest(BaseModel):
    """Toggle tenant voice agent mode between AI, Hybrid, and Human Rep."""

    active_mode: AgentMode


class DestructiveConfirmRequest(BaseModel):
    """Explicit confirmation payload for destructive Voice OS admin/campaign operations."""

    confirm_destructive: Literal[True]
    reason: str = Field(min_length=3, max_length=500)


class PhoneNumberCreateRequest(BaseModel):
    """Register a SIP DID (Telnyx primary or VoIP.ms fallback)."""

    e164_number: E164Phone
    friendly_name: Optional[str] = Field(default=None, max_length=120)
    sip_provider: Literal["telnyx", "voipms"] = "telnyx"
    sip_trunk_username: Optional[str] = Field(default=None, max_length=120)
    stir_shaken_verified: bool = False
    a2p_10dlc_enabled: bool = False
    routing_purpose: Literal["inbound_receptionist", "onboarding_outbound", "lead_outreach"] = "inbound_receptionist"
    assigned_engine: VoiceProviderMode = VoiceProviderMode.OPEN_SOURCE


class PhoneNumberAssignRequest(BaseModel):
    """Assign an existing DID to a tenant."""

    tenant_id: str = Field(min_length=8, max_length=64)
    assigned_engine: VoiceProviderMode = VoiceProviderMode.OPEN_SOURCE


class OnboardingStartRequest(BaseModel):
    """Start an AI or Human onboarding call session."""

    requested_mode: Literal["ai_call", "human_call", "manual_form"] = "ai_call"
    target_phone_e164: E164Phone
    auto_apply_to_profile: bool = True
    consent_confirmed: Literal[True]


class PaymentLinkCreateRequest(BaseModel):
    """PCI-safe hosted checkout link request (never accepts card PAN/CVV)."""

    model_config = ConfigDict(extra="forbid")

    call_id: Optional[str] = None
    provider: Literal["lemon_squeezy", "stripe"] = "lemon_squeezy"
    amount_cents: int = Field(gt=0, le=50_000_000)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    description: str = Field(default="Service Deposit", min_length=2, max_length=240)
    customer_phone_e164: Optional[E164Phone] = None
    customer_email: Optional[EmailStr] = None

    @field_validator("description")
    @classmethod
    def reject_card_numbers_in_description(cls, value: str) -> str:
        digits = re.sub(r"[^0-9]", "", value)
        if len(digits) >= 13:
            raise ValueError("Do not include card numbers in payment descriptions")
        return value


class CampaignCreateRequest(BaseModel):
    """Enterprise outbound campaign creation (always initialized in draft state)."""

    name: str = Field(min_length=2, max_length=160)
    niche_keyword: str = Field(min_length=2, max_length=120)
    location_query: str = Field(min_length=2, max_length=160)
    calling_window_start: str = Field(default="09:00:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
    calling_window_end: str = Field(default="17:30:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
    daily_call_cap: int = Field(default=50, ge=1, le=2000)
    script_prompt: Optional[str] = Field(default=None, max_length=4000)


class CampaignApproveRequest(BaseModel):
    """Explicit human compliance approval required before launching an outbound campaign."""

    confirm_compliance: Literal[True]
    notes: Optional[str] = Field(default=None, max_length=1000)


class ConsentRecordCreateRequest(BaseModel):
    """Record GDPR / TCPA / CASL / DNC consent evidence."""

    phone_e164: Optional[E164Phone] = None
    email: Optional[EmailStr] = None
    jurisdiction: ConsentJurisdiction
    consent_type: Literal["opt_in", "opt_out", "erasure_request", "tcpa_recording_disclosure"]
    consent_granted: bool
    evidence_source: str = Field(min_length=2, max_length=200)


class InboundDidLookupRequest(BaseModel):
    """Asterisk / LiveKit SIP webhook payload to resolve tenant routing for an inbound DID."""

    callee_e164: str = Field(min_length=7, max_length=24)
    caller_e164: str = Field(min_length=4, max_length=24)
    sip_call_id: Optional[str] = None
    carrier: Literal["telnyx", "voipms"] = "telnyx"


class LiveKitCallEventPayload(BaseModel):
    """Call lifecycle / transcript / DTMF webhook payload from LiveKit or Voice Worker."""

    call_id: Optional[str] = None
    livekit_room_name: Optional[str] = None
    tenant_id: Optional[str] = None
    status: Optional[Literal["ringing", "in_progress", "completed", "failed", "no_answer", "busy", "voicemail"]] = None
    handled_by: Optional[Literal["ai_agent", "human_rep", "transferred_to_human"]] = None
    tcpa_disclosure_played: Optional[bool] = None
    amd_result: Optional[Literal["human", "machine", "unknown"]] = None
    dtmf_digit: Optional[str] = Field(default=None, pattern=r"^[0-9*#]$")
    transcript_turns: Optional[List[Dict[str, Any]]] = None
    summary: Optional[str] = None
    sentiment: Optional[str] = None
    duration_seconds: Optional[int] = Field(default=None, ge=0, le=86400)


class AppointmentCreateRequest(BaseModel):
    """Create a native open-source appointment for the authenticated tenant."""

    customer_name: str = Field(min_length=2, max_length=160)
    customer_phone_e164: E164Phone
    customer_email: Optional[EmailStr] = None
    service_name: str = Field(min_length=2, max_length=160)
    start_time_iso: str = Field(min_length=10, max_length=64)
    call_id: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=1000)
    created_by: Literal["ai_agent", "dashboard", "human_rep"] = "dashboard"


class AppointmentUpdateRequest(BaseModel):
    """Reschedule or update status/notes on an appointment."""

    start_time_iso: Optional[str] = Field(default=None, min_length=10, max_length=64)
    status: Optional[Literal["confirmed", "rescheduled", "cancelled", "completed", "no_show"]] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class CallArtifactWebhookPayload(BaseModel):
    """Post-call summary, transcript, DTMF, and TCPA artifact posted by Voice Worker."""

    call_id: Optional[str] = None
    livekit_room_name: Optional[str] = None
    tenant_id: str
    ai_summary: Optional[str] = None
    caller_intent: Optional[str] = None
    sentiment: Optional[str] = None
    appointment_booked: Optional[bool] = None
    transcript_turns: Optional[List[Dict[str, Any]]] = None
    dtmf_inputs: Optional[List[Dict[str, Any]]] = None
    tcpa_disclosure_played: bool = True
    amd_result: Optional[Literal["human", "machine", "unknown"]] = None
    duration_seconds: int = Field(default=0, ge=0, le=86400)
    handled_by: Optional[Literal["ai_agent", "human_rep", "transferred_to_human"]] = None


class OnboardingProgressWebhookPayload(BaseModel):
    """Progressive stage save from AI Onboarding Voice Agent."""

    session_id: str
    tenant_id: str
    stage: str = Field(min_length=2, max_length=64)
    section_data: Dict[str, Any] = Field(default_factory=dict)
    transcript_turns: Optional[List[Dict[str, Any]]] = None


class OnboardingFinalizeWebhookPayload(BaseModel):
    """Final validation & auto-apply trigger from AI Onboarding Voice Agent."""

    session_id: str
    tenant_id: str
    client_confirmed: bool = False
    final_section_data: Dict[str, Any] = Field(default_factory=dict)
    transcript_turns: Optional[List[Dict[str, Any]]] = None


class OnboardingEscalateWebhookPayload(BaseModel):
    """Mid-call human escalation trigger from AI Onboarding Voice Agent."""

    session_id: str
    tenant_id: str
    call_id: Optional[str] = None
    livekit_room_name: Optional[str] = None
    target_phone_e164: E164Phone
    reason: str = Field(min_length=2, max_length=600)
    partial_extracted_data: Dict[str, Any] = Field(default_factory=dict)


class HandoffResolveRequest(BaseModel):
    """Resolve a human handoff queue item and optionally apply edited onboarding data."""

    resolution_notes: Optional[str] = Field(default=None, max_length=1000)
    extracted_data: Optional[Dict[str, Any]] = None
    apply_to_tenant: bool = True


class LeadDiscoverRequest(BaseModel):
    """Trigger an async OpenStreetMap Overpass + ethical website enrichment discovery job."""

    niche_keyword: str = Field(min_length=2, max_length=120)
    location_query: str = Field(min_length=2, max_length=160)
    radius_meters: int = Field(default=5000, ge=500, le=50000)
    max_results: int = Field(default=50, ge=1, le=500)
    enrich_websites: bool = True
    campaign_id: Optional[str] = None


class HuntUsaHotClientsRequest(BaseModel):
    """1-click USA Hot Client discovery + personalized Voice OS pitch/closing generator."""

    niche_keyword: str = Field(default="hvac", min_length=2, max_length=120)
    city_query: str = Field(default="Austin, TX", min_length=2, max_length=160)
    custom_prompt: Optional[str] = Field(default=None, max_length=2000)
    max_results: int = Field(default=15, ge=1, le=50)
    campaign_id: Optional[str] = None
    include_existing_hunter_leads: bool = True


class LeadManualCreateRequest(BaseModel):
    """Add a single manual lead (normalized to E.164, saved with status='new')."""

    business_name: str = Field(min_length=2, max_length=180)
    phone_raw: str = Field(min_length=6, max_length=32)
    default_region: str = Field(default="US", min_length=2, max_length=4)
    email: Optional[EmailStr] = None
    website_url: Optional[str] = Field(default=None, max_length=300)
    city: Optional[str] = Field(default=None, max_length=120)
    state_or_country: Optional[str] = Field(default=None, max_length=120)
    category: Optional[str] = Field(default=None, max_length=120)
    campaign_id: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class LeadBulkApproveRequest(BaseModel):
    """Explicit human approval transitioning leads from 'new' -> 'approved_for_call'."""

    lead_ids: List[str] = Field(min_length=1, max_length=500)
    campaign_id: Optional[str] = None


class LeadApproveAndCallRequest(BaseModel):
    """Explicit human approval & immediate single-lead Voice OS outbound SIP call."""

    edited_script_summary: Optional[str] = Field(default=None, max_length=4000)
    edited_notes: Optional[str] = Field(default=None, max_length=1500)
    whatsapp_contact_number: str = Field(default="03238300330 (+92 323 8300330)", max_length=64)
    confirm_compliance: bool = True


class LeadUpdateRequest(BaseModel):
    """Update notes, DNC flag, or status on a lead."""

    status: Optional[Literal["new", "approved_for_call", "interested", "not_interested", "do_not_call", "converted"]] = None
    dnc_flag: Optional[bool] = None
    notes: Optional[str] = Field(default=None, max_length=1000)
    campaign_id: Optional[str] = None


class DncCreateRequest(BaseModel):
    """Add a phone number to global or tenant DNC registry."""

    phone_e164: E164Phone
    reason: Optional[str] = Field(default="Manual suppression", max_length=300)
    source: Literal["ai_call_opt_out", "manual_admin", "manual_client", "invalid_number"] = "manual_client"


class CampaignUpdateRequest(BaseModel):
    """Update campaign details (modifying script/offer revokes human approval automatically)."""

    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    calling_window_start: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
    calling_window_end: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
    daily_call_cap: Optional[int] = Field(default=None, ge=1, le=2000)
    timezone: Optional[str] = None
    offer_summary: Optional[str] = Field(default=None, max_length=1000)
    script_prompt: Optional[str] = Field(default=None, max_length=4000)
    transfer_hot_leads_to_human: Optional[bool] = None
    allow_in_call_payment_link: Optional[bool] = None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in _VALID_TIMEZONES:
            raise ValueError(f"Unknown IANA timezone: {value}")
        return value


class LeadCallResultWebhookPayload(BaseModel):
    """Post-call qualification / DNC opt-out / transcript payload for outbound leads."""

    tenant_id: str
    campaign_id: Optional[str] = None
    lead_id: str
    call_id: Optional[str] = None
    phone_e164: E164Phone
    call_outcome: str = Field(min_length=2, max_length=64)
    lead_score: int = Field(default=0, ge=0, le=100)
    contact_name: Optional[str] = None
    notes: Optional[str] = None
    mark_dnc: bool = False
    dnc_reason: Optional[str] = None
    amd_result: Optional[Literal["human", "machine", "unknown"]] = None
    handled_by: Optional[Literal["ai_agent", "human_rep", "transferred_to_human"]] = None
    tcpa_disclosure_played: bool = True
    dtmf_inputs: Optional[List[Dict[str, Any]]] = None
    transcript_turns: Optional[List[Dict[str, Any]]] = None
    duration_seconds: int = Field(default=0, ge=0, le=86400)
    release_semaphore: bool = True
