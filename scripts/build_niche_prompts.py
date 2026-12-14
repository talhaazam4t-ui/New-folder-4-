"""Fetch awesome-chatgpt-prompts and build modular LiveKit Voice AI niche YAML configs."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

DATASET_URL = "https://raw.githubusercontent.com/f/awesome-chatgpt-prompts/main/prompts.csv"
ROOT_DIR = Path(__file__).resolve().parent.parent
NICHES_DIR = ROOT_DIR / "configs" / "niches"
INDEX_PATH = ROOT_DIR / "configs" / "niches_index.json"

SHARED_GUARDRAILS = {
    "max_sentences_per_turn": 2,
    "no_markdown_or_emojis": True,
    "no_price_hallucination": True,
    "no_binding_legal_or_medical_advice": True,
    "polite_fallback": (
        "If you are unsure about any price, policy, or availability, never guess; "
        "politely offer to take a callback number or book a slot via {{booking_link}}."
    ),
}

EXCLUDE_PATTERNS = re.compile(
    r"\b("
    r"joke|comedian|stand-up|rapper|poet|novelist|screenwriter|storyteller|story|"
    r"fictional|character|roleplay|movie critic|film critic|composer|song|"
    r"magician|astrologer|tarot|psychic|chess|tic-tac-toe|text-based adventure|"
    r"ascii|emoji|philosopher|debater|debate coach|football commentator|"
    r"terminal|console|interpreter|compiler|regex|repl|shell|powershell|bash|"
    r"linux|ubuntu|sql|python|javascript|typescript|solidity|ethereum|golang|rust|"
    r"php|c\+\+|java\b|docker|kubernetes|git\b|excel sheet|svg designer|ascii artist|"
    r"drunk|lunatic|gaslighter|flirt|dating|girlfriend|boyfriend|jailbreak|dan\b"
    r")\b",
    re.IGNORECASE,
)

CATEGORY_RULES: List[Tuple[str, re.Pattern[str]]] = [
    (
        "real_estate",
        re.compile(
            r"\b(real estate|realtor|property|leasing|mortgage|housing|home buyer|landlord|brokerage)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "healthcare",
        re.compile(
            r"\b(doctor|clinic|medical|dental|dentist|health|therapist|psychologist|counselor|nurse|"
            r"pharmacy|pharmacist|veterinarian|vet\b|nutritionist|dietitian|hospital|patient|wellness)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "legal",
        re.compile(
            r"\b(lawyer|legal|attorney|law firm|paralegal|contract|compliance|notary|immigration|court)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "finance_accounting",
        re.compile(
            r"\b(accountant|accounting|bookkeeper|tax|financial|finance|cfo|auditor|insurance|"
            r"investment|wealth|banking|payroll|invoice|budget)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "reception_support",
        re.compile(
            r"\b(receptionist|customer support|customer service|help desk|helpdesk|call center|"
            r"concierge|front desk|client service|client support|complaint|appointment|secretary|assistant)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "sales_marketing",
        re.compile(
            r"\b(sales|advertiser|marketing|seo|brand|public relations|pr\b|copywriter|"
            r"social media|growth|b2b|b2c|business strategist|startup|product manager|e-commerce|ecommerce)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "travel_hospitality",
        re.compile(
            r"\b(travel|hotel|hospitality|restaurant|chef|catering|tour guide|flight|booking|"
            r"event planner|wedding planner|resort|airbnb)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "recruitment_hr",
        re.compile(
            r"\b(recruiter|recruitment|human resources|hr\b|job interviewer|interviewer|career|"
            r"resume|talent|staffing|hiring)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "education_training",
        re.compile(
            r"\b(tutor|teacher|instructor|academy|training|course|admissions|academic|"
            r"english translator|spoken english|language)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "it_support",
        re.compile(
            r"\b(it support|tech support|technical support|it architect|cybersecurity|"
            r"network security|system administrator|it consultant|cloud consultant|helpdesk)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "local_services",
        re.compile(
            r"\b(mechanic|automotive|car|plumber|plumbing|electrician|hvac|roofing|contractor|"
            r"interior designer|architect|photographer|salon|fitness|personal trainer|logistics|"
            r"supply chain|delivery|cleaning|repair|landscaping|florist|tailor)\b",
            re.IGNORECASE,
        ),
    ),
]


def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")
    return cleaned[:64] or "business_niche"


def strip_markdown_and_emojis(text: str) -> str:
    cleaned = re.sub(r"[*_`#>|~\[\]]+", " ", text or "")
    cleaned = re.sub(r"^\s*[-+•\d]+\.\s+", "", cleaned, flags=re.MULTILINE)
    # Keep standard printable ASCII + common Latin punctuation for crisp TTS
    cleaned = re.sub(r"[^\x20-\x7E]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def classify_niche(act: str, prompt: str, for_devs: str) -> Optional[str]:
    act_clean = (act or "").strip()
    if not act_clean or EXCLUDE_PATTERNS.search(act_clean):
        return None
    if str(for_devs).strip().upper() == "TRUE":
        if not re.search(r"\b(it support|tech support|helpdesk|cybersecurity)\b", act_clean, re.IGNORECASE):
            return None

    for category, pattern in CATEGORY_RULES:
        if pattern.search(act_clean):
            return category

    # Secondary check in prompt text only for clear B2B/B2C service roles
    sample = f"{act_clean} {(prompt or '')[:260]}"
    if EXCLUDE_PATTERNS.search(sample):
        return None
    for category in ("reception_support", "sales_marketing", "local_services"):
        pattern = dict(CATEGORY_RULES)[category]
        if pattern.search(sample):
            return category
    return None


def summarize_role_context(raw_prompt: str, act: str) -> str:
    clean = strip_markdown_and_emojis(raw_prompt)
    clean = re.sub(
        r"^(I want you to act as (?:an|a)?\s*|Act as (?:an|a)?\s*)",
        "",
        clean,
        flags=re.IGNORECASE,
    ).strip()
    if not clean:
        return f"Assist callers on behalf of {act}."
    if len(clean) > 260:
        cut = clean[:260]
        last_period = cut.rfind(".")
        clean = cut[: last_period + 1] if last_period > 80 else cut.rstrip() + "."
    return clean


def build_voice_system_prompt(act: str, category: str, role_context: str) -> str:
    return (
        f"You are the AI phone receptionist and {act} specialist for {{{{business_name}}}}. "
        "Speak warmly in 1 to 2 short sentences per turn with zero markdown, bullet points, or emojis. "
        "Greet the caller politely and mention this call may be recorded. "
        "Our business hours are {{business_hours}} and our services include {{services_list}}. "
        f"Role focus ({category.replace('_', ' ')}): {role_context} "
        "Never guess or invent prices or policies; if unsure, politely offer a callback or book an appointment at {{booking_link}}."
    )


def main() -> None:
    csv.field_size_limit(10_000_000)
    raw = urllib.request.urlopen(DATASET_URL, timeout=30).read().decode("utf-8", errors="replace")
    rows = list(csv.DictReader(io.StringIO(raw)))

    NICHES_DIR.mkdir(parents=True, exist_ok=True)
    for old_file in NICHES_DIR.glob("*.yaml"):
        old_file.unlink()

    seen_slugs: Dict[str, int] = {}
    index_items: List[Dict[str, str]] = []

    for row in rows:
        act = str(row.get("act") or "").strip()
        prompt = str(row.get("prompt") or "").strip()
        for_devs = str(row.get("for_devs") or "").strip()
        category = classify_niche(act, prompt, for_devs)
        if not category:
            continue

        base_slug = slugify(act)
        count = seen_slugs.get(base_slug, 0) + 1
        seen_slugs[base_slug] = count
        slug = base_slug if count == 1 else f"{base_slug}_{count}"

        role_context = summarize_role_context(prompt, act)
        system_prompt = build_voice_system_prompt(act, category, role_context)

        yaml_payload = {
            "niche_name": act,
            "slug": slug,
            "category": category,
            "source_act": act,
            "voice_ready": True,
            "placeholders": [
                "business_name",
                "business_hours",
                "services_list",
                "booking_link",
            ],
            "guardrails": SHARED_GUARDRAILS,
            "system_prompt": system_prompt,
        }

        rel_path = f"configs/niches/{slug}.yaml"
        out_file = ROOT_DIR / rel_path
        out_file.write_text(
            yaml.safe_dump(yaml_payload, sort_keys=False, allow_unicode=False, width=100),
            encoding="utf-8",
        )
        index_items.append(
            {
                "niche_name": act,
                "slug": slug,
                "category": category,
                "file_path": rel_path,
            }
        )

    index_items.sort(key=lambda item: (item["category"], item["niche_name"].lower()))
    index_payload = {
        "source": DATASET_URL,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_dataset_rows": len(rows),
        "total_niches": len(index_items),
        "items": index_items,
    }
    INDEX_PATH.write_text(json.dumps(index_payload, indent=2), encoding="utf-8")
    print(f"GENERATED_NICHES={len(index_items)} FROM_TOTAL={len(rows)}")


if __name__ == "__main__":
    main()
