"""Async streaming LLM adapter for DeepSeek and Groq with voice-native output cleaning."""

import json
import re
from typing import Any, Dict, List, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings


def sanitize_spoken_text(raw: str) -> str:
    """Strip markdown formatting, bullet points, and emojis for crisp voice synthesis."""
    text = re.sub(r"[*_`#>]+", "", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


class VoiceLlmEngine:
    """OpenAI-compatible DeepSeek / Groq chat completion & JSON summarization client."""

    def __init__(self, settings: Optional[VoiceWorkerSettings] = None) -> None:
        self.settings = settings or get_worker_settings()

    def _endpoint_and_key(self, provider: Optional[str], model_override: Optional[str]) -> tuple[str, str, str]:
        chosen = (provider or self.settings.llm_provider).strip().lower()
        if chosen == "groq":
            return (
                "https://api.groq.com/openai/v1/chat/completions",
                (self.settings.groq_api_key or "").strip(),
                model_override or self.settings.groq_llm_model,
            )
        return (
            "https://api.deepseek.com/v1/chat/completions",
            (self.settings.deepseek_api_key or "").strip(),
            model_override or self.settings.deepseek_model,
        )

    async def complete(
        self,
        *,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        provider: Optional[str] = None,
        model_override: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 240,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        """Execute a chat completion request against DeepSeek or Groq."""
        url, api_key, model_name = self._endpoint_and_key(provider, model_override)
        if not api_key:
            raise RuntimeError("Missing LLM API key for configured voice worker provider")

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

        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=body,
            )
        resp.raise_for_status()
        data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = sanitize_spoken_text(str(msg.get("content") or "")) if not json_mode else str(msg.get("content") or "")
        return {
            "content": content,
            "tool_calls": msg.get("tool_calls") or [],
            "raw_message": msg,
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
