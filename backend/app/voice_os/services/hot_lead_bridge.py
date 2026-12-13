"""Bridge TaloxTech USA Hot Lead Finder with Voice OS personalized call scripts & closing strategies.

STRICT SAFETY INVARIANTS:
- Never auto-approves leads or campaigns for dialing.
- Every synced/discovered lead enters `vos_leads` with `status = 'new'`.
- Human review of the personalized script + closing strategy is mandatory before calling.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings

INDUSTRY_CLOSING_PLAYBOOKS: Dict[str, Dict[str, str]] = {
    "law": {
        "label": "Law Firms & Legal Intake",
        "roi_anchor": "One captured case retainer covers years of 24/7 AI intake.",
        "opening_angle": "New legal callers dial the next firm on Google the second they hit voicemail.",
        "objection_playbook": (
            "Price: 1 signed retainer pays for the year. "
            "Have paralegals: Covers after-hours, court hours, and overflow intake without replacing staff. "
            "Send info: Offer a 60-second mock intake call to hear confidentiality & conflict intake live."
        ),
        "closing_strategy": "Offer a live 60-second legal intake test call, then book a 15-min setup ONLY on yes.",
    },
    "medical": {
        "label": "Medical, Dental & MedSpa Clinics",
        "roi_anchor": "One recovered new patient ($500-$1,500 value) pays for the whole month.",
        "opening_angle": "Front desks get slammed at peak hours, causing high-value appointment requests to drop.",
        "objection_playbook": (
            "Price: A single booked consult covers monthly cost. "
            "Front desk busy: Answers overflow and after-hours calls and books directly into open slots. "
            "Send info: Offer a 10-min walkthrough showing HIPAA-safe triage without taking card numbers by phone."
        ),
        "closing_strategy": "Demo instant appointment booking in 60 seconds, then trigger onboarding ONLY after explicit consent.",
    },
    "real_estate": {
        "label": "Real Estate Brokerages & Teams",
        "roi_anchor": "Responding in under 5 seconds prevents losing $5,000+ commissions while at showings.",
        "opening_angle": "Buyers and sellers rarely wait for voicemails when agents are showing properties.",
        "objection_playbook": (
            "Price: A fraction of one commission. "
            "Agents handle calls: Qualifies buyer budget, timeline, and neighborhood instantly while agents show homes. "
            "Send info: Invite them to test a live property-inquiry roleplay right now."
        ),
        "closing_strategy": "Prove speed-to-lead live on the call, then schedule onboarding ONLY if they agree.",
    },
    "home_services": {
        "label": "Home Services (HVAC, Plumbing, Roofing)",
        "roi_anchor": "One saved emergency dispatch ($500-$3,000) pays for multiple months instantly.",
        "opening_angle": "Emergency callers in the field never leave voicemails—they call the next contractor.",
        "objection_playbook": (
            "Price: 1 emergency dispatch covers the plan. "
            "Already have office/voicemail: Captures night, weekend, and roof-top calls and books dispatch slots live. "
            "Send info: Offer a quick 60-second emergency dispatch demo on their phone."
        ),
        "closing_strategy": "Anchor missed emergency job ROI, demo live booking, and onboard ONLY after clear yes.",
    },
    "general": {
        "label": "General B2B & Local Services",
        "roi_anchor": "One saved customer per month covers the Starter plan with zero lock-in.",
        "opening_angle": "Missed inbound calls and delayed callbacks silently leak ready-to-buy customers.",
        "objection_playbook": (
            "Price: 1 saved customer pays for the whole month. "
            "Have staff: Works as 24/7 after-hours & peak-overflow backup. "
            "Skeptical of AI: Point out they are talking to this exact AI voice quality right now."
        ),
        "closing_strategy": "Use 1-job ROI math, offer a 60-second live test, and start onboarding ONLY after explicit yes.",
    },
}


def resolve_industry_playbook(category: str) -> Dict[str, str]:
    """Match a lead niche/category to the best tailored USA B2B sales playbook."""
    norm = (category or "").strip().lower()
    if any(k in norm for k in ("law", "legal", "attorney", "lawyer", "firm")):
        key = "law"
    elif any(k in norm for k in ("med", "clinic", "dental", "dentist", "doctor", "skin", "spa", "health", "therapy")):
        key = "medical"
    elif any(k in norm for k in ("real estate", "realtor", "realty", "broker", "property", "mortgage")):
        key = "real_estate"
    elif any(k in norm for k in ("hvac", "plumb", "roof", "electric", "heating", "cooling", "repair", "contractor")):
        key = "home_services"
    else:
        key = "general"
    return {"industry_key": key, **INDUSTRY_CLOSING_PLAYBOOKS[key]}


def generate_usa_hot_client_prompt(
    *,
    niche_keyword: str,
    city_query: str,
    custom_prompt: Optional[str] = None,
) -> str:
    """Return a sharp USA B2B discovery & closing strategy prompt (user-edited or auto-generated)."""
    cleaned = (custom_prompt or "").strip()
    if cleaned:
        return cleaned
    return (
        f"Target high-intent {niche_keyword} businesses in {city_query} (USA) that miss inbound "
        f"calls after hours or lack instant 24/7 booking/AI reception. Open with a local, "
        f"zero-fluff value hook referencing their missed-call revenue leak, mirror 1 specific "
        f"website/booking gap, offer a risk-free live AI demo or 15-minute setup, handle price "
        f"objections with ROI math (1 recovered job pays for the month), and ONLY trigger "
        f"onboarding/booking after the decision-maker explicitly consents."
    )


async def _try_ai_personalize_pitch(
    *,
    business_name: str,
    category: str,
    city: str,
    website_url: Optional[str],
    pain_points: List[str],
    strategy_prompt: str,
) -> Optional[Dict[str, str]]:
    """Optionally enrich the personalized call hook & closing idea using Groq/DeepSeek."""
    api_key = (settings.deepseek_api_key or settings.groq_api_key or "").strip()
    if not api_key:
        return None

    use_deepseek = bool((settings.deepseek_api_key or "").strip())
    endpoint = (
        f"{settings.deepseek_base_url.rstrip('/')}/v1/chat/completions"
        if use_deepseek
        else "https://api.groq.com/openai/v1/chat/completions"
    )
    model = settings.ai_default_fast_model if use_deepseek else "qwen/qwen3.8-27b"

    user_msg = (
        f"Business: {business_name} ({category} in {city})\n"
        f"Website: {website_url or 'Not listed'}\n"
        f"Detected gaps: {', '.join(pain_points) if pain_points else 'No 24/7 AI call answering or instant booking'}\n"
        f"Strategy guidance: {strategy_prompt}\n\n"
        "Return strict JSON with 3 short plain-text keys (no markdown): "
        '{"opening_hook": "...", "closing_strategy": "...", "consent_onboarding_step": "..."}'
    )
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a senior USA B2B sales strategist. Write concise, respectful, "
                                "high-converting spoken phone hooks and ethical closing strategies. "
                                "Never start onboarding without explicit verbal consent."
                            ),
                        },
                        {"role": "user", "content": user_msg},
                    ],
                    "temperature": 0.4,
                    "max_tokens": 260,
                    "response_format": {"type": "json_object"},
                },
            )
        if resp.status_code >= 400:
            return None
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if isinstance(parsed, dict) and parsed.get("opening_hook") and parsed.get("closing_strategy"):
            return {
                "opening_hook": str(parsed["opening_hook"]).strip(),
                "closing_strategy": str(parsed["closing_strategy"]).strip(),
                "consent_onboarding_step": str(
                    parsed.get("consent_onboarding_step")
                    or "Ask for explicit permission first, then book a 15-min onboarding slot or send activation link."
                ).strip(),
            }
    except Exception:
        return None
    return None


async def build_personalized_call_brief(
    *,
    business_name: str,
    category: str,
    city: str,
    website_url: Optional[str] = None,
    pain_points: Optional[List[str]] = None,
    strategy_prompt: str,
    use_ai: bool = True,
) -> Dict[str, str]:
    """Build a structured, human-reviewable Voice OS call script & closing strategy."""
    gaps = [str(p).strip() for p in (pain_points or []) if str(p).strip()]
    gap_text = gaps[0] if gaps else "no 24/7 instant call answering or automated appointment booking"
    playbook = resolve_industry_playbook(category)

    ai_result = (
        await _try_ai_personalize_pitch(
            business_name=business_name,
            category=category,
            city=city,
            website_url=website_url,
            pain_points=gaps,
            strategy_prompt=f"{strategy_prompt}\nIndustry ROI Angle: {playbook['roi_anchor']}",
        )
        if use_ai
        else None
    )

    if ai_result:
        opening_hook = ai_result["opening_hook"]
        closing_strategy = ai_result["closing_strategy"]
        consent_step = ai_result["consent_onboarding_step"]
    else:
        opening_hook = (
            f"Hi {business_name} team, this is calling on behalf of TaloxTech in {city}. "
            f"{playbook['opening_angle']} I noticed {gap_text} — how are you capturing missed {category} calls right now?"
        )
        closing_strategy = f"{playbook['roi_anchor']} {playbook['closing_strategy']}"
        consent_step = (
            "WAIT FOR EXPLICIT YES: Only after the decision-maker says 'yes, set it up' or 'send the link', "
            "book an onboarding slot or send the hosted activation link."
        )

    objection_playbook = playbook["objection_playbook"]
    summary_block = (
        f"INDUSTRY PLAYBOOK: {playbook['label']} ({playbook['industry_key']})\n"
        f"OPENING HOOK: {opening_hook}\n"
        f"PAIN POINT: {gap_text}\n"
        f"OBJECTION PLAYBOOK: {objection_playbook}\n"
        f"CLOSING STRATEGY: {closing_strategy}\n"
        f"ONBOARDING RULE: {consent_step}"
    )
    return {
        "industry_key": playbook["industry_key"],
        "opening_hook": opening_hook,
        "objection_playbook": objection_playbook,
        "closing_strategy": closing_strategy,
        "consent_step": consent_step,
        "summary_block": summary_block,
    }
