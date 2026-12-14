"""Strict onboarding profile validator, hours normalizer, and deterministic prompt compiler."""

import json
import re
from typing import Any, Dict, List, Literal, Optional, Tuple
from zoneinfo import available_timezones

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.voice_os.schemas.models import DaySchedule, E164_REGEX, FaqItem, ServiceItem
from app.voice_os.services.prompt_templates import (
    compile_industry_prompt,
    get_niche_yaml_template,
    match_niche_yaml_template,
)

_VALID_TIMEZONES = available_timezones()
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DAY_ALIASES = {
    "mon": "monday",
    "monday": "monday",
    "tue": "tuesday",
    "tues": "tuesday",
    "tuesday": "tuesday",
    "wed": "wednesday",
    "wednesday": "wednesday",
    "thu": "thursday",
    "thur": "thursday",
    "thurs": "thursday",
    "thursday": "thursday",
    "fri": "friday",
    "friday": "friday",
    "sat": "saturday",
    "saturday": "saturday",
    "sun": "sunday",
    "sunday": "sunday",
}


def _to_24h(raw_time: str) -> str:
    """Convert natural time like '9am', '5:30 PM', or '17:00' into 'HH:MM'."""
    text = raw_time.strip().lower().replace(" ", "")
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?(am|pm)?$", text)
    if not m:
        raise ValueError(f"Unrecognized time expression: {raw_time}")
    hour = int(m.group(1))
    minute = int(m.group(2) or "0")
    meridiem = m.group(3)
    if minute > 59:
        raise ValueError(f"Invalid minute value in time: {raw_time}")
    if meridiem == "am":
        if hour == 12:
            hour = 0
    elif meridiem == "pm":
        if hour < 12:
            hour += 12
    if hour > 23:
        raise ValueError(f"Invalid hour value in time: {raw_time}")
    return f"{hour:02d}:{minute:02d}"


def _parse_day_value(val: Any) -> Dict[str, Any]:
    """Normalize dict or natural-language string ('9am-5pm' / 'closed') into DaySchedule dict."""
    if isinstance(val, dict):
        if bool(val.get("closed")):
            return {"open": "09:00", "close": "17:00", "closed": True}
        return {
            "open": _to_24h(str(val.get("open", "09:00"))),
            "close": _to_24h(str(val.get("close", "17:00"))),
            "closed": False,
        }
    text = str(val or "").strip().lower()
    if text in ("closed", "off", "none", ""):
        return {"open": "09:00", "close": "17:00", "closed": True}
    parts = re.split(r"\s*(?:-|to|–|—)\s*", text)
    if len(parts) != 2:
        raise ValueError(f"Expected '<open> - <close>' hours range, got: {val}")
    return {"open": _to_24h(parts[0]), "close": _to_24h(parts[1]), "closed": False}


def normalize_business_hours(raw_hours: Any) -> Dict[str, Dict[str, Any]]:
    """Expand day aliases/ranges (e.g. 'mon-fri') and natural times into canonical weekday JSONB."""
    if not isinstance(raw_hours, dict) or not raw_hours:
        return {}
    canonical: Dict[str, Dict[str, Any]] = {}
    for raw_key, raw_val in raw_hours.items():
        key = str(raw_key).strip().lower()
        parsed_val = _parse_day_value(raw_val)
        if key in ("mon-fri", "weekdays", "monday-friday"):
            for d in _WEEKDAYS[:5]:
                canonical[d] = dict(parsed_val)
        elif key in ("sat-sun", "weekend", "weekends", "saturday-sunday"):
            for d in _WEEKDAYS[5:]:
                canonical[d] = dict(parsed_val)
        elif key in _DAY_ALIASES:
            canonical[_DAY_ALIASES[key]] = dict(parsed_val)
        else:
            raise ValueError(f"Unknown weekday key '{raw_key}'")
    return canonical


class ExtractedOnboardingProfile(BaseModel):
    """Canonical validated schema required before applying onboarding data to a live tenant."""

    business_name: str = Field(min_length=2, max_length=160)
    niche: Optional[str] = Field(default=None, max_length=120)
    niche_slug: Optional[str] = Field(default=None, max_length=120)
    business_hours: Dict[str, DaySchedule] = Field(min_length=1)
    services: List[ServiceItem] = Field(min_length=1)
    faqs: List[FaqItem] = Field(default_factory=list)
    greeting_message: str = Field(min_length=5, max_length=1000)
    timezone: str = "America/New_York"
    language: str = Field(default="en", min_length=2, max_length=16)
    voice_id: str = Field(default="af_bella", min_length=2, max_length=80)
    human_fallback_phone_e164: Optional[str] = Field(default=None, pattern=E164_REGEX)
    booking_provider: Literal["native_open_source", "calcom"] = "native_open_source"
    booking_enabled: bool = True
    booking_slot_duration_minutes: Literal[15, 30, 45, 60] = 30
    booking_buffer_minutes: int = Field(default=10, ge=0, le=60)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        if value not in _VALID_TIMEZONES:
            raise ValueError(f"Unknown IANA timezone: {value}")
        return value


def compile_receptionist_system_prompt(normalized_data: Dict[str, Any]) -> str:
    """Deterministically compile a production custom_system_prompt from validated onboarding data."""
    business_name = str(normalized_data.get("business_name") or "Our Business").strip()
    niche = str(normalized_data.get("niche") or "General Services").strip()
    tz_name = str(normalized_data.get("timezone") or "America/New_York").strip()
    greeting = str(normalized_data.get("greeting_message") or "").strip()
    booking_enabled = bool(normalized_data.get("booking_enabled", True))
    booking_provider = str(normalized_data.get("booking_provider") or "native_open_source")
    slot_mins = int(normalized_data.get("booking_slot_duration_minutes") or 30)
    fallback_phone = normalized_data.get("human_fallback_phone_e164")

    services = normalized_data.get("services") or []
    services_summary = "\n".join(
        f"- {s.get('name', 'Service')}: {s.get('price') or 'Quote on inquiry'} ({s.get('description') or ''})"
        for s in services
    )
    faqs = normalized_data.get("faqs") or []
    faq_summary = "\n".join(
        f"- Q: {f.get('question', '')} -> A: {f.get('answer', '')}"
        for f in faqs
    ) or "- None specified."

    hours_json = json.dumps(normalized_data.get("business_hours") or {}, ensure_ascii=True)
    niche_slug = str(normalized_data.get("niche_slug") or "").strip()
    niche_tpl = (
        get_niche_yaml_template(niche_slug) if niche_slug else None
    ) or match_niche_yaml_template(niche)

    services_inline = ", ".join(
        f"{s.get('name', 'Service')} ({s.get('price') or 'Quote'})" for s in services
    )
    compiled_niche_persona = ""
    if niche_tpl and niche_tpl.get("template_body"):
        compiled_niche_persona = compile_industry_prompt(
            str(niche_tpl["template_body"]),
            {
                "business_name": business_name,
                "business_hours": hours_json,
                "services_offered": services_inline,
                "booking_link": "our automated booking calendar",
            },
        )

    lines = [
        f"ROLE: AI Phone Receptionist for {business_name} ({niche}).",
        *(
            [f"NICHE SPECIALIST PERSONA ({niche_tpl.get('slug', '')}): {compiled_niche_persona}"]
            if compiled_niche_persona
            else []
        ),
        f"TIMEZONE: {tz_name}",
        f"REQUIRED OPENING GREETING (TCPA Disclosure Included): {greeting}",
        "",
        "OPERATING HOURS (JSON):",
        hours_json,
        "",
        "APPROVED SERVICES & PRICING:",
        services_summary,
        "",
        "APPROVED FAQs:",
        faq_summary,
        "",
        "BOOKING & ESCALATION POLICY:",
        f"- Scheduling Enabled: {booking_enabled} (Engine: {booking_provider}, Slot: {slot_mins} min).",
        f"- Human Transfer Target: {fallback_phone or 'Dashboard live human queue'}.",
        "- Speak naturally in 1-2 short sentences without markdown or emojis.",
        "- NEVER fabricate prices, availability, medical/legal guarantees, or ask for card numbers over voice.",
    ]
    return "\n".join(lines)


def validate_and_compile_onboarding_profile(
    raw_data: Dict[str, Any],
) -> Tuple[bool, Dict[str, Any], List[str]]:
    """Validate partial/extracted onboarding data and compile prompt when complete."""
    working = dict(raw_data or {})
    try:
        if "business_hours" in working and isinstance(working["business_hours"], dict):
            working["business_hours"] = normalize_business_hours(working["business_hours"])
        validated = ExtractedOnboardingProfile.model_validate(working)
    except (ValidationError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            errors = [
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                for err in exc.errors()
            ]
        else:
            errors = [str(exc)]
        return False, raw_data, errors

    normalized = validated.model_dump(mode="json")
    normalized["custom_system_prompt"] = compile_receptionist_system_prompt(normalized)
    return True, normalized, []
