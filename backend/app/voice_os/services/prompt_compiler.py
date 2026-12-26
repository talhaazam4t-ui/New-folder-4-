"""Deterministic 1-Click Modular Prompt & Playbook Compiler (Inbound + Outbound).

Converts structured ON/OFF toggles, 4-option radio boxes, dynamic service/price rows,
and custom rules/tricks/objections into clean, production-ready system prompts in <1ms.
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

def _resolve_configs_dir() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "configs",
        here.parents[4] / "configs",
        Path("/app/configs"),
        Path.cwd() / "configs",
    ]
    for cand in candidates:
        if (cand / "industry_prompt_boxes.json").is_file():
            return cand
    return candidates[0]


CONFIGS_DIR = _resolve_configs_dir()
PRESETS_PATH = CONFIGS_DIR / "industry_prompt_boxes.json"
NICHES_DIR = CONFIGS_DIR / "niches"
SAFE_SLUG_RE = re.compile(r"^[a-z0-9_-]{2,80}$")


class ServiceBoxItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    name: str = Field(..., min_length=1, max_length=160)
    price: str = Field(default="", max_length=64)
    enabled: bool = True
    custom: bool = False


class CustomRuleItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    text: str = Field(..., min_length=1, max_length=400)
    enabled: bool = True


class InboundPromptBlocks(BaseModel):
    industry_slug: str = Field(default="general_local_business", max_length=80)
    niche_slug: Optional[str] = Field(default=None, max_length=80)
    tone_id: str = Field(default="warm_friendly", max_length=64)
    call_goal_id: str = Field(default="book_calcom", max_length=64)
    quote_prices_on_call: bool = True
    custom_greeting: str = Field(default="", max_length=400)
    business_hours: str = Field(default="", max_length=240)
    services: List[ServiceBoxItem] = Field(default_factory=list)
    custom_rules: List[CustomRuleItem] = Field(default_factory=list)


class OpeningHookOption(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    label: str = Field(..., min_length=1, max_length=120)
    text: str = Field(..., min_length=1, max_length=500)
    enabled: bool = False


class ClosingTrickOption(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    label: str = Field(..., min_length=1, max_length=120)
    instruction: str = Field(..., min_length=1, max_length=500)
    enabled: bool = True


class ObjectionCardOption(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    label: str = Field(..., min_length=1, max_length=120)
    triggers: List[str] = Field(default_factory=list)
    rebuttal: str = Field(..., min_length=1, max_length=600)
    enabled: bool = True


class RateCardBox(BaseModel):
    starter_price: str = Field(default="$199/month", max_length=64)
    pro_price: str = Field(default="$299/month", max_length=64)
    setup_fee: str = Field(default="$0 setup fee", max_length=64)
    trial_offer: str = Field(default="7-day risk-free live test", max_length=120)


class OutboundPlaybookBoxes(BaseModel):
    niche_slug: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(..., min_length=2, max_length=120)
    keywords: List[str] = Field(default_factory=list)
    opening_hooks: List[OpeningHookOption] = Field(default_factory=list)
    roi_anchor: str = Field(default="", max_length=400)
    diagnostic_question: str = Field(default="", max_length=300)
    closing_tricks: List[ClosingTrickOption] = Field(default_factory=list)
    objection_cards: List[ObjectionCardOption] = Field(default_factory=list)
    rate_card: RateCardBox = Field(default_factory=RateCardBox)
    custom_instructions: str = Field(default="", max_length=1500)
    active: bool = True


@lru_cache(maxsize=1)
def load_industry_presets() -> Dict[str, Any]:
    if not PRESETS_PATH.is_file():
        return {
            "tone_options": [],
            "call_goal_options": [],
            "default_closing_tricks": [],
            "default_rate_card": RateCardBox().model_dump(),
            "inbound_industries": [],
            "outbound_industries": [],
            "niches_catalog": [],
        }
    return json.loads(PRESETS_PATH.read_text(encoding="utf-8"))


def load_niche_yaml_excerpt(niche_slug: Optional[str], max_chars: int = 900) -> str:
    """Safely load optional base expertise text from configs/niches/{slug}.yaml."""
    if not niche_slug or not SAFE_SLUG_RE.match(niche_slug):
        return ""
    candidate = (NICHES_DIR / f"{niche_slug}.yaml").resolve()
    try:
        candidate.relative_to(NICHES_DIR.resolve())
    except ValueError:
        return ""
    if not candidate.is_file():
        return ""
    raw = candidate.read_text(encoding="utf-8", errors="ignore").strip()
    if len(raw) > max_chars:
        return raw[:max_chars].rstrip() + "..."
    return raw


def _find_by_id(items: List[Dict[str, Any]], target_id: str) -> Optional[Dict[str, Any]]:
    for item in items:
        if str(item.get("id") or "") == target_id:
            return item
    return items[0] if items else None


def compile_inbound_prompt(
    blocks: InboundPromptBlocks,
    *,
    business_name: str = "our business",
) -> str:
    """Deterministically compile Inbound 1-click option boxes into a live AI Receptionist prompt."""
    presets = load_industry_presets()
    tone = _find_by_id(presets.get("tone_options") or [], blocks.tone_id)
    goal = _find_by_id(presets.get("call_goal_options") or [], blocks.call_goal_id)

    biz = (business_name or "our business").strip()
    lines: List[str] = [
        f"You are the 24/7 AI Phone Receptionist for {biz} (Industry: {blocks.industry_slug.replace('_', ' ')}).",
        "Keep every spoken reply concise (1-2 natural sentences, max 25 words) with zero markdown or bullet syntax aloud.",
    ]

    if blocks.custom_greeting.strip():
        lines.append(f"OPENING GREETING: \"{blocks.custom_greeting.strip()}\"")

    if blocks.business_hours.strip():
        lines.append(f"BUSINESS HOURS: {blocks.business_hours.strip()}")

    if tone:
        lines.append(f"VOICE TONE ({tone.get('label')}): {tone.get('instruction')}")

    if goal:
        lines.append(f"PRIMARY CALL GOAL ({goal.get('label')}): {goal.get('instruction')}")

    active_services = [s for s in blocks.services if s.enabled and s.name.strip()]
    if active_services:
        lines.append("ACTIVE SERVICES OFFERED:")
        for svc in active_services:
            if blocks.quote_prices_on_call and svc.price.strip():
                lines.append(f"- {svc.name.strip()}: {svc.price.strip()}")
            else:
                lines.append(f"- {svc.name.strip()}")
        if not blocks.quote_prices_on_call:
            lines.append("PRICING POLICY: Do not quote exact prices over the phone; offer to book a consultation or callback for a tailored quote.")
    else:
        lines.append("SERVICES: Answer general inquiries and collect caller contact details for follow-up.")

    active_rules = [r for r in blocks.custom_rules if r.enabled and r.text.strip()]
    if active_rules:
        lines.append("CUSTOM BUSINESS RULES:")
        for rule in active_rules:
            lines.append(f"- {rule.text.strip()}")

    base_excerpt = load_niche_yaml_excerpt(blocks.niche_slug)
    if base_excerpt:
        lines.append(f"DOMAIN KNOWLEDGE REFERENCE:\n{base_excerpt}")

    return "\n".join(lines).strip()


def compile_outbound_playbook(boxes: OutboundPlaybookBoxes) -> Dict[str, Any]:
    """Deterministically compile Outbound 1-click option boxes into an override payload + preview."""
    active_hook_obj = next((h for h in boxes.opening_hooks if h.enabled), None)
    if active_hook_obj is None and boxes.opening_hooks:
        active_hook_obj = boxes.opening_hooks[0]
    active_hook = active_hook_obj.text.strip() if active_hook_obj else ""

    active_tricks = [
        {"id": t.id, "label": t.label, "instruction": t.instruction.strip()}
        for t in boxes.closing_tricks
        if t.enabled and t.instruction.strip()
    ]
    active_objections = [
        {
            "id": o.id,
            "label": o.label,
            "triggers": list(o.triggers),
            "rebuttal": o.rebuttal.strip(),
        }
        for o in boxes.objection_cards
        if o.enabled and o.rebuttal.strip()
    ]

    preview_lines = [
        f"OUTBOUND PLAYBOOK: {boxes.display_name} ({boxes.niche_slug})",
        f"ACTIVE OPENING HOOK: {active_hook}",
        f"ROI ANCHOR: {boxes.roi_anchor.strip()}",
        f"DIAGNOSTIC QUESTION: {boxes.diagnostic_question.strip()}",
        (
            f"APPROVED RATE CARD: Starter {boxes.rate_card.starter_price} | "
            f"Pro {boxes.rate_card.pro_price} | {boxes.rate_card.setup_fee} | {boxes.rate_card.trial_offer}"
        ),
    ]
    if active_tricks:
        preview_lines.append("ACTIVE CLOSING TRICKS:")
        for tr in active_tricks:
            preview_lines.append(f"- [{tr['label']}] {tr['instruction']}")
    if active_objections:
        preview_lines.append("ACTIVE OBJECTION BATTLECARDS:")
        for ob in active_objections:
            preview_lines.append(f"- [{ob['label']}] {ob['rebuttal']}")
    if boxes.custom_instructions.strip():
        preview_lines.append(f"CUSTOM OUTBOUND NOTES:\n{boxes.custom_instructions.strip()}")

    return {
        "niche_slug": boxes.niche_slug,
        "display_name": boxes.display_name,
        "keywords": list(boxes.keywords),
        "opening_hook": active_hook,
        "roi_anchor": boxes.roi_anchor.strip(),
        "diagnostic_question": boxes.diagnostic_question.strip(),
        "closing_tricks": active_tricks,
        "objection_cards": active_objections,
        "rate_card": boxes.rate_card.model_dump(),
        "custom_instructions": boxes.custom_instructions.strip(),
        "compiled_preview": "\n".join(preview_lines).strip(),
    }
