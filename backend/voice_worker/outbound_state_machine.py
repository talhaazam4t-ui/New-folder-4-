"""8-Stage Outbound Closer State Machine, Short-Turn Cap & Strict Cal.com Tool Gating."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List

OUTBOUND_STAGES: tuple[str, ...] = (
    "OPENER",
    "PERMISSION",
    "DISCOVERY",
    "VALUE_HOOK",
    "OBJECTION_LOOP",
    "BOOK_SLOT",
    "CONFIRM",
    "EXIT",
)

BOOKING_GATED_TOOLS = frozenset({"check_available_slots", "book_demo_appointment"})
BOOKING_ALLOWED_STAGES = frozenset({"BOOK_SLOT", "CONFIRM"})

OBJECTION_PLAYBOOK: Dict[str, Dict[str, str]] = {
    "price": {
        "acknowledge": "Totally fair to watch budget closely.",
        "reframe": "One recovered missed call usually pays for the whole month.",
        "pivot": "Would you like to see a quick ten-minute live demo tomorrow?",
    },
    "have_staff": {
        "acknowledge": "Great that you already have a front desk team.",
        "reframe": "We only back them up after hours and during busy overflow.",
        "pivot": "How many calls hit voicemail after 5 PM each week?",
    },
    "send_info": {
        "acknowledge": "Happy to send a brief overview over.",
        "reframe": "A two-minute live test on your own business is way clearer.",
        "pivot": "Should I send it to your email, and does 10 AM or 2 PM work better to test it?",
    },
}


@dataclass
class StageGuidance:
    stage: str
    instruction: str
    binary_slots: tuple[str, str] = ("10:30 AM tomorrow", "2:30 PM tomorrow")


class OutboundStateMachine:
    """Enforces 8-stage progression, 15-30 word turns, 1 question/turn, and strict Cal.com tool gating."""

    def __init__(self, initial_stage: str = "OPENER") -> None:
        self.stage: str = initial_stage if initial_stage in OUTBOUND_STAGES else "OPENER"
        self.invite_confirmed: bool = False

    def transition(self, next_stage: str) -> str:
        if next_stage not in OUTBOUND_STAGES:
            raise ValueError(f"Unknown outbound stage: {next_stage}")
        self.stage = next_stage
        return self.stage

    def is_tool_allowed(self, tool_name: str) -> bool:
        """Gate Cal.com booking tools strictly to BOOK_SLOT and CONFIRM stages."""
        if tool_name in BOOKING_GATED_TOOLS:
            return self.stage in BOOKING_ALLOWED_STAGES
        return True

    def advance_from_transcript(self, transcript: str) -> str:
        low = (transcript or "").lower()
        if any(k in low for k in ("remove my number", "do not call", "stop calling", "goodbye", "bye")):
            self.stage = "EXIT"
        elif any(k in low for k in ("expensive", "price", "cost", "already have", "send email", "send info", "busy")):
            self.stage = "OBJECTION_LOOP"
        elif any(k in low for k in ("book", "demo", "schedule", "tomorrow", "10", "2 pm", "slot", "yes")):
            self.stage = "CONFIRM" if self.stage == "BOOK_SLOT" else "BOOK_SLOT"
        elif self.stage == "OPENER":
            self.stage = "PERMISSION"
        elif self.stage == "PERMISSION":
            self.stage = "DISCOVERY"
        elif self.stage == "DISCOVERY":
            self.stage = "VALUE_HOOK"
        elif self.stage == "VALUE_HOOK":
            self.stage = "BOOK_SLOT"
        return self.stage

    @staticmethod
    def enforce_short_turn(text: str, max_words: int = 30) -> str:
        """Cap spoken output to <=30 words and at most 1 question per turn."""
        cleaned = re.sub(r"\s+", " ", (text or "").strip())
        if not cleaned:
            return ""
        # Keep at most 1 question mark
        q_idx = cleaned.find("?")
        if q_idx != -1:
            second_q = cleaned.find("?", q_idx + 1)
            if second_q != -1:
                cleaned = cleaned[: q_idx + 1]
        words = cleaned.split()
        if len(words) > max_words:
            clipped = " ".join(words[:max_words]).rstrip(",;:")
            if not clipped.endswith((".", "!", "?")):
                clipped += "."
            return clipped
        return cleaned

    @staticmethod
    def binary_slot_close(slot_a: str = "10:30 AM tomorrow", slot_b: str = "2:30 PM tomorrow") -> str:
        return f"Would {slot_a} or {slot_b} work better for a quick ten-minute demo?"
