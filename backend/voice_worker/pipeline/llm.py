"""Async streaming LLM adapter for DeepSeek and Groq with voice-native output cleaning."""

import json
import re
from typing import Any, Dict, List, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings


_FAREWELL_PHRASES = {
    "bye",
    "bye bye",
    "byebye",
    "goodbye",
    "good bye",
    "ok bye",
    "okay bye",
    "alright bye",
    "thanks bye",
    "thank you bye",
    "thanks goodbye",
    "thank you goodbye",
    "see you",
    "see you later",
    "talk later",
    "hang up",
    "end call",
    "end the call",
    "cut the call",
    "allah hafiz",
    "khuda hafiz",
}


def is_farewell_utterance(text: str) -> bool:
    """Return True when a short caller utterance is a standalone farewell or hang-up command."""
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return False
    words = cleaned.split()
    if len(words) > 7:
        return False
    if cleaned in _FAREWELL_PHRASES:
        return True
    return any(
        cleaned.endswith(f" {phrase}") or phrase == cleaned
        for phrase in ("bye", "goodbye", "good bye", "hang up", "end call", "end the call", "allah hafiz", "khuda hafiz")
    )


def sanitize_spoken_text(raw: str) -> str:
    """Strip markdown formatting, bullet points, and emojis for crisp voice synthesis."""
    text = re.sub(r"[*_`#>]+", "", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


class VoiceLlmEngine:
    """OpenAI-compatible DeepSeek / Groq chat completion & JSON summarization client."""

    def __init__(self, settings: Optional[VoiceWorkerSettings] = None) -> None:
        self.settings = settings or get_worker_settings()

    def _candidate_targets(
        self,
        provider: Optional[str],
        model_override: Optional[str],
    ) -> List[tuple[str, str, str, str]]:
        explicit_provider = provider.strip().lower() if provider else None
        chosen = explicit_provider or self.settings.llm_provider.strip().lower()
        override_clean = (model_override or "").strip()
        is_deepseek_override = "deepseek" in override_clean.lower()

        groq_keys: List[str] = []
        for raw_k in (self.settings.groq_api_key or "", self.settings.groq_second_api_key or ""):
            cleaned = raw_k.strip()
            if cleaned and cleaned not in groq_keys:
                groq_keys.append(cleaned)
        ds_key = (self.settings.deepseek_api_key or "").strip()

        groq_primary_model = (
            override_clean
            if (override_clean and not is_deepseek_override)
            else self.settings.groq_llm_model
        )
        groq_models = [groq_primary_model]
        for fallback_groq_model in ("qwen/qwen3.8-27b", "openai/gpt-oss-20b"):
            if fallback_groq_model not in groq_models:
                groq_models.append(fallback_groq_model)

        ds_model = override_clean if is_deepseek_override else self.settings.deepseek_model
        targets: List[tuple[str, str, str, str]] = []

        def _append_groq() -> None:
            for gk in groq_keys:
                for gm in groq_models:
                    targets.append(
                        (
                            "groq",
                            "https://api.groq.com/openai/v1/chat/completions",
                            gk,
                            gm,
                        )
                    )

        def _append_deepseek() -> None:
            if ds_key:
                targets.append(
                    (
                        "deepseek",
                        "https://api.deepseek.com/v1/chat/completions",
                        ds_key,
                        ds_model,
                    )
                )

        if explicit_provider == "groq":
            _append_groq()
        elif explicit_provider == "deepseek":
            _append_deepseek()
        elif is_deepseek_override or chosen == "deepseek":
            _append_deepseek()
            _append_groq()
        else:
            _append_groq()
            _append_deepseek()
        return targets

    async def complete(
        self,
        *,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        provider: Optional[str] = None,
        model_override: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 450,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        """Execute a chat completion request against Groq/DeepSeek with automatic key/provider failover."""
        targets = self._candidate_targets(provider, model_override)
        if not targets:
            raise RuntimeError("Missing LLM API key for configured voice worker provider")

        last_exc: Optional[Exception] = None
        data: Dict[str, Any] = {}
        provider_used = ""
        model_used = ""
        async with httpx.AsyncClient(timeout=25.0) as client:
            for target_provider, url, api_key, model_name in targets:
                body: Dict[str, Any] = {
                    "model": model_name,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                if tools:
                    body["tools"] = tools
                    body["tool_choice"] = "auto"
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                try:
                    resp = await client.post(
                        url,
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json=body,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    provider_used = target_provider
                    model_used = model_name
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
        if last_exc is not None:
            raise last_exc
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = sanitize_spoken_text(str(msg.get("content") or "")) if not json_mode else str(msg.get("content") or "")
        return {
            "content": content,
            "tool_calls": msg.get("tool_calls") or [],
            "raw_message": msg,
            "provider_used": provider_used,
            "model_used": model_used,
        }

    async def summarize_call_json(self, transcript_turns: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate structured post-call JSON summary for Voice OS analytics."""
        if not transcript_turns:
            return {
                "ai_summary": "No conversation captured.",
                "caller_intent": "unknown",
                "sentiment": "neutral",
                "appointment_booked": False,
            }
        prompt = (
            "Summarize this phone call strictly as JSON with keys: "
            "ai_summary (string), caller_intent (string), sentiment (positive|neutral|frustrated|negative), "
            "appointment_booked (boolean)."
        )
        try:
            res = await self.complete(
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(transcript_turns)},
                ],
                temperature=0.1,
                max_tokens=220,
                json_mode=True,
            )
            parsed = json.loads(res["content"])
            return {
                "ai_summary": str(parsed.get("ai_summary") or "Completed call."),
                "caller_intent": str(parsed.get("caller_intent") or "general_inquiry"),
                "sentiment": str(parsed.get("sentiment") or "neutral"),
                "appointment_booked": bool(parsed.get("appointment_booked", False)),
            }
        except Exception:
            return {
                "ai_summary": f"Call with {len(transcript_turns)} turns completed.",
                "caller_intent": "general_inquiry",
                "sentiment": "neutral",
                "appointment_booked": False,
            }
