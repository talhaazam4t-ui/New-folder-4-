"""Ultra-lightweight OpenAI-compatible AI Agent Gateway (~35MB RAM, <1s boot)."""

from __future__ import annotations

import hmac
import os
from typing import Any, Dict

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
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "upstream_model": "openai/gpt-oss-120b",
        "key_env": "GROQ_API_KEY",
        "owned_by": "groq",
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


def _check_auth(authorization: str) -> None:
    master = os.getenv("AI_GATEWAY_MASTER_KEY", "").strip()
    if not master:
        raise HTTPException(status_code=500, detail="AI_GATEWAY_MASTER_KEY not configured")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer API key")
    token = authorization[7:].strip()
    if not hmac.compare_digest(token, master):
        raise HTTPException(status_code=401, detail="Invalid API key")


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


_STRIP_MSG_KEYS = ("reasoning_content", "reasoning", "refusal", "annotations")


@app.post("/v1/chat/completions")
async def chat_completions(request: Request, authorization: str = Header(default="")) -> Any:
    _check_auth(authorization)
    body: Dict[str, Any] = await request.json()
    if isinstance(body.get("messages"), list):
        cleaned_msgs = []
        for msg in body["messages"]:
            if isinstance(msg, dict):
                cleaned = {k: v for k, v in msg.items() if k not in _STRIP_MSG_KEYS}
                if cleaned.get("role") == "assistant" and cleaned.get("content") is None:
                    cleaned["content"] = ""
                cleaned_msgs.append(cleaned)
            else:
                cleaned_msgs.append(msg)
        body["messages"] = cleaned_msgs
    requested_model = str(body.get("model") or "agent-fast").strip()
    route = MODEL_ROUTES.get(requested_model) or MODEL_ROUTES["agent-fast"]
    body["model"] = route["upstream_model"]

    headers = {"Content-Type": "application/json"}
    if route["key_env"]:
        api_key = os.getenv(route["key_env"], "").strip()
        if not api_key:
            raise HTTPException(status_code=503, detail=f"Upstream key {route['key_env']} not set")
        headers["Authorization"] = f"Bearer {api_key}"

    is_stream = bool(body.get("stream", False))
    if is_stream:
        client = httpx.AsyncClient(timeout=120.0)
        req = client.build_request("POST", route["url"], json=body, headers=headers)
        resp = await client.send(req, stream=True)

        async def _iter():
            try:
                async for chunk in resp.aiter_bytes():
                    yield chunk
            finally:
                await resp.aclose()
                await client.aclose()

        return StreamingResponse(_iter(), status_code=resp.status_code, media_type="text/event-stream")

    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(route["url"], json=body, headers=headers)
    return JSONResponse(status_code=resp.status_code, content=resp.json())
