"""Unit tests for 1-Click Modular Prompt Compiler (Inbound + Outbound) & Live Worker Override."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.voice_os.services.prompt_compiler import (
    ClosingTrickOption,
    CustomRuleItem,
    InboundPromptBlocks,
    ObjectionCardOption,
    OpeningHookOption,
    OutboundPlaybookBoxes,
    RateCardBox,
    ServiceBoxItem,
    compile_inbound_prompt,
    compile_outbound_playbook,
)
from voice_worker.agent.lead_outreach_agent import build_lead_outreach_prompt


def test_inbound_compiler_toggles_services_prices_and_rules():
    blocks = InboundPromptBlocks(
        industry_slug="dental_medical",
        tone_id="formal_medical",
        call_goal_id="book_calcom",
        quote_prices_on_call=True,
        custom_greeting="Welcome to Smile Care Dental!",
        business_hours="Mon-Fri 9 AM - 6 PM",
        services=[
            ServiceBoxItem(id="exam", name="New Patient Exam", price="$99", enabled=True),
            ServiceBoxItem(id="whitening", name="Teeth Whitening", price="$299", enabled=False),
            ServiceBoxItem(id="custom1", name="Emergency Root Canal", price="$450", enabled=True, custom=True),
        ],
        custom_rules=[
            CustomRuleItem(id="r1", text="Always ask if the patient has dental insurance.", enabled=True),
            CustomRuleItem(id="r2", text="Offer 50% discount.", enabled=False),
        ],
    )
    prompt = compile_inbound_prompt(blocks, business_name="Smile Care Dental")
    assert "Smile Care Dental" in prompt
    assert "Formal & Professional" in prompt
    assert "Book Appointment (Cal.com)" in prompt
    assert "- New Patient Exam: $99" in prompt
    assert "- Emergency Root Canal: $450" in prompt
    assert "Teeth Whitening" not in prompt
    assert "Always ask if the patient has dental insurance." in prompt
    assert "Offer 50% discount." not in prompt


def test_inbound_compiler_hides_prices_when_quote_disabled():
    blocks = InboundPromptBlocks(
        industry_slug="hvac_plumbing_electrical",
        quote_prices_on_call=False,
        services=[
            ServiceBoxItem(id="diag", name="AC Diagnostic", price="$89", enabled=True),
        ],
    )
    prompt = compile_inbound_prompt(blocks, business_name="Cool Air HVAC")
    assert "- AC Diagnostic" in prompt
    assert "$89" not in prompt
    assert "Do not quote exact prices over the phone" in prompt


def test_outbound_compiler_and_live_worker_override():
    boxes = OutboundPlaybookBoxes(
        niche_slug="dental_medical",
        display_name="Dental & Medical Clinics",
        keywords=["dental", "dentist"],
        opening_hooks=[
            OpeningHookOption(id="h1", label="Hook 1", text="Old hook text", enabled=False),
            OpeningHookOption(id="h2", label="Hook 2", text="Quick question about missed patient calls after 5 PM.", enabled=True),
        ],
        roi_anchor="1 saved new patient = $1,500",
        diagnostic_question="Do evening patient calls go to voicemail?",
        closing_tricks=[
            ClosingTrickOption(id="t1", label="25s Fast Close", instruction="Pivot after 1 answer.", enabled=True),
            ClosingTrickOption(id="t2", label="Disabled Trick", instruction="Never include this text.", enabled=False),
        ],
        objection_cards=[
            ObjectionCardOption(id="o1", label="Too Expensive", triggers=["expensive"], rebuttal="One patient covers the whole year.", enabled=True),
            ObjectionCardOption(id="o2", label="Disabled Obj", triggers=["busy"], rebuttal="Excluded rebuttal.", enabled=False),
        ],
        rate_card=RateCardBox(starter_price="$249/month", pro_price="$399/month", setup_fee="$0 setup", trial_offer="14-day test"),
        custom_instructions="Mention our HIPAA-friendly call summary.",
    )
    compiled = compile_outbound_playbook(boxes)
    assert compiled["opening_hook"] == "Quick question about missed patient calls after 5 PM."
    assert len(compiled["closing_tricks"]) == 1
    assert compiled["closing_tricks"][0]["label"] == "25s Fast Close"
    assert len(compiled["objection_cards"]) == 1
    assert "Never include this text." not in compiled["compiled_preview"]
    assert "Excluded rebuttal." not in compiled["compiled_preview"]

    live_prompt = build_lead_outreach_prompt(
        {
            "business_name": "TeloxTech",
            "lead_business_name": "City Park Dental",
            "lead_category": "Dentist",
            "lead_city": "Charlotte",
            "outbound_playbook_override": compiled,
        }
    )
    assert "$249/month" in live_prompt
    assert "$399/month" in live_prompt
    assert "Quick question about missed patient calls after 5 PM." in live_prompt
    assert "Pivot after 1 answer." in live_prompt
    assert "One patient covers the whole year." in live_prompt
    assert "Mention our HIPAA-friendly call summary." in live_prompt
    assert "Never include this text." not in live_prompt


def test_outbound_worker_falls_back_cleanly_without_override():
    prompt = build_lead_outreach_prompt(
        {
            "business_name": "TeloxTech",
            "lead_business_name": "Austin Air",
            "lead_category": "HVAC contractor",
            "lead_city": "Austin",
        }
    )
    assert "hvac_plumbing_electrical" in prompt
    assert "$199/month" in prompt
