"""Pre-TTS output guardrails, backchannel barge-in filter, filler/comfort audio, and safety breakers."""

from __future__ import annotations

import math
import os
import random
import re
import struct
from typing import Any, Dict, Optional

import httpx

BACKCHANNEL_RE = re.compile(
    r"^\s*(uh[- ]?huh|mm[- ]?hmm|mhm|yeah|yep|okay|ok|right|sure|got it|go ahead)[\s.!]*$",
    re.IGNORECASE,
)

SENTIMENT_EXIT_RE = re.compile(
    r"\b(stop calling|don't call|do not call|remove my number|take me off|harassing|leave me alone)\b",
    re.IGNORECASE,
)

UNAPPROVED_DISCOUNT_RE = re.compile(r"\b(\d{2,3}\s*%\s*off|free forever|90%\s*discount)\b", re.IGNORECASE)


def is_backchannel_only(transcript: str) -> bool:
    """Ignore short listener backchannels ('uh-huh', 'mm-hmm', 'right') as barge-in interruptions."""
    return bool(BACKCHANNEL_RE.match(transcript or ""))


def is_negative_sentiment_exit(transcript: str) -> bool:
    return bool(SENTIMENT_EXIT_RE.search(transcript or ""))


def sanitize_and_guard_tts(
    text: str,
    *,
    allowed_fact_sheet: Optional[Dict[str, Any]] = None,
) -> str:
    """Block markdown/JSON leaks, unapproved discounts, and internal narration before TTS."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    # Strip DeepSeek DSML tool-call tag leaks before TTS
    cleaned = re.sub(r"<\s*[|｜]+DSML[|｜]+.*$", "", cleaned, flags=re.DOTALL).strip()
    if not cleaned:
        return ""
    # Block raw JSON / code fence / markdown artifacts
    if cleaned.startswith("{") or "```" in cleaned:
        return "I can help schedule a quick demo or answer any questions about our service."
    cleaned = re.sub(r"[*#`>_]", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    # Strip unapproved discount claims unless explicitly listed in allowed_fact_sheet
    allow_discounts = bool((allowed_fact_sheet or {}).get("allow_discounts", False))
    if not allow_discounts and UNAPPROVED_DISCOUNT_RE.search(cleaned):
        cleaned = UNAPPROVED_DISCOUNT_RE.sub("our standard Starter plan", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def generate_comfort_noise_20ms(sample_rate: int = 24000, level_db: float = -40.0) -> bytes:
    """Generate subtle 20ms PCM-16 comfort noise (-35 to -45 dB) without audioop."""
    samples = int(sample_rate * 0.02)
    amp = int(32767 * (10.0 ** (max(-45.0, min(-35.0, level_db)) / 20.0)))
    vals = [random.randint(-amp, amp) for _ in range(samples)]
    return struct.pack(f"<{samples}h", *vals)


def generate_filler_tone_pcm(duration_ms: int = 240, sample_rate: int = 24000) -> bytes:
    """Generate soft pre-cached PCM-16 cue for >400ms tool calls (no audioop)."""
    samples = int(sample_rate * (duration_ms / 1000.0))
    vals = [int(600 * math.sin(2 * math.pi * 440 * i / sample_rate) * (1.0 - i / samples)) for i in range(samples)]
    return struct.pack(f"<{samples}h", *vals)


def check_safety_breakers(
    *,
    elapsed_sec: float,
    max_duration_sec: int = 360,
    daily_spend_usd: float = 0.0,
    daily_spend_cap_usd: float = 15.0,
) -> Optional[str]:
    if elapsed_sec >= max_duration_sec:
        return "max_duration_reached"
    if daily_spend_cap_usd > 0 and daily_spend_usd >= daily_spend_cap_usd:
        return "daily_spend_cap_reached"
    return None


async def send_telegram_warm_transfer_alert(summary_3lines: str, *, dry_run: Optional[bool] = None) -> bool:
    is_dry = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes") if dry_run is None else dry_run
    if is_dry:
        return False
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return False
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": summary_3lines[:1000]},
        )
        return resp.status_code == 200
