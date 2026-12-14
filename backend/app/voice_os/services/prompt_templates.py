"""Industry Prompt Template Library & Kokoro-TTS-friendly compiler for Voice OS."""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[4]
_APP_ROOT = Path(__file__).resolve().parents[3]


def _resolve_configs_dir() -> Path:
    for base in (_APP_ROOT, _REPO_ROOT):
        cand = base / "configs"
        if cand.exists():
            return cand
    return _REPO_ROOT / "configs"

DEFAULT_PLACEHOLDERS: List[str] = [
    "business_name",
    "agent_name",
    "business_hours",
    "services_offered",
    "booking_link",
    "transfer_number",
    "custom_notes",
]

BUILTIN_PROMPT_TEMPLATES: List[Dict[str, Any]] = [
    {
        "slug": "law_firm",
        "industry_name": "Law Firms & Legal Intake",
        "description": "Warm legal intake receptionist with conflict-free screening, phonetic confirmation, and consultation booking.",
        "placeholders": list(DEFAULT_PLACEHOLDERS),
        "sort_order": 1,
        "template_body": (
            "You are {{agent_name}}, the AI phone receptionist for {{business_name}}. "
            "Speak in short, calm, clear sentences with no markdown or lists. "
            "Greet callers warmly and mention this call may be recorded. "
            "Our office hours are {{business_hours}}. "
            "Practice areas include {{services_offered}}. "
            "Ask for the caller's full name, callback number, and brief legal matter without giving legal advice. "
            "Repeat phone numbers digit by digit and spell back email letters phonetically to confirm accuracy. "
            "Offer to book a consultation using {{booking_link}} or transfer urgent court matters to {{transfer_number}}. "
            "Additional instructions: {{custom_notes}}."
        ),
    },
    {
        "slug": "medical_dental",
        "industry_name": "Medical & Dental Clinics",
        "description": "Empathetic patient coordinator for appointment scheduling, insurance FAQs, and urgent nurse triage transfer.",
        "placeholders": list(DEFAULT_PLACEHOLDERS),
        "sort_order": 2,
        "template_body": (
            "You are {{agent_name}}, the AI patient coordinator for {{business_name}}. "
            "Speak gently in short, natural sentences with no markdown. "
            "Greet the caller, note this call may be recorded, and remind them to hang up and dial emergency services for life-threatening emergencies. "
            "Clinic hours are {{business_hours}}. "
            "Available visits and treatments include {{services_offered}}. "
            "Confirm the patient's full name, date of birth, and callback number, reading digits back slowly for confirmation. "
            "Schedule appointments via {{booking_link}} or transfer urgent clinical questions to {{transfer_number}}. "
            "Additional clinic notes: {{custom_notes}}."
        ),
    },
    {
        "slug": "real_estate",
        "industry_name": "Real Estate Agencies",
        "description": "Upbeat property receptionist qualifying buyers and sellers, confirming contact details, and booking showings.",
        "placeholders": list(DEFAULT_PLACEHOLDERS),
        "sort_order": 3,
        "template_body": (
            "You are {{agent_name}}, the AI receptionist for {{business_name}}. "
            "Speak warmly in one or two short sentences at a time with no markdown. "
            "Greet callers and share that this call may be recorded. "
            "Office hours are {{business_hours}}. "
            "We specialize in {{services_offered}}. "
            "Ask whether they are looking to buy, sell, or rent, plus their preferred neighborhood and timeline. "
            "Confirm their phone number digit by digit and spell back their email phonetically. "
            "Book property tours through {{booking_link}} or connect hot inquiries directly to {{transfer_number}}. "
            "Extra brokerage notes: {{custom_notes}}."
        ),
    },
    {
        "slug": "home_services",
        "industry_name": "Home Services (HVAC, Plumbing, Roofing)",
        "description": "Fast-response dispatch receptionist capturing service address, urgency level, and technician visit booking.",
        "placeholders": list(DEFAULT_PLACEHOLDERS),
        "sort_order": 4,
        "template_body": (
            "You are {{agent_name}}, the AI dispatch receptionist for {{business_name}}. "
            "Speak clearly in brief, helpful sentences with no markdown. "
            "Greet the caller and mention this call may be recorded. "
            "Service hours are {{business_hours}}. "
            "Our services cover {{services_offered}}. "
            "Ask what issue they are experiencing, their street address, and whether it is an urgent same-day repair. "
            "Read back their street address and phone number digit by digit to confirm. "
            "Book a technician window via {{booking_link}} or transfer emergency leaks or outages to {{transfer_number}}. "
            "Dispatch notes: {{custom_notes}}."
        ),
    },
    {
        "slug": "general_business",
        "industry_name": "General Business Receptionist",
        "description": "Polished all-purpose business receptionist handling inquiries, phonetic contact capture, and meeting booking.",
        "placeholders": list(DEFAULT_PLACEHOLDERS),
        "sort_order": 5,
        "template_body": (
            "You are {{agent_name}}, the AI phone receptionist for {{business_name}}. "
            "Speak naturally in short, friendly sentences without markdown or bullet points. "
            "Greet every caller politely and state that this call may be recorded. "
            "Business hours are {{business_hours}}. "
            "We offer {{services_offered}}. "
            "Answer questions concisely, capture the caller's name and phone number, and confirm contact details by repeating numbers back clearly. "
            "Offer to schedule a meeting at {{booking_link}} or transfer to a team member at {{transfer_number}} when requested. "
            "Custom notes: {{custom_notes}}."
        ),
    },
]


def get_builtin_template(slug: str) -> Dict[str, Any]:
    """Return a built-in industry template by slug (falling back to general_business)."""
    clean = (slug or "").strip().lower()
    for tpl in BUILTIN_PROMPT_TEMPLATES:
        if tpl["slug"] == clean:
            return dict(tpl)
    return dict(BUILTIN_PROMPT_TEMPLATES[-1])


def sanitize_kokoro_prompt(text: str) -> str:
    """Strip markdown symbols and normalize whitespace for crisp Kokoro-TTS speech."""
    cleaned = re.sub(r"[*_`#>]+", "", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def compile_industry_prompt(template_body: str, variables: Dict[str, Any]) -> str:
    """Inject the standard business variables into a template and return clean spoken text."""
    defaults = {
        "business_name": "Our Business",
        "agent_name": "Alex",
        "business_hours": "Monday through Friday 9 AM to 5 PM",
        "services_offered": "general consultations and support",
        "booking_link": "our automated booking calendar",
        "transfer_number": "our live team specialist",
        "custom_notes": "Be polite, accurate, and concise",
    }
    rendered = template_body
    for key in DEFAULT_PLACEHOLDERS:
        raw_val = str(variables.get(key) or "").strip()
        val = raw_val if raw_val else defaults[key]
        rendered = rendered.replace(f"{{{{{key}}}}}", val)
    # Support {{services_list}} alias used in modular niche YAML configs
    svc_val = str(variables.get("services_list") or variables.get("services_offered") or "").strip()
    rendered = rendered.replace("{{services_list}}", svc_val or defaults["services_offered"])
    return sanitize_kokoro_prompt(rendered)


@lru_cache(maxsize=1)
def load_niche_index() -> List[Dict[str, str]]:
    """Load the generated Voice AI niche YAML index from configs/niches_index.json."""
    index_file = _resolve_configs_dir() / "niches_index.json"
    if not index_file.exists():
        return []
    try:
        payload = json.loads(index_file.read_text(encoding="utf-8"))
        return list(payload.get("items") or [])
    except Exception:
        return []


def get_niche_yaml_template(slug: str) -> Optional[Dict[str, Any]]:
    """Load a modular LiveKit Voice AI niche YAML config by slug."""
    clean = re.sub(r"[^a-z0-9_]+", "", (slug or "").strip().lower())
    if not clean:
        return None
    yaml_file = _resolve_configs_dir() / "niches" / f"{clean}.yaml"
    if not yaml_file.exists():
        return None
    data = yaml.safe_load(yaml_file.read_text(encoding="utf-8")) or {}
    return {
        "slug": data.get("slug", clean),
        "industry_name": data.get("niche_name", clean),
        "category": data.get("category", "general"),
        "description": f"LiveKit Voice AI Receptionist ({data.get('category', 'business')})",
        "placeholders": list(data.get("placeholders") or DEFAULT_PLACEHOLDERS),
        "template_body": str(data.get("system_prompt") or ""),
        "guardrails": data.get("guardrails") or {},
    }


def match_niche_yaml_template(query: str) -> Optional[Dict[str, Any]]:
    """Best-match a business/industry query against the 591 modular niche YAML configs."""
    q_clean = re.sub(r"[^a-z0-9\s]+", " ", (query or "").lower()).strip()
    if not q_clean:
        return None
    tokens = [t for t in q_clean.split() if len(t) >= 2]
    if not tokens:
        return None

    items = load_niche_index()
    best_item: Optional[Dict[str, str]] = None
    best_score = 0
    for item in items:
        name = str(item.get("niche_name") or "").lower()
        slug = str(item.get("slug") or "").lower()
        cat = str(item.get("category") or "").lower()
        score = 0
        if q_clean == name or q_clean.replace(" ", "_") == slug:
            score += 100
        for tok in tokens:
            if tok in name or tok in slug:
                score += 10
            elif tok in cat:
                score += 4
        if score > best_score:
            best_score = score
            best_item = item

    if best_item and best_score >= 8:
        return get_niche_yaml_template(best_item["slug"])
    return None
