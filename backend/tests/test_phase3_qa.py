"""Unit tests for Phase 3 CallTurnLogger, deterministic QA detectors, and Judge JSON schema."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.voice_os.routers.qa import JudgeEvaluationResult, parse_judge_json  # noqa: E402
from voice_worker.call_turn_logger import (  # noqa: E402
    CallTurnLogger,
    detect_greeting_reset,
    detect_history_wipe,
    detect_repeated_question,
    estimate_spoken_prefix,
    ns_to_ms,
)


def test_monotonic_latency_math() -> None:
    assert ns_to_ms(1_000_000_000, 1_450_000_000) == 450
    assert ns_to_ms(2_000_000_000, 1_900_000_000) == 0

    tlog = CallTurnLogger(tenant_id="t1", call_id="c1")
    rec = tlog.record_turn(
        user_transcript="What are your hours?",
        agent_generated_text="We are open 9 to 5 Monday through Friday.",
        agent_spoken_text="We are open 9 to 5",
        was_interrupted=True,
        eou_ns=1_000_000_000,
        stt_done_ns=1_220_000_000,
        llm_first_token_ns=1_520_000_000,
        tts_first_frame_ns=1_700_000_000,
        context_message_count=4,
    )
    assert rec.stt_final_ms == 220
    assert rec.llm_ttft_ms == 300
    assert rec.tts_ttfb_ms == 180
    assert rec.total_perceived_latency_ms == 700
    assert rec.was_interrupted is True
    assert rec.agent_spoken_text == "We are open 9 to 5"


def test_greeting_reset_history_wipe_and_repeat_detectors() -> None:
    assert detect_greeting_reset(0, "Hello! Thanks for calling.") is False
    assert detect_greeting_reset(2, "Hello! Thanks for calling Apex HVAC.") is True
    assert detect_greeting_reset(3, "Sure, I can book Tuesday at 2 PM.") is False

    assert detect_history_wipe(6, 2) is True
    assert detect_history_wipe(4, 6) is False

    prior = ["Got it. What is the best email address to send the demo link?"]
    assert detect_repeated_question(prior, "What is the best email address to send the demo link?") is True
    assert detect_repeated_question(prior, "Would 2 PM or 4 PM tomorrow work better?") is False

    assert estimate_spoken_prefix("one two three four five six", 3, 6) == "one two three"


def test_judge_json_schema_validation() -> None:
    valid_raw = """```json
    {
      "overall_context_score": 4,
      "history_failure_summary": "",
      "turns": [
        {
          "turn_index": 0,
          "context_score": 5,
          "did_reset_topic": false,
          "repeated_question": false,
          "ignored_previous_fact": false,
          "eval_reason": "Retained caller name and pain point."
        }
      ]
    }
    ```"""
    parsed = parse_judge_json(valid_raw)
    assert isinstance(parsed, JudgeEvaluationResult)
    assert parsed.overall_context_score == 4
    assert parsed.turns[0].context_score == 5

    with pytest.raises(ValidationError):
        parse_judge_json('{"overall_context_score": 9, "turns": []}')
