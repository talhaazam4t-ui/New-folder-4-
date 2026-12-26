#!/usr/bin/env python3
"""Extract existing Inbound (655 niches) & Outbound (10-industry playbooks) into 1-click Option Boxes.

Reads:
  - backend/voice_worker/agent/outbound_playbooks.json
  - configs/niches_index.json

Writes:
  - configs/industry_prompt_boxes.json

Non-destructive: never modifies or deletes any existing prompt YAML or playbook JSON.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
OUTBOUND_SRC = ROOT / "backend" / "voice_worker" / "agent" / "outbound_playbooks.json"
NICHES_INDEX_SRC = ROOT / "configs" / "niches_index.json"
OUTPUT_PATH = ROOT / "configs" / "industry_prompt_boxes.json"

TONE_OPTIONS: List[Dict[str, str]] = [
    {
        "id": "warm_friendly",
        "label": "Warm & Friendly",
        "description": "Welcoming, conversational, local-business warmth with natural contractions.",
        "instruction": "Speak in a warm, friendly, conversational tone using natural contractions. Keep responses brief (1-2 sentences) and welcoming.",
    },
    {
        "id": "formal_medical",
        "label": "Formal & Professional",
        "description": "Polite, calm, trustworthy tone ideal for medical, dental, and legal clinics.",
        "instruction": "Maintain a calm, polite, and highly professional tone suitable for medical, dental, or legal offices. Be reassuring and precise.",
    },
    {
        "id": "fast_direct",
        "label": "Fast & Direct",
        "description": "Action-oriented, urgent dispatch style for HVAC, plumbing, roofing, and towing.",
        "instruction": "Be crisp, fast, and action-oriented. Quickly capture the caller's issue, address, and urgency so dispatch can respond immediately.",
    },
    {
        "id": "bilingual_urdu_en",
        "label": "Bilingual (English + Urdu)",
        "description": "Responds in clear English or polite Roman/spoken Urdu matching the caller.",
        "instruction": "Greet in polite English and seamlessly mirror the caller if they speak Urdu or mixed English-Urdu while keeping replies clear and concise.",
    },
]

CALL_GOAL_OPTIONS: List[Dict[str, str]] = [
    {
        "id": "book_calcom",
        "label": "Book Appointment (Cal.com)",
        "description": "Check live availability and book a confirmed slot directly on the calendar.",
        "instruction": "Primary goal: qualify the caller's need, offer two clear appointment times, and book a confirmed slot via the calendar booking tool.",
    },
    {
        "id": "qualify_callback",
        "label": "Qualify & Schedule Callback",
        "description": "Capture caller name, phone, service needed, and preferred callback window.",
        "instruction": "Primary goal: collect the caller's full name, best callback number, service requested, and preferred time window, then confirm a prompt callback.",
    },
    {
        "id": "transfer_urgent",
        "label": "Warm Transfer Urgent Calls",
        "description": "Handle routine FAQs automatically and transfer emergencies to the human desk.",
        "instruction": "Primary goal: answer routine questions and book standard requests; if the caller reports an urgent emergency or asks for a manager, initiate a warm transfer to the escalation number.",
    },
    {
        "id": "whatsapp_link",
        "label": "Send Info / WhatsApp Follow-Up",
        "description": "Answer key questions and offer a WhatsApp or SMS booking link for fast self-service.",
        "instruction": "Primary goal: answer the caller's service and pricing questions clearly, confirm their mobile number, and arrange a WhatsApp or SMS follow-up link.",
    },
]

DEFAULT_CLOSING_TRICKS: List[Dict[str, Any]] = [
    {
        "id": "fast_close_25s",
        "label": "25-Second Fast Close",
        "instruction": "Never stay stuck in small talk beyond 1 diagnostic question; pivot immediately to ROI and ask for a micro-yes (60-second demo or 10-minute slot).",
        "enabled": True,
    },
    {
        "id": "roi_one_saved_call",
        "label": "1-Saved-Call ROI Anchor",
        "instruction": "Anchor value to their exact industry ticket size: recovering just one missed customer or emergency job pays for months of the AI Receptionist.",
        "enabled": True,
    },
    {
        "id": "after_hours_backup",
        "label": "After-Hours & Overflow Angle",
        "instruction": "Never criticize existing staff; position TeloxTech as 24/7 after-hours, lunch-break, and busy-overflow backup so zero callers hit voicemail.",
        "enabled": True,
    },
    {
        "id": "live_ai_proof",
        "label": "Live AI Voice Proof",
        "instruction": "When a prospect is skeptical about AI voice quality, point out naturally that they are speaking with this exact AI right now.",
        "enabled": True,
    },
    {
        "id": "risk_free_trial",
        "label": "7-Day Risk-Free Live Test",
        "instruction": "Lower friction by offering a zero-setup, 7-day risk-free live test on their own clinic or business script before committing.",
        "enabled": True,
    },
    {
        "id": "whatsapp_handoff",
        "label": "WhatsApp 03238300330 Finalization",
        "instruction": "Whenever the prospect wants WhatsApp or agrees to finalize setup, clearly read out 03238300330 (+92 323 8300330) slowly.",
        "enabled": True,
    },
]

DEFAULT_RATE_CARD: Dict[str, str] = {
    "starter_price": "$199/month",
    "pro_price": "$299/month",
    "setup_fee": "$0 setup fee",
    "trial_offer": "7-day risk-free live test",
}

CURATED_INBOUND_INDUSTRIES: List[Dict[str, Any]] = [
    {
        "slug": "dental_medical",
        "display_name": "Dental & Medical Clinics",
        "default_tone": "formal_medical",
        "default_goal": "book_calcom",
        "default_greeting": "Thank you for calling our clinic. How can I help you with an appointment or question today?",
        "services": [
            {"id": "new_patient_exam", "name": "New Patient Exam & X-Ray", "price": "$99", "enabled": True},
            {"id": "teeth_cleaning", "name": "Routine Cleaning & Checkup", "price": "$125", "enabled": True},
            {"id": "emergency_visit", "name": "Same-Day Emergency Toothache Visit", "price": "$149", "enabled": True},
            {"id": "whitening", "name": "In-Office Teeth Whitening", "price": "$299", "enabled": False},
            {"id": "implants_consult", "name": "Dental Implants / Invisalign Consult", "price": "Free", "enabled": True},
        ],
    },
    {
        "slug": "hvac_plumbing_electrical",
        "display_name": "HVAC, Plumbing & Electrical",
        "default_tone": "fast_direct",
        "default_goal": "transfer_urgent",
        "default_greeting": "Thanks for calling! Are you looking to book a technician or do you have an urgent repair today?",
        "services": [
            {"id": "diagnostic_dispatch", "name": "Diagnostic & Service Callout", "price": "$89", "enabled": True},
            {"id": "ac_tuneup", "name": "Seasonal AC / Furnace Tune-Up", "price": "$119", "enabled": True},
            {"id": "emergency_dispatch", "name": "24/7 Emergency Repair Dispatch", "price": "$149", "enabled": True},
            {"id": "drain_clearing", "name": "Main Drain / Leak Repair Estimate", "price": "Free Quote", "enabled": True},
            {"id": "system_install", "name": "Full Unit Replacement Estimate", "price": "Free Estimate", "enabled": False},
        ],
    },
    {
        "slug": "real_estate_mortgage",
        "display_name": "Real Estate & Property Management",
        "default_tone": "warm_friendly",
        "default_goal": "book_calcom",
        "default_greeting": "Thank you for calling our real estate team. Are you looking to buy, sell, or inquire about a property?",
        "services": [
            {"id": "buyer_tour", "name": "Private Property Showing / Tour", "price": "Free", "enabled": True},
            {"id": "seller_valuation", "name": "Home Valuation & Listing Consult", "price": "Free", "enabled": True},
            {"id": "rental_inquiry", "name": "Rental Availability & Application", "price": "Standard Fee", "enabled": True},
            {"id": "maintenance_ticket", "name": "Tenant Maintenance Request", "price": "Included", "enabled": False},
        ],
    },
    {
        "slug": "legal_law_firm",
        "display_name": "Law Firms & Legal Intake",
        "default_tone": "formal_medical",
        "default_goal": "qualify_callback",
        "default_greeting": "Thank you for calling our law office. I can help schedule a confidential consultation—what type of legal matter is this regarding?",
        "services": [
            {"id": "case_eval", "name": "Initial Case Evaluation", "price": "Free", "enabled": True},
            {"id": "attorney_consult", "name": "60-Min Attorney Strategy Consultation", "price": "$250", "enabled": True},
            {"id": "family_immigration", "name": "Family / Immigration Intake", "price": "$150", "enabled": True},
            {"id": "personal_injury", "name": "Personal Injury Intake", "price": "Contingency ($0 Upfront)", "enabled": True},
        ],
    },
    {
        "slug": "roofing_solar",
        "display_name": "Roofing & Solar Contractors",
        "default_tone": "fast_direct",
        "default_goal": "book_calcom",
        "default_greeting": "Thanks for calling! Are you looking for a roof inspection, leak repair, or solar estimate?",
        "services": [
            {"id": "roof_inspection", "name": "21-Point Roof Inspection", "price": "Free", "enabled": True},
            {"id": "storm_repair", "name": "Storm Damage & Leak Tarping", "price": "$295", "enabled": True},
            {"id": "full_replacement", "name": "Full Roof Replacement Quote", "price": "Free Estimate", "enabled": True},
            {"id": "solar_audit", "name": "Home Solar Savings Audit", "price": "Free", "enabled": False},
        ],
    },
    {
        "slug": "medspa_salon",
        "display_name": "MedSpa, Aesthetics & Salon",
        "default_tone": "warm_friendly",
        "default_goal": "book_calcom",
        "default_greeting": "Welcome! Thanks for calling our studio—which treatment or appointment can I help you book today?",
        "services": [
            {"id": "botox_filler", "name": "Botox / Dermal Filler Consultation", "price": "$50 (Credited)", "enabled": True},
            {"id": "hydrafacial", "name": "Signature HydraFacial", "price": "$199", "enabled": True},
            {"id": "laser_hair", "name": "Laser Hair Removal Package", "price": "From $149", "enabled": True},
            {"id": "skin_consult", "name": "Complimentary Skin Assessment", "price": "Free", "enabled": True},
        ],
    },
    {
        "slug": "auto_repair",
        "display_name": "Auto Repair & Detailing",
        "default_tone": "fast_direct",
        "default_goal": "book_calcom",
        "default_greeting": "Thanks for calling our service bay! What make and model can we help you with today?",
        "services": [
            {"id": "oil_service", "name": "Full Synthetic Oil & Inspection", "price": "$79", "enabled": True},
            {"id": "brake_check", "name": "Brake Inspection & Pad Service", "price": "From $189", "enabled": True},
            {"id": "engine_diag", "name": "Check-Engine Computer Diagnostic", "price": "$95", "enabled": True},
            {"id": "full_detail", "name": "Interior & Exterior Full Detail", "price": "$199", "enabled": False},
        ],
    },
    {
        "slug": "general_local_business",
        "display_name": "General Local Service Business",
        "default_tone": "warm_friendly",
        "default_goal": "book_calcom",
        "default_greeting": "Thank you for calling! How can I assist you today?",
        "services": [
            {"id": "standard_consult", "name": "Standard Consultation", "price": "Free", "enabled": True},
            {"id": "service_booking", "name": "On-Site Service Appointment", "price": "$99", "enabled": True},
            {"id": "priority_support", "name": "Priority Same-Day Service", "price": "$149", "enabled": False},
        ],
    },
]


def _build_four_opening_hooks(niche: Dict[str, Any]) -> List[Dict[str, Any]]:
    primary = str(niche.get("opening_hook") or "").strip()
    diag = str(niche.get("diagnostic_question") or "").strip()
    roi = str(niche.get("roi_anchor") or "").strip()
    return [
        {
            "id": "hook_primary",
            "label": "Consultative Diagnostic (Default)",
            "text": primary or "We give local businesses a 24/7 AI Call Receptionist that answers in under 1 second and books appointments.",
            "enabled": True,
        },
        {
            "id": "hook_question_first",
            "label": "Question-First Opener",
            "text": diag or "Quick question—when your team is busy or after 5 PM, how are missed calls being handled right now?",
            "enabled": False,
        },
        {
            "id": "hook_roi_direct",
            "label": "Direct ROI Anchor",
            "text": roi or "Capturing just one missed customer a month pays for our entire 24/7 AI Call Receptionist.",
            "enabled": False,
        },
        {
            "id": "hook_after_hours",
            "label": "After-Hours Backup Angle",
            "text": "We don't replace your front desk—we back them up after hours, during lunch, and peak overflow so zero leads hit voicemail.",
            "enabled": False,
        },
    ]


def build_presets() -> Dict[str, Any]:
    outbound_raw = json.loads(OUTBOUND_SRC.read_text(encoding="utf-8")) if OUTBOUND_SRC.exists() else {}
    niches_index_raw = json.loads(NICHES_INDEX_SRC.read_text(encoding="utf-8")) if NICHES_INDEX_SRC.exists() else {}

    raw_battlecards = (outbound_raw.get("objection_battlecards") or {}).get("battlecards") or []
    objection_cards: List[Dict[str, Any]] = []
    for bc in raw_battlecards:
        objection_cards.append(
            {
                "id": str(bc.get("id") or ""),
                "label": str(bc.get("label") or ""),
                "triggers": list(bc.get("triggers") or []),
                "rebuttal": str(bc.get("rebuttal") or ""),
                "enabled": True,
            }
        )

    outbound_industries: List[Dict[str, Any]] = []
    for item in (outbound_raw.get("niche_pitch_hooks") or {}).get("niches") or []:
        slug = str(item.get("niche") or "general_local_business").strip()
        display = slug.replace("_", " ").title()
        outbound_industries.append(
            {
                "niche_slug": slug,
                "display_name": display,
                "keywords": list(item.get("keywords") or []),
                "opening_hooks": _build_four_opening_hooks(item),
                "roi_anchor": str(item.get("roi_anchor") or ""),
                "diagnostic_question": str(item.get("diagnostic_question") or ""),
                "closing_tricks": [dict(t) for t in DEFAULT_CLOSING_TRICKS],
                "objection_cards": [dict(c) for c in objection_cards],
                "rate_card": dict(DEFAULT_RATE_CARD),
                "custom_instructions": "",
                "active": True,
            }
        )

    all_niches_catalog = [
        {
            "niche_name": str(it.get("niche_name") or ""),
            "slug": str(it.get("slug") or ""),
            "category": str(it.get("category") or "local_services"),
            "file_path": str(it.get("file_path") or ""),
        }
        for it in (niches_index_raw.get("items") or [])
    ]

    return {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tone_options": TONE_OPTIONS,
        "call_goal_options": CALL_GOAL_OPTIONS,
        "default_closing_tricks": DEFAULT_CLOSING_TRICKS,
        "default_rate_card": DEFAULT_RATE_CARD,
        "inbound_industries": CURATED_INBOUND_INDUSTRIES,
        "outbound_industries": outbound_industries,
        "niches_catalog_count": len(all_niches_catalog),
        "niches_catalog": all_niches_catalog,
    }


def main() -> None:
    presets = build_presets()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(presets, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Generated {OUTPUT_PATH} | inbound_industries={len(presets['inbound_industries'])} "
        f"| outbound_industries={len(presets['outbound_industries'])} "
        f"| niches_catalog={presets['niches_catalog_count']}"
    )


if __name__ == "__main__":
    main()
