"""Ultra-lightweight OpenAI-compatible AI Agent Gateway (~50MB RAM, <1s boot).

Includes:
- Message sanitization (strips unsupported `reasoning_content` from assistant turns)
- Smart large-DOM routing (bypasses 8k-TPM free-tier limits for browser agents)
- Automatic fallback chain: requested -> deepseek-chat -> local-qwen-3b (Contabo Ollama)
"""

from __future__ import annotations

import hmac
import json
import os
from typing import Any, Dict, List

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI(title="TeloxTech AI Agent Gateway", docs_url=None, redoc_url=None)

MODEL_ROUTES: Dict[str, Dict[str, str]] = {
    "local-qwen-3b": {
        "url": "http://127.0.0.1:11434/v1/chat/completions",
        "upstream_model": "qwen2.5:3b",
        "key_env": "",
        "owned_by": "ollama-local",
    },
    "agent-fast": {
        "url": "https://api.deepseek.com/v1/chat/completions",
        "upstream_model": "deepseek-chat",
        "key_env": "DEEPSEEK_API_KEY",
        "owned_by": "deepseek",
    },
    "agent-vision": {
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "upstream_model": "qwen/qwen3.8-27b",
        "key_env": "GROQ_API_KEY",
        "owned_by": "groq-qwen",
    },
    "agent-reasoning": {
        "url": "https://api.deepseek.com/v1/chat/completions",
        "upstream_model": "deepseek-chat",
        "key_env": "DEEPSEEK_API_KEY",
        "owned_by": "deepseek",
    },
}

FALLBACK_CHAINS: Dict[str, List[str]] = {
    "local-qwen-3b": ["local-qwen-3b", "agent-reasoning"],
    "agent-fast": ["agent-fast", "local-qwen-3b"],
    "agent-vision": ["agent-vision", "agent-reasoning", "local-qwen-3b"],
    "agent-reasoning": ["agent-reasoning", "local-qwen-3b"],
}

GROQ_SAFE_CHAR_LIMIT = 18000  # ~4,500 tokens, safely under Groq's 8,000 TPM limit


def _check_auth(authorization: str) -> None:
    master = os.getenv("AI_GATEWAY_MASTER_KEY", "").strip()
    if not master:
        raise HTTPException(status_code=500, detail="AI_GATEWAY_MASTER_KEY not configured")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer API key")
    token = authorization[7:].strip()
    if not hmac.compare_digest(token, master):
        raise HTTPException(status_code=401, detail="Invalid API key")


def _sanitize_messages(messages: Any) -> List[Dict[str, Any]]:
    """Strip unsupported properties like `reasoning_content` from assistant history."""
    if not isinstance(messages, list):
        return []
    cleaned: List[Dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        item = {
            k: v
            for k, v in msg.items()
            if k not in ("reasoning_content", "reasoning", "provider_specific_fields") and v is not None
        }
        cleaned.append(item)
    return cleaned


def _estimate_payload_chars(body: Dict[str, Any]) -> int:
    try:
        return len(json.dumps(body.get("messages") or [])) + len(json.dumps(body.get("tools") or []))
    except Exception:
        return 0


def _build_candidate_routes(requested_model: str, payload_chars: int) -> List[Dict[str, str]]:
    chain = list(FALLBACK_CHAINS.get(requested_model) or ["agent-fast", "local-qwen-3b"])
    routes: List[Dict[str, str]] = []
    for alias in chain:
        route = MODEL_ROUTES.get(alias)
        if not route:
            continue
        # Skip low-TPM Groq routes automatically when browser-agent DOM payload is large
        if payload_chars > GROQ_SAFE_CHAR_LIMIT and "api.groq.com" in route["url"]:
            continue
        if route["key_env"] and not os.getenv(route["key_env"], "").strip():
            continue
        routes.append(route)
    if not routes:
        routes.append(MODEL_ROUTES["local-qwen-3b"])
    return routes


@app.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/models")
async def list_models(authorization: str = Header(default="")) -> Dict[str, Any]:
    _check_auth(authorization)
    return {
        "object": "list",
        "data": [
            {"id": name, "object": "model", "owned_by": cfg["owned_by"]}
            for name, cfg in MODEL_ROUTES.items()
        ],
    }


@app.post("/v1/chat/completions")
async def chat_completions(request: Request, authorization: str = Header(default="")) -> Any:
    _check_auth(authorization)
    body: Dict[str, Any] = await request.json()
    body["messages"] = _sanitize_messages(body.get("messages"))
    requested_model = str(body.get("model") or "agent-fast").strip()
    payload_chars = _estimate_payload_chars(body)
    candidates = _build_candidate_routes(requested_model, payload_chars)
    is_stream = bool(body.get("stream", False))

    last_status = 502
    last_content: Any = {"error": {"message": "All upstream AI routes failed"}}

    for route in candidates:
        req_body = dict(body)
        req_body["model"] = route["upstream_model"]
        headers = {"Content-Type": "application/json"}
        if route["key_env"]:
            headers["Authorization"] = f"Bearer {os.getenv(route['key_env'], '').strip()}"

        if is_stream:
            client = httpx.AsyncClient(timeout=120.0)
            req = client.build_request("POST", route["url"], json=req_body, headers=headers)
            resp = await client.send(req, stream=True)
            if resp.status_code in (400, 413, 429, 500, 502, 503):
                raw_err = await resp.aread()
                await resp.aclose()
                await client.aclose()
                last_status = resp.status_code
                try:
                    last_content = json.loads(raw_err.decode("utf-8", errors="ignore"))
                except Exception:
                    last_content = {"error": {"message": raw_err.decode("utf-8", errors="ignore")}}
                continue

            async def _iter():
                try:
                    async for chunk in resp.aiter_bytes():
                        yield chunk
                finally:
                    await resp.aclose()
                    await client.aclose()

            return StreamingResponse(_iter(), status_code=resp.status_code, media_type="text/event-stream")

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(route["url"], json=req_body, headers=headers)
            if resp.status_code == 200:
                return JSONResponse(status_code=200, content=resp.json())
            last_status = resp.status_code
            try:
                last_content = resp.json()
            except Exception:
                last_content = {"error": {"message": resp.text}}
            if resp.status_code not in (400, 413, 429, 500, 502, 503):
                return JSONResponse(status_code=resp.status_code, content=last_content)
        except Exception as exc:
            last_status = 502
            last_content = {"error": {"message": str(exc)}}

    return JSONResponse(status_code=last_status, content=last_content)
