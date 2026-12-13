"""Optional async Redis client for Voice OS queues and real-time call Pub/Sub events."""

import json
import logging
from typing import Any, Dict, Optional

from app.voice_os.core.config import get_voice_os_settings

logger = logging.getLogger("voice_os.redis")

try:
    import redis.asyncio as aioredis  # type: ignore[import-untyped]
except Exception:  # pragma: no cover - optional dependency fallback
    aioredis = None


class VoiceOsRedisClient:
    """Resilient async wrapper around redis.asyncio with graceful disabled fallback."""

    def __init__(self, redis_url: Optional[str] = None) -> None:
        self._explicit_url = redis_url
        self._client: Any = None

    def _resolve_url(self) -> str:
        if self._explicit_url is not None:
            return self._explicit_url.strip()
        return (get_voice_os_settings().redis_url or "").strip()

    async def _get_client(self) -> Any:
        url = self._resolve_url()
        if not url or aioredis is None:
            return None
        if self._client is None:
            self._client = aioredis.from_url(url, decode_responses=True, socket_timeout=30.0)
        return self._client

    async def ping(self) -> Dict[str, Any]:
        """Return Redis health dict without crashing if Redis is unconfigured."""
        url = self._resolve_url()
        if not url:
            return {"ok": False, "configured": False, "detail": "REDIS_URL not configured"}
        if aioredis is None:
            return {"ok": False, "configured": True, "detail": "redis package not installed"}
        try:
            client = await self._get_client()
            pong = await client.ping()
            return {"ok": bool(pong), "configured": True, "detail": "PONG"}
        except Exception as exc:
            return {"ok": False, "configured": True, "detail": str(exc)}

    async def publish(self, channel: str, payload: Dict[str, Any]) -> bool:
        """Publish JSON event to a Redis Pub/Sub channel (returns False if unavailable)."""
        client = await self._get_client()
        if client is None:
            logger.debug("Redis unavailable; skipped publish", extra={"channel": channel})
            return False
        try:
            await client.publish(channel, json.dumps(payload))
            return True
        except Exception as exc:
            logger.warning("Redis publish failed", extra={"channel": channel, "error": str(exc)})
            return False

    async def rpush(self, queue_name: str, payload: Dict[str, Any]) -> bool:
        """Enqueue JSON job onto a Redis list (returns False if unavailable)."""
        client = await self._get_client()
        if client is None:
            logger.debug("Redis unavailable; skipped rpush", extra={"queue": queue_name})
            return False
        try:
            await client.rpush(queue_name, json.dumps(payload))
            return True
        except Exception as exc:
            logger.warning("Redis rpush failed", extra={"queue": queue_name, "error": str(exc)})
            return False


voice_os_redis = VoiceOsRedisClient()
