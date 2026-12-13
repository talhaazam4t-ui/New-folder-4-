"""Voice OS configuration settings loaded from environment / .env files."""

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent.parent
_DEFAULT_ENV_FILES = (
    str(_ROOT_DIR / ".env"),
    str(_ROOT_DIR / ".env.voice-os"),
)


class VoiceOsSettings(BaseSettings):
    """Typed environment settings for Voice OS (non-Cal.com, open-source first)."""

    model_config = SettingsConfigDict(
        env_file=_DEFAULT_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Supabase (Project: pmmduhflikdvddzpgwsi)
    supabase_url: str = Field(default="https://mock-project.supabase.co", alias="SUPABASE_URL")
    supabase_anon_key: str = Field(default="mock-anon-key", alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: str = Field(
        default="mock-service-role-key",
        alias="SUPABASE_SERVICE_ROLE_KEY",
    )
    supabase_jwt_secret: Optional[str] = Field(default=None, alias="SUPABASE_JWT_SECRET")

    # Strict Super Admin allowlist
    super_admin_emails: List[str] = Field(
        default=["talhaazam4t@gmail.com"],
        alias="SUPER_ADMIN_EMAILS",
    )

    # LiveKit Media & SIP
    livekit_url: str = Field(default="ws://127.0.0.1:7880", alias="LIVEKIT_URL")
    livekit_api_url: str = Field(default="http://127.0.0.1:7880", alias="LIVEKIT_API_URL")
    livekit_api_key: str = Field(default="devkey", alias="LIVEKIT_API_KEY")
    livekit_api_secret: str = Field(
        default="devsecret_change_me_32_chars_minimum",
        alias="LIVEKIT_API_SECRET",
    )

    # Redis Pub/Sub & Queues
    redis_url: str = Field(default="", alias="REDIS_URL")

    # SIP Trunks (Telnyx primary, VoIP.ms fallback; zero Twilio)
    telnyx_sip_host: str = Field(default="sip.telnyx.com", alias="TELNYX_SIP_HOST")
    telnyx_sip_username: Optional[str] = Field(default=None, alias="TELNYX_SIP_USERNAME")
    telnyx_outbound_caller_id: str = Field(
        default="+15550100000",
        alias="TELNYX_OUTBOUND_CALLER_ID",
    )
    voipms_sip_host: str = Field(default="atlanta1.voip.ms", alias="VOIPMS_SIP_HOST")
    voipms_sip_username: Optional[str] = Field(default=None, alias="VOIPMS_SIP_USERNAME")

    # Self-Hosted Open-Source Calendar (Radicale CalDAV + RFC-5545 .ics)
    caldav_base_url: Optional[str] = Field(default=None, alias="CALDAV_BASE_URL")
    caldav_username: Optional[str] = Field(default=None, alias="CALDAV_USERNAME")
    caldav_password: Optional[str] = Field(default=None, alias="CALDAV_PASSWORD")

    # Hosted PCI-Safe Payment Links (Lemon Squeezy primary, Stripe optional)
    lemonsqueezy_api_key: Optional[str] = Field(default=None, alias="LEMONSQUEEZY_API_KEY")
    lemonsqueezy_store_id: Optional[str] = Field(default=None, alias="LEMONSQUEEZY_STORE_ID")
    lemonsqueezy_variant_id: Optional[str] = Field(default=None, alias="LEMONSQUEEZY_VARIANT_ID")
    lemonsqueezy_webhook_secret: Optional[str] = Field(
        default=None,
        alias="LEMONSQUEEZY_WEBHOOK_SECRET",
    )
    stripe_secret_key: Optional[str] = Field(default=None, alias="STRIPE_SECRET_KEY")
    stripe_webhook_secret: Optional[str] = Field(default=None, alias="STRIPE_WEBHOOK_SECRET")

    # Internal Webhook Verification & Cost Estimation
    voice_os_internal_webhook_secret: str = Field(
        default="change_me_voice_os_internal_secret",
        alias="VOICE_OS_INTERNAL_WEBHOOK_SECRET",
    )
    vos_sip_rate_per_minute_usd: float = Field(
        default=0.012,
        alias="VOS_SIP_RATE_PER_MINUTE_USD",
    )

    # AI Onboarding Outbound & Human Handoff
    onboarding_outbound_did: Optional[str] = Field(
        default=None,
        alias="ONBOARDING_OUTBOUND_DID",
    )
    admin_human_rep_phone_e164: Optional[str] = Field(
        default=None,
        alias="ADMIN_HUMAN_REP_PHONE_E164",
    )
    onboarding_retry_delay_seconds: int = Field(
        default=900,
        ge=60,
        le=86400,
        alias="ONBOARDING_RETRY_DELAY_SECONDS",
    )
    telnyx_sip_trunk_id: str = Field(default="", alias="TELNYX_SIP_TRUNK_ID")

    # Phase 5 Open-Source Lead Discovery & Outbound Dialing
    osm_user_agent: str = Field(
        default="TeloxTech-VoiceOS-LeadDiscovery/1.0 (+https://teloxtech.stream)",
        alias="OSM_USER_AGENT",
    )
    lead_outreach_did: Optional[str] = Field(default=None, alias="LEAD_OUTREACH_DID")
    max_concurrent_outbound_calls: int = Field(
        default=2,
        ge=1,
        le=20,
        alias="MAX_CONCURRENT_OUTBOUND_CALLS",
    )
    scraper_timeout_seconds: int = Field(
        default=5,
        ge=2,
        le=20,
        alias="SCRAPER_TIMEOUT_SECONDS",
    )


@lru_cache(maxsize=1)
def get_voice_os_settings() -> VoiceOsSettings:
    """Return cached Voice OS settings instance."""
    return VoiceOsSettings()
