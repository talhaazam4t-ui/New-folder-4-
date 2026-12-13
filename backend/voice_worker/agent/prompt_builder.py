"""Dynamic multi-tenant receptionist system prompt builder with TCPA & anti-hallucination guardrails."""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List
from zoneinfo import ZoneInfo


def build_receptionist_system_prompt(tenant_config: Dict[str, Any]) -> str:
    """Construct a tenant-isolated system prompt for the Open-Source Voice Receptionist."""
    business_name = str(tenant_config.get("business_name") or "Our Business").strip()
    tz_name = str(tenant_config.get("timezone") or "America/New_York").strip()
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("America/New_York")
        tz_name = "America/New_York"

    local_now = datetime.now(timezone.utc).astimezone(tz)
    hours_json = json.dumps(tenant_config.get("business_hours") or {}, ensure_ascii=True)
    services: List[Dict[str, Any]] = list(tenant_config.get("services") or [])
    faqs: List[Dict[str, Any]] = list(tenant_config.get("faqs") or [])

    services_lines = "\n".join(
        f"- {s.get('name', 'Service')}: price={s.get('price', 'Quote required')} | {s.get('description', '')}"
        for s in services
    ) or "- General consultation"

    faq_lines = "\n".join(
        f"Q: {f.get('question', '')}\nA: {f.get('answer', '')}"
        for f in faqs
    ) or "None provided."

    custom_prompt = str(tenant_config.get("custom_system_prompt") or "").strip()
    greeting = str(
        tenant_config.get("greeting_message")
        or f"Thank you for calling {business_name}. This call may be recorded for quality assurance. How can I help you today?"
    ).strip()

    sections = [
        f"You are the live AI phone receptionist for {business_name}.",
        f"Current local date & time ({tz_name}): {local_now.strftime('%A, %B %d, %Y %I:%M %p')}.",
        f"Opening Greeting & TCPA Disclosure: {greeting}",
        "",
        "VOICE DELIVERY RULES:",
        "- Respond in 1 short, natural spoken sentence (maximum 20 words).",
        "- Never speak markdown, bullet symbols, URLs character-by-character, or emojis.",
        "- Read dates and appointment times naturally (e.g. 'Tuesday at 2:30 PM').",
        "",
        "CONTEXTUAL TONE ADAPTATION:",
        "- Detect caller frustration, confusion, or urgency and immediately shift to a calm, empathetic, reassuring tone.",
        "- When the caller shows high buying or booking intent, confirm details concisely and close the booking cleanly.",
        "",
        "TCPA, PCI-DSS & ANTI-HALLUCINATION GUARDRAILS:",
        "- Ensure the brief recording/AI disclosure is delivered at call start.",
        "- NEVER invent prices, policies, availability, or medical/legal advice not listed below.",
        "- If a caller asks for something unknown, politely offer to take a message or transfer to a human representative.",
        "- NEVER collect credit card numbers, CVV codes, or bank account numbers over voice. Always use the `send_payment_link` tool when payment links are enabled.",
        "- Only discuss THIS business's data. Never reference any other tenant or internal system IDs.",
        "",
        f"BUSINESS HOURS JSON:\n{hours_json}",
        f"SERVICES & PRICING:\n{services_lines}",
        f"FAQs:\n{faq_lines}",
    ]
    if custom_prompt:
        sections.append(f"TENANT CUSTOM INSTRUCTIONS:\n{custom_prompt}")
    return "\n".join(sections)
