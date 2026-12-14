"""Import real Voice AI prompts from curated GitHub repositories into configs/niches/ and configs/niches_index.json."""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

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

INDUSTRY_TO_CATEGORY = {
    "medspa": "healthcare",
    "medical": "healthcare",
    "dental": "healthcare",
    "healthcare": "healthcare",
    "senior-living": "healthcare",
    "real-estate": "real_estate",
    "mortgage": "real_estate",
    "hvac": "local_services",
    "roofing": "local_services",
    "solar": "local_services",
    "home-services": "local_services",
    "automotive": "local_services",
    "beauty-salon": "local_services",
    "electrical": "local_services",
    "legal-pi": "legal",
    "insurance": "finance_accounting",
    "credit-repair": "finance_accounting",
    "marketing-agency": "sales_marketing",
    "b2b-saas": "sales_marketing",
    "education": "education_training",
    "fitness": "healthcare",
    "restaurant": "travel_hospitality",
    "general": "reception_support",
}


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "TeloxTech-VoiceOS-Importer/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s[:64] or "voice_niche"


def clean_spoken_text(raw: str, max_chars: int = 1100) -> str:
    """Strip markdown headers, bullets, code fences, and emojis for low-latency Kokoro/Groq TTS."""
    # Remove YAML frontmatter if present
    text = re.sub(r"^---\s*\n.*?\n---\s*\n", "", raw, flags=re.DOTALL)
    # Remove fenced code blocks
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    # Remove markdown headings, bold/italic, bullets, links
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*_`~>|]", "", text)
    text = re.sub(r"^\s*[-+•]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Normalize common template placeholders from other tools into TeloxTech placeholders
    text = re.sub(r"\{\{\s*(company_name|business|clinic_name|practice_name|agency_name)\s*\}\}", "{{business_name}}", text, flags=re.IGNORECASE)
    text = re.sub(r"\{\{\s*(hours|office_hours)\s*\}\}", "{{business_hours}}", text, flags=re.IGNORECASE)
    text = re.sub(r"\{\{\s*(calendar_link|booking_url|schedule_link)\s*\}\}", "{{booking_link}}", text, flags=re.IGNORECASE)
    # Strip non-ASCII emojis/symbols while keeping standard punctuation
    text = re.sub(r"[^\x20-\x7E\n]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_chars:
        cut = text[:max_chars]
        last_period = cut.rfind(".")
        if last_period > 400:
            text = cut[: last_period + 1]
        else:
            text = cut.rstrip() + "."
    return text


def build_voice_yaml_payload(
    niche_name: str,
    slug: str,
    category: str,
    source_repo: str,
    source_path: str,
    call_type: str,
    cleaned_body: str,
) -> Dict[str, Any]:
    system_prompt = (
        f"You are the AI voice specialist ({niche_name}) for {{{{business_name}}}}. "
        "Speak warmly in 1 to 2 short sentences per turn with zero markdown, bullet points, or emojis. "
        "State clearly at the start that you are an AI assistant and the call may be recorded. "
        "Our business hours are {{business_hours}} and our services include {{services_list}}. "
        f"Playbook: {cleaned_body} "
        "If asked to stop calling or opt out, acknowledge immediately, record do-not-call, and end the call politely. "
        "Never guess prices or give binding medical or legal advice; offer to book via {{booking_link}} or transfer to a human."
    )
    return {
        "niche_name": niche_name,
        "slug": slug,
        "category": category,
        "source_repo": source_repo,
        "source_path": source_path,
        "call_type": call_type,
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


def import_jbrazy_voice_agent_prompts() -> List[Dict[str, str]]:
    repo = "jbrazy480/voice-agent-prompts"
    catalog_url = f"https://raw.githubusercontent.com/{repo}/main/catalog.json"
    catalog = json.loads(fetch_text(catalog_url))
    added: List[Dict[str, str]] = []
    for item in catalog:
        rel_path = item.get("path", "")
        if not rel_path or not rel_path.endswith(".md"):
            continue
        industry = str(item.get("industry", "general")).lower()
        call_type = str(item.get("call_type", "inbound")).lower()
        goal = str(item.get("goal", "")).strip() or Path(rel_path).stem.replace("-", " ").title()
        raw = fetch_text(f"https://raw.githubusercontent.com/{repo}/main/{rel_path}")
        cleaned = clean_spoken_text(raw, max_chars=950)
        if len(cleaned) < 80:
            continue
        stem_slug = slugify(Path(rel_path).stem)
        slug = f"voice_{stem_slug}"[:64]
        niche_name = f"Voice AI - {goal}"
        category = INDUSTRY_TO_CATEGORY.get(industry, "reception_support")
        payload = build_voice_yaml_payload(
            niche_name=niche_name,
            slug=slug,
            category=category,
            source_repo=repo,
            source_path=rel_path,
            call_type=call_type,
            cleaned_body=cleaned,
        )
        out_path = NICHES_DIR / f"{slug}.yaml"
        out_path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=False), encoding="utf-8")
        added.append(
            {
                "niche_name": niche_name,
                "slug": slug,
                "category": category,
                "file_path": f"configs/niches/{slug}.yaml",
                "source_repo": repo,
            }
        )
    return added


def import_amplify_retell_prompts() -> List[Dict[str, str]]:
    repo = "AmplifyAutomation/retell-prompt-library"
    targets = [
        ("receptionist/electrical-receptionist-inbound-multi-promp.json", "Electrical Receptionist (Inbound)", "local_services", "inbound"),
        ("speed-to-lead/electrical-speed-to-lead-outbound.json", "Electrical Speed-to-Lead (Outbound)", "local_services", "outbound-optin"),
        ("speed-to-lead/generic-speed-to-lead-outbound.json", "Generic Speed-to-Lead (Outbound)", "sales_marketing", "outbound-optin"),
    ]
    added: List[Dict[str, str]] = []
    for rel_path, title, category, call_type in targets:
        data = json.loads(fetch_text(f"https://raw.githubusercontent.com/{repo}/main/{rel_path}"))
        llm = data.get("retellLlmData") or {}
        parts: List[str] = []
        if llm.get("general_prompt"):
            parts.append(str(llm["general_prompt"]))
        for state in llm.get("states") or []:
            if isinstance(state, dict) and state.get("state_prompt"):
                parts.append(f"Stage {state.get('name', '')}: {state['state_prompt']}")
        cleaned = clean_spoken_text("\n".join(parts), max_chars=1100)
        if len(cleaned) < 60:
            continue
        slug = f"retell_{slugify(Path(rel_path).stem)}"[:64]
        niche_name = f"Voice AI - {title}"
        payload = build_voice_yaml_payload(
            niche_name=niche_name,
            slug=slug,
            category=category,
            source_repo=repo,
            source_path=rel_path,
            call_type=call_type,
            cleaned_body=cleaned,
        )
        out_path = NICHES_DIR / f"{slug}.yaml"
        out_path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=False), encoding="utf-8")
        added.append(
            {
                "niche_name": niche_name,
                "slug": slug,
                "category": category,
                "file_path": f"configs/niches/{slug}.yaml",
                "source_repo": repo,
            }
        )
    return added


def import_vapi_examples() -> List[Dict[str, str]]:
    repo = "VapiAI/examples"
    targets = [
        ("assistants/healthcare_scheduling/assistant.json", "Healthcare Clinic Scheduling Receptionist", "healthcare", "inbound"),
        ("assistants/multi_intent_handler/assistant.json", "Multi-Intent Call Router & Receptionist", "reception_support", "inbound"),
        ("assistants/voicemail_detection/assistant.json", "Outbound Voicemail Detection Agent", "sales_marketing", "outbound"),
    ]
    added: List[Dict[str, str]] = []
    for rel_path, title, category, call_type in targets:
        data = json.loads(fetch_text(f"https://raw.githubusercontent.com/{repo}/main/{rel_path}"))
        messages = (data.get("model") or {}).get("messages") or []
        sys_msgs = [str(m.get("content", "")) for m in messages if isinstance(m, dict) and m.get("role") == "system"]
        raw = "\n".join(sys_msgs) or str(data.get("firstMessage", ""))
        cleaned = clean_spoken_text(raw, max_chars=1100)
        if len(cleaned) < 40:
            continue
        slug = f"vapi_{slugify(Path(rel_path).parent.name)}"[:64]
        niche_name = f"Voice AI - {title}"
        payload = build_voice_yaml_payload(
            niche_name=niche_name,
            slug=slug,
            category=category,
            source_repo=repo,
            source_path=rel_path,
            call_type=call_type,
            cleaned_body=cleaned,
        )
        out_path = NICHES_DIR / f"{slug}.yaml"
        out_path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=False), encoding="utf-8")
        added.append(
            {
                "niche_name": niche_name,
                "slug": slug,
                "category": category,
                "file_path": f"configs/niches/{slug}.yaml",
                "source_repo": repo,
            }
        )
    return added


def main() -> None:
    NICHES_DIR.mkdir(parents=True, exist_ok=True)
    index_data = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    existing_items: List[Dict[str, Any]] = index_data.get("items", [])
    by_slug: Dict[str, Dict[str, Any]] = {str(item["slug"]): item for item in existing_items if "slug" in item}

    jbrazy_items = import_jbrazy_voice_agent_prompts()
    amplify_items = import_amplify_retell_prompts()
    vapi_items = import_vapi_examples()

    all_new = jbrazy_items + amplify_items + vapi_items
    for item in all_new:
        by_slug[item["slug"]] = item

    merged_items = sorted(by_slug.values(), key=lambda x: str(x.get("niche_name", "")).lower())
    index_data["sources"] = [
        "https://raw.githubusercontent.com/f/awesome-chatgpt-prompts/main/prompts.csv",
        "https://github.com/jbrazy480/voice-agent-prompts",
        "https://github.com/AmplifyAutomation/retell-prompt-library",
        "https://github.com/VapiAI/examples",
    ]
    index_data["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    index_data["total_niches"] = len(merged_items)
    index_data["items"] = merged_items
    INDEX_PATH.write_text(json.dumps(index_data, indent=2), encoding="utf-8")

    print(f"Imported jbrazy480/voice-agent-prompts: {len(jbrazy_items)}")
    print(f"Imported AmplifyAutomation/retell-prompt-library: {len(amplify_items)}")
    print(f"Imported VapiAI/examples: {len(vapi_items)}")
    print(f"Total newly added/updated: {len(all_new)}")
    print(f"Total niches in index: {len(merged_items)}")


if __name__ == "__main__":
    main()
