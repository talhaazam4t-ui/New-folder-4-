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
    api_key = (settings.groq_api_key or settings.deepseek_api_key or "").strip()
    if not api_key:
        return None

    use_groq = bool((settings.groq_api_key or "").strip())
    endpoint = (
        "https://api.groq.com/openai/v1/chat/completions"
        if use_groq
        else f"{settings.deepseek_base_url.rstrip('/')}/v1/chat/completions"
    )
    model = "llama-3.1-8b-instant" if use_groq else settings.ai_default_fast_model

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

    ai_result = (
        await _try_ai_personalize_pitch(
            business_name=business_name,
            category=category,
            city=city,
            website_url=website_url,
            pain_points=gaps,
            strategy_prompt=strategy_prompt,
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
            f"I noticed {gap_text} when customers reach out after hours — quick 20-second question: "
            f"how are you capturing missed {category} calls right now?"
        )
        closing_strategy = (
            f"1) Anchor ROI: 1 saved {category} customer covers the entire monthly plan. "
            f"2) Offer a live 60-second AI test call on their own phone so they hear the voice quality. "
            f"3) Risk reversal: start on Starter with zero setup lock-in."
        )
        consent_step = (
            "WAIT FOR EXPLICIT YES: Only after the owner says 'yes, set it up' or 'send the link', "
            "trigger Voice OS onboarding booking or send the hosted activation link."
        )

    summary_block = (
        f"OPENING HOOK: {opening_hook}\n"
        f"PAIN POINT: {gap_text}\n"
        f"CLOSING STRATEGY: {closing_strategy}\n"
        f"ONBOARDING RULE: {consent_step}"
    )
    return {
        "opening_hook": opening_hook,
        "closing_strategy": closing_strategy,
        "consent_step": consent_step,
        "summary_block": summary_block,
    }
