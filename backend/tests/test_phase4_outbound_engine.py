"""Unit tests for Phase 4 TTS normalizer, pre-TTS guardrails, memory windowing & state-machine gating."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from voice_worker.guardrails_and_audio import (  # noqa: E402
    check_safety_breakers,
    generate_comfort_noise_20ms,
    is_backchannel_only,
    is_negative_sentiment_exit,
    sanitize_and_guard_tts,
)
from voice_worker.memory_manager import ThreeLayerMemoryManager  # noqa: E402
from voice_worker.outbound_state_machine import OutboundStateMachine  # noqa: E402
from voice_worker.tts_normalizer import normalize_for_tts  # noqa: E402


def test_tts_normalizer_currency_url_phone_brand() -> None:
    raw = "TeloxTech plans start at $99 or $1,250 at https://teloxtech.stream/demo or call +1-205-609-9466."
    norm = normalize_for_tts(raw)
    assert "Teh-lox-tech" in norm
    assert "ninety nine dollars" in norm
    assert "one thousand two hundred fifty dollars" in norm
    assert "Teh-lox-tech dot stream slash demo" in norm
    assert "two zero five, six zero nine, nine four six six" in norm


def test_pre_tts_guardrail_and_backchannels() -> None:
    assert sanitize_and_guard_tts('{"tool": "secret"}') == "I can help schedule a quick demo or answer any questions about our service."
    assert "**" not in sanitize_and_guard_tts("**Hello** [click](https://x.com) for 50% off!")
    assert "50% off" not in sanitize_and_guard_tts("Get 50% off today!")
    assert is_backchannel_only("uh-huh") is True
    assert is_backchannel_only("mm-hmm") is True
    assert is_backchannel_only("Actually how much does it cost?") is False
    assert is_negative_sentiment_exit("Please stop calling me") is True
    assert len(generate_comfort_noise_20ms(24000, -40.0)) == 24000 * 20 // 1000 * 2
    assert check_safety_breakers(elapsed_sec=361, max_duration_sec=360) == "max_duration_reached"


def test_memory_windowing_and_cached_prompt_order() -> None:
    mm = ThreeLayerMemoryManager(tenant_id="t1", phone="+15125550199", window_turns=6)
    mm.cross_call_summary_3lines = "Spoke on Dec 15: interested in after-hours coverage."
    for i in range(14):
        mm.add_turn("user" if i % 2 == 0 else "assistant", f"Turn message {i}")
    msgs = mm.build_cached_messages("STATIC_SYSTEM_RULES")
    assert msgs[0] == {"role": "system", "content": "STATIC_SYSTEM_RULES"}
    assert "PRIOR CALL MEMORY" in msgs[1]["content"]
    assert len(msgs) == 2 + 6  # static + dynamic + 6-turn sliding window


def test_state_machine_tool_gating_and_short_turn() -> None:
    sm = OutboundStateMachine("OPENER")
    assert sm.is_tool_allowed("check_available_slots") is False
    assert sm.is_tool_allowed("book_demo_appointment") is False
    assert sm.is_tool_allowed("schedule_callback") is True

    sm.transition("BOOK_SLOT")
    assert sm.is_tool_allowed("check_available_slots") is True
    assert sm.is_tool_allowed("book_demo_appointment") is True

    long_reply = "word " * 40 + "First question? Second question?"
    capped = OutboundStateMachine.enforce_short_turn(long_reply, max_words=30)
    assert len(capped.split()) <= 30
    assert capped.count("?") <= 1
