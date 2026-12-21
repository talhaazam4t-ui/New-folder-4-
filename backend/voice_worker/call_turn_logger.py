"""Per-turn Voice AI latency logger & deterministic QA detector (zero mid-call DB writes)."""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("voice_worker.call_turn_logger")

GREETING_RESET_RE = re.compile(
    r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|thanks\s+for\s+calling|thank\s+you\s+for\s+calling)\b",
    re.IGNORECASE,
)


def ns_to_ms(start_ns: int, end_ns: int) -> int:
    """Compute non-negative elapsed milliseconds from two monotonic_ns timestamps."""
    return max(0, int((end_ns - start_ns) // 1_000_000))


def detect_greeting_reset(turn_index: int, agent_text: str) -> bool:
    """Flag mid-call greeting resets on turn_index >= 2."""
    if turn_index < 2:
        return False
    return bool(GREETING_RESET_RE.match(agent_text or ""))


def detect_history_wipe(prev_context_count: Optional[int], curr_context_count: Optional[int]) -> bool:
    """Flag unexpected context_message_count drops between consecutive turns."""
    if prev_context_count is None or curr_context_count is None:
        return False
    return curr_context_count < prev_context_count


def _extract_questions(text: str) -> List[str]:
    parts = re.split(r"(?<=[?!.])\s+", (text or "").strip())
    return [p.strip().lower() for p in parts if "?" in p and len(p.strip()) >= 8]


def detect_repeated_question(prior_agent_texts: List[str], current_agent_text: str, threshold: float = 0.78) -> bool:
    """Detect near-duplicate questions repeated across turns."""
    curr_qs = _extract_questions(current_agent_text)
    if not curr_qs:
        return False
    prior_qs: List[str] = []
    for txt in prior_agent_texts:
        prior_qs.extend(_extract_questions(txt))
    for cq in curr_qs:
        for pq in prior_qs:
            if SequenceMatcher(None, cq, pq).ratio() >= threshold:
                return True
    return False


def estimate_spoken_prefix(generated_text: str, spoken_frames: int, total_expected_frames: int) -> str:
    """Approximate strictly spoken prefix before barge-in interruption."""
    cleaned = (generated_text or "").strip()
    if not cleaned:
        return ""
    if total_expected_frames <= 0 or spoken_frames >= total_expected_frames:
        return cleaned
    if spoken_frames <= 0:
        return ""
    ratio = max(0.0, min(1.0, spoken_frames / float(total_expected_frames)))
    words = cleaned.split()
    keep = max(1, int(round(len(words) * ratio)))
    return " ".join(words[:keep])


@dataclass
class TurnRecord:
    tenant_id: str
    call_id: str
    turn_index: int
    turn_offset_sec: float = 0.0
    user_transcript: str = ""
    agent_generated_text: str = ""
    agent_spoken_text: str = ""
    was_interrupted: bool = False
    vad_eou_ms: Optional[int] = None
    stt_final_ms: Optional[int] = None
    llm_ttft_ms: Optional[int] = None
    tts_ttfb_ms: Optional[int] = None
    total_perceived_latency_ms: Optional[int] = None
    llm_provider_model: Optional[str] = None
    conversation_stage: Optional[str] = None
    context_message_count: Optional[int] = None
    prompt_tokens: Optional[int] = None
    did_reset_topic: bool = False
    repeated_question: bool = False

    def to_supabase_row(self) -> Dict[str, Any]:
        return asdict(self)


class CallTurnLogger:
    """Buffers per-turn metrics in memory during the call and flushes once at call end."""

    def __init__(self, *, tenant_id: str, call_id: str) -> None:
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.call_start_ns: int = time.monotonic_ns()
        self.turns: List[TurnRecord] = []
        self._last_context_count: Optional[int] = None
        self._prior_agent_texts: List[str] = []

    def record_turn(
        self,
        *,
        user_transcript: str,
        agent_generated_text: str,
        agent_spoken_text: Optional[str] = None,
        was_interrupted: bool = False,
        eou_ns: Optional[int] = None,
        stt_done_ns: Optional[int] = None,
        llm_first_token_ns: Optional[int] = None,
        tts_first_frame_ns: Optional[int] = None,
        vad_eou_ms: Optional[int] = None,
        llm_provider_model: Optional[str] = None,
        conversation_stage: Optional[str] = None,
        context_message_count: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
    ) -> TurnRecord:
        idx = len(self.turns)
        now_ns = time.monotonic_ns()
        offset_sec = round(max(0.0, (now_ns - self.call_start_ns) / 1_000_000_000.0), 3)

        stt_ms = ns_to_ms(eou_ns, stt_done_ns) if (eou_ns is not None and stt_done_ns is not None) else None
        llm_ms = ns_to_ms(stt_done_ns, llm_first_token_ns) if (stt_done_ns is not None and llm_first_token_ns is not None) else None
        tts_ms = ns_to_ms(llm_first_token_ns, tts_first_frame_ns) if (llm_first_token_ns is not None and tts_first_frame_ns is not None) else None
        total_ms = ns_to_ms(eou_ns, tts_first_frame_ns) if (eou_ns is not None and tts_first_frame_ns is not None) else None

        spoken = agent_generated_text if agent_spoken_text is None else agent_spoken_text
        reset_flag = detect_greeting_reset(idx, spoken or agent_generated_text) or detect_history_wipe(
            self._last_context_count, context_message_count
        )
        repeat_flag = detect_repeated_question(self._prior_agent_texts, agent_generated_text)

        rec = TurnRecord(
            tenant_id=self.tenant_id,
            call_id=self.call_id,
            turn_index=idx,
            turn_offset_sec=offset_sec,
            user_transcript=user_transcript,
            agent_generated_text=agent_generated_text,
            agent_spoken_text=spoken,
            was_interrupted=was_interrupted,
            vad_eou_ms=vad_eou_ms,
            stt_final_ms=stt_ms,
            llm_ttft_ms=llm_ms,
            tts_ttfb_ms=tts_ms,
            total_perceived_latency_ms=total_ms,
            llm_provider_model=llm_provider_model,
            conversation_stage=conversation_stage,
            context_message_count=context_message_count,
            prompt_tokens=prompt_tokens,
            did_reset_topic=reset_flag,
            repeated_question=repeat_flag,
        )
        self.turns.append(rec)
        if context_message_count is not None:
            self._last_context_count = context_message_count
        if spoken or agent_generated_text:
            self._prior_agent_texts.append(spoken or agent_generated_text)
        return rec

    async def flush_at_call_end(
        self,
        *,
        supabase_url: Optional[str] = None,
        service_role_key: Optional[str] = None,
        qa_base_url: Optional[str] = None,
        internal_secret: Optional[str] = None,
    ) -> bool:
        """Batch-upsert all buffered turns to call_turns and trigger async QA evaluation."""
        if not self.turns or not self.call_id:
            return False

        sb_url = (supabase_url or os.getenv("SUPABASE_URL") or "").rstrip("/")
        sb_key = service_role_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
        if not sb_url or not sb_key:
            logger.debug("Skipping call_turns flush for %s (Supabase env unset)", self.call_id)
            return False

        rows = [t.to_supabase_row() for t in self.turns]
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{sb_url}/rest/v1/call_turns?on_conflict=call_id,turn_index",
                    json=rows,
                    headers={
                        "Authorization": f"Bearer {sb_key}",
                        "apikey": sb_key,
                        "Content-Type": "application/json",
                        "Prefer": "resolution=merge-duplicates,return=minimal",
                    },
                )
                if resp.status_code not in (200, 201, 204):
                    logger.warning("call_turns batch upsert failed (%s): %s", resp.status_code, resp.text[:200])
                    return False

                backend_url = (qa_base_url or os.getenv("BACKEND_API_URL") or "").rstrip("/")
                secret = internal_secret or os.getenv("VOICE_OS_INTERNAL_WEBHOOK_SECRET") or ""
                if backend_url:
                    headers = {"X-VoiceOS-Internal-Secret": secret} if secret else {}
                    await client.post(f"{backend_url}/qa/evaluate/{self.call_id}", headers=headers, timeout=5.0)
            return True
        except Exception as exc:
            logger.warning("call_turns flush error for %s: %s", self.call_id, exc)
            return False
