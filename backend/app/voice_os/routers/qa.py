"""Post-call LLM-as-a-Judge QA evaluation endpoint (Gemini Flash -> Groq -> DeepSeek)."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.voice_os.core.security import verify_internal_webhook_secret
from app.voice_os.core.supabase_client import get_service_supabase_client

logger = logging.getLogger("voice_os.qa")
router = APIRouter(prefix="/qa", tags=["Voice OS QA"])


class TurnJudgeScore(BaseModel):
    turn_index: int = Field(..., ge=0)
    context_score: int = Field(..., ge=1, le=5)
    did_reset_topic: bool = False
    repeated_question: bool = False
    ignored_previous_fact: bool = False
    eval_reason: str = Field(default="", max_length=500)


class JudgeEvaluationResult(BaseModel):
    overall_context_score: int = Field(..., ge=1, le=5)
    history_failure_summary: str = Field(default="", max_length=1000)
    turns: List[TurnJudgeScore] = Field(default_factory=list)


def build_judge_prompt(call_id: str, turns: List[Dict[str, Any]]) -> str:
    compact = [
        {
            "turn_index": t.get("turn_index"),
            "stage": t.get("conversation_stage"),
            "user": t.get("user_transcript"),
            "agent_spoken": t.get("agent_spoken_text") or t.get("agent_generated_text"),
            "was_interrupted": t.get("was_interrupted"),
        }
        for t in turns
    ]
    return (
        "You are a strict Voice AI conversation QA judge. Evaluate whether the AI agent retained context, "
        "avoided resetting the greeting/topic mid-call, avoided repeating already-answered questions, and respected "
        "facts the caller already gave.\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        '{"overall_context_score": 1-5, "history_failure_summary": "string", '
        '"turns": [{"turn_index": 0, "context_score": 1-5, "did_reset_topic": false, '
        '"repeated_question": false, "ignored_previous_fact": false, "eval_reason": "short reason"}]}\n\n'
        f"Call ID: {call_id}\nTranscript Turns:\n{json.dumps(compact, ensure_ascii=False)}"
    )


def parse_judge_json(raw_text: str) -> JudgeEvaluationResult:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    data = json.loads(cleaned)
    return JudgeEvaluationResult.model_validate(data)


async def _call_gemini_flash(prompt: str, api_key: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            url,
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            },
        )
        resp.raise_for_status()
        body = resp.json()
        return body["candidates"][0]["content"]["parts"][0]["text"]


async def _call_openai_compat(base_url: str, api_key: str, model: str, prompt: str) -> str:
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def run_judge_with_fallback(prompt: str) -> Optional[JudgeEvaluationResult]:
    """Run Gemini Flash -> Groq -> DeepSeek fallback chain, returning None gracefully on total failure."""
    gemini_key = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
    groq_key = os.getenv("GROQ_API_KEY", "")
    deepseek_key = os.getenv("DEEPSEEK_API_KEY", "")

    providers = []
    if gemini_key:
        providers.append(("gemini-2.5-flash", lambda: _call_gemini_flash(prompt, gemini_key)))
    if groq_key:
        providers.append(
            ("groq/llama-3.3-70b-versatile", lambda: _call_openai_compat("https://api.groq.com/openai/v1", groq_key, "llama-3.3-70b-versatile", prompt))
        )
    if deepseek_key:
        providers.append(
            ("deepseek-chat", lambda: _call_openai_compat("https://api.deepseek.com/v1", deepseek_key, "deepseek-chat", prompt))
        )

    for name, fn in providers:
        try:
            raw = await fn()
            return parse_judge_json(raw)
        except Exception as exc:
            logger.warning("QA Judge provider %s failed: %s", name, exc)
    return None


async def evaluate_call_turns_task(call_id: str) -> Dict[str, Any]:
    db = get_service_supabase_client()
    turns = await db.select(
        "call_turns",
        columns="*",
        filters={"call_id": call_id},
        order="turn_index.asc",
        limit=200,
    )
    if not turns:
        return {"call_id": call_id, "evaluated": False, "reason": "no_turns_found"}

    prompt = build_judge_prompt(call_id, turns)
    verdict = await run_judge_with_fallback(prompt)
    if verdict is None:
        return {"call_id": call_id, "evaluated": False, "reason": "judge_unavailable"}

    for item in verdict.turns:
        await db.update(
            "call_turns",
            {
                "context_score": item.context_score,
                "did_reset_topic": item.did_reset_topic,
                "repeated_question": item.repeated_question,
                "ignored_previous_fact": item.ignored_previous_fact,
                "eval_reason": item.eval_reason[:500],
            },
            filters={"call_id": call_id, "turn_index": item.turn_index},
        )
    return {
        "call_id": call_id,
        "evaluated": True,
        "overall_context_score": verdict.overall_context_score,
        "turns_updated": len(verdict.turns),
    }


@router.post("/evaluate/{call_id}", dependencies=[Depends(verify_internal_webhook_secret)])
async def trigger_qa_evaluation(call_id: str, background_tasks: BackgroundTasks) -> Dict[str, Any]:
    if not call_id or len(call_id) > 64:
        raise HTTPException(status_code=400, detail="Invalid call_id")
    background_tasks.add_task(evaluate_call_turns_task, call_id)
    return {"queued": True, "call_id": call_id}
