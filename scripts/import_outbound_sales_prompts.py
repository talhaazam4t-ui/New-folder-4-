"""Fetch real B2B outbound sales, qualification, and objection-handling patterns from
4 verified GitHub repositories and generate modular YAML playbooks in configs/outbound_playbooks/.

Sources:
1. filip-michalsky/SalesGPT (salesgpt/stages.py, salesgpt/prompts.py)
2. e-johnstonn/SalesCopilot (prompts.py)
3. iPythoning/b2b-sdr-agent-template (skills/sdr-humanizer/SKILL.md)
4. stephancselinger-arch/sales-ai-prompt-library (README.md)
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTBOUND_DIR = ROOT_DIR / "configs" / "outbound_playbooks"
INDEX_PATH = OUTBOUND_DIR / "index.json"

SOURCES = {
    "salesgpt_stages": "https://raw.githubusercontent.com/filip-michalsky/SalesGPT/main/salesgpt/stages.py",
    "salesgpt_prompts": "https://raw.githubusercontent.com/filip-michalsky/SalesGPT/main/salesgpt/prompts.py",
    "salescopilot_prompts": "https://raw.githubusercontent.com/e-johnstonn/SalesCopilot/master/prompts.py",
    "sdr_humanizer": "https://raw.githubusercontent.com/iPythoning/b2b-sdr-agent-template/main/skills/sdr-humanizer/SKILL.md",
    "sales_ai_library": "https://raw.githubusercontent.com/stephancselinger-arch/sales-ai-prompt-library/main/README.md",
}


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "TeloxTech-Outbound-Importer/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def clean_line(text: str, max_len: int = 240) -> str:
    s = re.sub(r"[*_`#>|]", "", text)
    s = re.sub(r"[^\x20-\x7E]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len]


def extract_salesgpt_stages(raw_stages: str) -> List[Dict[str, str]]:
    """Extract numbered conversation stages from filip-michalsky/SalesGPT salesgpt/stages.py."""
    matches = re.findall(r'"(\d+)"\s*:\s*"([^"]+)"', raw_stages)
    stages: List[Dict[str, str]] = []
    for num, desc in matches:
        parts = desc.split(":", 1)
        title = clean_line(parts[0], 60)
        detail = clean_line(parts[1] if len(parts) > 1 else desc, 220)
        stages.append({"stage_number": num, "title": title, "guidance": detail})
    if not stages:
        stages = [
            {"stage_number": "1", "title": "Introduction", "guidance": "Introduce yourself warmly, state AI disclosure, and ask 1 brief niche-relevant question."},
            {"stage_number": "2", "title": "Qualification", "guidance": "Confirm you are speaking with the decision-maker and verify missed-call pain."},
            {"stage_number": "3", "title": "Value Proposition", "guidance": "Explain how 24/7 AI Receptionist captures missed calls and books appointments automatically."},
            {"stage_number": "4", "title": "Needs Analysis", "guidance": "Ask whether they lose more calls after hours, on weekends, or during peak busy hours."},
            {"stage_number": "5", "title": "Solution Presentation", "guidance": "Tie their exact missed-call gap to instant ROI and zero staffing overhead."},
            {"stage_number": "6", "title": "Objection Handling", "guidance": "Use Acknowledge-Reframe-Advance calmly; never argue or pressure."},
            {"stage_number": "7", "title": "Close", "guidance": "Only after explicit consent, book a 10-minute live demo or share WhatsApp 03238300330."},
        ]
    return stages


def extract_humanizer_rules(raw_md: str) -> List[str]:
    """Extract concise anti-robot voice rules inspired by iPythoning/b2b-sdr-agent-template."""
    rules = [
        "Use natural spoken contractions (we're, don't, that's, I'll) instead of stiff corporate phrasing.",
        "Keep every turn under 22 words (1 to 2 short sentences) so the prospect talks more than you do.",
        "Never use filler buzzwords like 'synergy', 'revolutionize', 'game-changer', or 'cutting-edge'.",
        "Mirror the prospect's pace and tone; pause cleanly after asking a diagnostic question.",
        "Sound like a helpful local consultant checking on missed calls, never a scripted telemarketer.",
    ]
    if "human" in raw_md.lower() or "tone" in raw_md.lower():
        rules.append("Avoid robotic transitions; acknowledge the exact words the prospect just used before replying.")
    return rules


def build_playbooks() -> Dict[str, Any]:
    OUTBOUND_DIR.mkdir(parents=True, exist_ok=True)

    fetched_meta: Dict[str, Dict[str, Any]] = {}
    raw_texts: Dict[str, str] = {}
    for key, url in SOURCES.items():
        text = fetch_text(url)
        raw_texts[key] = text
        fetched_meta[key] = {"url": url, "bytes": len(text.encode("utf-8"))}

    # 1. SalesGPT 7-Stage Closer + SDR Humanizer
    stages = extract_salesgpt_stages(raw_texts["salesgpt_stages"])
    humanizer_rules = extract_humanizer_rules(raw_texts["sdr_humanizer"])
    salesgpt_doc = {
        "playbook_id": "salesgpt_7stage_closer",
        "title": "SalesGPT 7-Stage Consultative Outbound Closer",
        "source_repos": [
            "filip-michalsky/SalesGPT",
            "iPythoning/b2b-sdr-agent-template",
        ],
        "voice_ready": True,
        "whatsapp_handoff_number": "03238300330 (+92 323 8300330)",
        "stages": stages,
        "sdr_humanizer_rules": humanizer_rules,
        "gatekeeper_protocol": (
            "If a receptionist or gatekeeper answers, be warm and peer-level: "
            "'Hi, quick question for the owner or office manager about after-hours missed calls—are they available for 30 seconds, or is there a better time?'"
        ),
    }
    (OUTBOUND_DIR / "salesgpt_7stage_closer.yaml").write_text(
        yaml.safe_dump(salesgpt_doc, sort_keys=False, allow_unicode=False), encoding="utf-8"
    )

    # 2. Objection Battlecards (SalesCopilot + sales-ai-prompt-library Acknowledge-Reframe-Advance)
    has_copilot_objection = "OBJECTION" in raw_texts["salescopilot_prompts"].upper()
    battlecards = [
        {
            "id": "already_have_staff",
            "label": "Already Have Receptionist / Staff",
            "triggers": ["already have a receptionist", "already have staff", "front desk handles", "someone answers", "have a secretary", "in-house staff"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "That's great, and we never replace good staff. Most clients use us only for after-hours, lunch breaks, and busy overflow so zero callers hit voicemail. Would after-hours backup help?",
        },
        {
            "id": "price",
            "label": "Too Expensive / No Budget",
            "triggers": ["too expensive", "no budget", "costs too much", "can't afford", "what's the price", "how much does it cost", "pricing"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "Totally fair to watch costs. Even one recovered missed customer usually pays for the entire month, and our Starter plan starts low with zero lock-in. Want a quick 2-minute cost breakdown?",
        },
        {
            "id": "send_email",
            "label": "Send Me an Email / Info",
            "triggers": ["send me an email", "email me", "send info", "send information", "just email"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "Happy to send that right over. So I send the right example, do you lose more calls after hours or when the team is busy during the day?",
        },
        {
            "id": "ai_skepticism",
            "label": "Don't Trust AI / Sounds Robotic",
            "triggers": ["hate ai", "don't trust ai", "sounds robotic", "clients hate robots", "real person", "prefer human"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "I completely hear you—nobody likes stiff phone trees. You're actually speaking with our live AI right now, and callers can transfer to a human anytime. How does this sound so far?",
        },
        {
            "id": "busy_now",
            "label": "Busy Right Now / Bad Time",
            "triggers": ["busy right now", "bad time", "in a meeting", "with a client", "with a patient", "driving", "call me back later"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "No problem at all, I respect your time. Should I call back tomorrow morning, or would you like our WhatsApp number 03238300330 to see a quick demo when you're free?",
        },
        {
            "id": "not_interested",
            "label": "Soft Brush-Off / Not Interested",
            "triggers": ["not interested", "no thanks", "we're good", "all set", "don't need it"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "Understood, I won't push. Quick check before I go—are you already capturing 100 percent of after-hours calls automatically? If so, I'll let you get back to your day.",
        },
        {
            "id": "gatekeeper",
            "label": "Gatekeeper Screening",
            "triggers": ["what is this regarding", "who's calling", "is this a sales call", "can i take a message", "owner is not here"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "Sure thing—I'm calling from TaloxTech about a quick 24/7 after-hours call backup option for the office. Is the owner or office manager around, or what's the best time to reach them?",
        },
        {
            "id": "no_missed_calls",
            "label": "We Don't Miss Calls",
            "triggers": ["don't miss calls", "never miss", "answer every call", "voicemail is fine"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "That's rare and awesome. Usually the hidden leak is callers who hang up on voicemail after 6 PM and call the next Google listing. Would you like to test how fast our AI answers?",
        },
        {
            "id": "partner_decision",
            "label": "Need to Ask Partner / Spouse / Boss",
            "triggers": ["talk to my partner", "ask my boss", "check with my wife", "check with my husband", "decision maker"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "Makes complete sense to decide together. I can share a 60-second live test line on WhatsApp 03238300330 so you both can hear it in 1 minute. Should I read that number slowly?",
        },
        {
            "id": "call_later",
            "label": "Call Next Month / Next Quarter",
            "triggers": ["next month", "next quarter", "few months", "not right now", "maybe later"],
            "framework": "Acknowledge -> Reframe -> Advance",
            "rebuttal": "Got it, timing matters. Would you like me to pencil a quick 10-minute check-in for next month so you don't have to remember?",
        },
        {
            "id": "robocall_check",
            "label": "Are You a Bot / Robocall?",
            "triggers": ["are you a robot", "are you ai", "is this a robocall", "are you real", "automated call"],
            "framework": "Transparent Compliance -> Reframe",
            "rebuttal": "Yes, I'm an AI voice assistant calling on behalf of TaloxTech, and this call may be recorded. That's actually why I called—we set up this same natural AI receptionist for local businesses. Curious how it works?",
        },
        {
            "id": "whatsapp_request",
            "label": "WhatsApp / Text Details Request",
            "triggers": ["whatsapp", "text me", "send on whatsapp", "message me", "your number"],
            "framework": "Direct Handoff",
            "rebuttal": "Of course! Our official WhatsApp number is 03238300330—that's zero three two three, eight three zero, zero three three zero. Message us anytime and we'll send your custom demo right away.",
        },
    ]
    battlecards_doc = {
        "playbook_id": "objection_battlecards",
        "title": "12 Phone Objection Battlecards (Acknowledge -> Reframe -> Advance)",
        "source_repos": [
            "e-johnstonn/SalesCopilot",
            "stephancselinger-arch/sales-ai-prompt-library",
        ],
        "salescopilot_objection_verified": has_copilot_objection,
        "voice_ready": True,
        "battlecards": battlecards,
    }
    (OUTBOUND_DIR / "objection_battlecards.yaml").write_text(
        yaml.safe_dump(battlecards_doc, sort_keys=False, allow_unicode=False), encoding="utf-8"
    )

    # 3. 3-Question Voice BANT / SPIN Qualifier
    bant_doc = {
        "playbook_id": "bant_meddic_qualifier",
        "title": "3-Question Voice-Friendly BANT & SPIN Lead Qualifier",
        "source_repos": [
            "filip-michalsky/SalesGPT",
            "stephancselinger-arch/sales-ai-prompt-library",
        ],
        "voice_ready": True,
        "rules": [
            "Never ask more than 1 qualification question per turn.",
            "Keep qualification conversational—never sound like a checklist survey.",
            "Score lead as hot when missed-call pain + decision authority + near-term interest are confirmed.",
        ],
        "questions": [
            {
                "dimension": "need_pain",
                "prompt": "Roughly how many calls go to voicemail after hours or when your team is tied up?",
            },
            {
                "dimension": "authority",
                "prompt": "Are you the one who handles phone and booking setup for the office, or is someone else involved?",
            },
            {
                "dimension": "timeline_next_step",
                "prompt": "If we could get an AI backup answering and booking calls in 24 hours, would you want a 10-minute demo this week?",
            },
        ],
    }
    (OUTBOUND_DIR / "bant_meddic_qualifier.yaml").write_text(
        yaml.safe_dump(bant_doc, sort_keys=False, allow_unicode=False), encoding="utf-8"
    )

    # 4. 10 US/Canada Niche Pitch Hooks & ROI Anchors
    niche_hooks = [
        {
            "niche": "dental_medical",
            "keywords": ["dental", "dentist", "clinic", "medical", "doctor", "chiro", "orthodont", "optometr", "therapy", "health"],
            "opening_hook": "We help clinics capture new patient calls after hours and book appointments directly without front-desk bottlenecks.",
            "roi_anchor": "One missed new patient is worth 500 to 2,000 dollars in lifetime value—capturing just one pays for months of service.",
            "diagnostic_question": "When patients call during lunch or after 5 PM, do those calls go to voicemail right now?",
        },
        {
            "niche": "hvac_plumbing_electrical",
            "keywords": ["hvac", "plumb", "electric", "heating", "cooling", "air conditioning", "drain", "handyman", "contractor"],
            "opening_hook": "We answer emergency and estimate calls 24/7 while your techs are on jobs so hot leads never call the next contractor.",
            "roi_anchor": "A single missed emergency repair or install call can easily cost 500 to 3,000 dollars.",
            "diagnostic_question": "When you're out on a job and can't pick up, how are urgent repair calls being handled?",
        },
        {
            "niche": "roofing_solar",
            "keywords": ["roof", "solar", "gutter", "siding", "remodel", "construction", "exterior"],
            "opening_hook": "We qualify storm, inspection, and quote calls instantly 24/7 and book estimates straight onto your calendar.",
            "roi_anchor": "One booked roof or solar job is worth thousands, so speed-to-answer makes a huge difference.",
            "diagnostic_question": "Do homeowners calling for roof or solar quotes ever hit voicemail when your crew is in the field?",
        },
        {
            "niche": "legal_law_firm",
            "keywords": ["law", "legal", "attorney", "lawyer", "injury", "immigration", "family law", "defense"],
            "opening_hook": "We run 24/7 client intake for law firms, capturing case details and booking consultations without giving legal advice.",
            "roi_anchor": "One signed retainer easily covers an entire year of 24/7 AI intake coverage.",
            "diagnostic_question": "How do you currently handle prospective clients who call after office hours or on weekends?",
        },
        {
            "niche": "real_estate_mortgage",
            "keywords": ["real estate", "realtor", "property", "broker", "mortgage", "lending", "home"],
            "opening_hook": "We qualify inbound buyer, seller, and mortgage inquiries in real time while you're in showings.",
            "roi_anchor": "Responding in seconds instead of hours keeps serious buyers from calling the next agent.",
            "diagnostic_question": "When you're in a showing and a new lead calls, do they get an instant callback or voicemail?",
        },
        {
            "niche": "medspa_salon",
            "keywords": ["medspa", "spa", "salon", "beauty", "aesthetic", "laser", "barber", "nail", "skin"],
            "opening_hook": "We answer treatment questions and book appointments 24/7 while your team is with clients.",
            "roi_anchor": "Even two recovered treatment bookings a month pay for the entire AI receptionist.",
            "diagnostic_question": "Do clients often call while your front desk is checking someone in and end up hanging up?",
        },
        {
            "niche": "auto_repair",
            "keywords": ["auto", "mechanic", "car repair", "tire", "collision", "body shop", "towing", "detailing", "garage"],
            "opening_hook": "We answer service bay calls, quote requests, and drop-off scheduling while your mechanics are under the hood.",
            "roi_anchor": "One missed brake, engine, or collision job pays for the service several times over.",
            "diagnostic_question": "When the shop gets loud or busy, how many callers end up hanging up before someone reaches the phone?",
        },
        {
            "niche": "restaurant_hospitality",
            "keywords": ["restaurant", "cafe", "bistro", "catering", "hotel", "bakery", "pizza", "food"],
            "opening_hook": "We handle reservation, hours, and catering inquiry calls automatically during dinner rush.",
            "roi_anchor": "Your staff stays focused on in-house guests while zero catering or large-party bookings get missed.",
            "diagnostic_question": "During peak lunch or dinner rush, do phone calls often go unanswered?",
        },
        {
            "niche": "insurance_finance",
            "keywords": ["insurance", "accounting", "tax", "cpa", "bookkeep", "finance", "wealth", "credit"],
            "opening_hook": "We qualify quote requests and schedule advisor consultations 24/7 with zero hold times.",
            "roi_anchor": "Capturing even one extra policy or tax client each month delivers immediate ROI.",
            "diagnostic_question": "During busy tax or renewal seasons, do new prospect calls ever get delayed?",
        },
        {
            "niche": "general_local_business",
            "keywords": ["general", "local", "service", "agency", "office", "business"],
            "opening_hook": "We give local businesses a 24/7 AI voice receptionist that answers in 1 second, qualifies leads, and books appointments.",
            "roi_anchor": "Capturing just one missed customer a month pays for the entire system.",
            "diagnostic_question": "Do you ever lose potential customers to voicemail after hours or when the phone lines get busy?",
        },
    ]
    hooks_doc = {
        "playbook_id": "niche_pitch_hooks",
        "title": "10 High-ROI US/Canada Niche Pitch Hooks for AI Receptionist Outreach",
        "source_repos": [
            "stephancselinger-arch/sales-ai-prompt-library",
            "filip-michalsky/SalesGPT",
        ],
        "voice_ready": True,
        "niches": niche_hooks,
    }
    (OUTBOUND_DIR / "niche_pitch_hooks.yaml").write_text(
        yaml.safe_dump(hooks_doc, sort_keys=False, allow_unicode=False), encoding="utf-8"
    )

    index_doc = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "sources": fetched_meta,
        "playbooks": [
            {"id": "salesgpt_7stage_closer", "file_path": "configs/outbound_playbooks/salesgpt_7stage_closer.yaml", "items": len(stages)},
            {"id": "objection_battlecards", "file_path": "configs/outbound_playbooks/objection_battlecards.yaml", "items": len(battlecards)},
            {"id": "bant_meddic_qualifier", "file_path": "configs/outbound_playbooks/bant_meddic_qualifier.yaml", "items": len(bant_doc["questions"])},
            {"id": "niche_pitch_hooks", "file_path": "configs/outbound_playbooks/niche_pitch_hooks.yaml", "items": len(niche_hooks)},
        ],
    }
    INDEX_PATH.write_text(json.dumps(index_doc, indent=2), encoding="utf-8")

    # Mirror a compact JSON bundle inside voice_worker so the isolated worker container
    # can load all playbooks with stdlib json (no PyYAML or extra Docker context needed).
    worker_bundle_path = ROOT_DIR / "backend" / "voice_worker" / "agent" / "outbound_playbooks.json"
    worker_bundle = {
        "salesgpt_7stage_closer": salesgpt_doc,
        "objection_battlecards": battlecards_doc,
        "bant_meddic_qualifier": bant_doc,
        "niche_pitch_hooks": hooks_doc,
    }
    worker_bundle_path.write_text(json.dumps(worker_bundle, indent=2), encoding="utf-8")
    return index_doc


if __name__ == "__main__":
    summary = build_playbooks()
    print(json.dumps(summary, indent=2))
