"""Master Voice OS APIRouter mounted at /api/v1/voice-os."""

from typing import Any, Dict

from fastapi import APIRouter

from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.supabase_client import get_service_supabase_client
from app.voice_os.routers import (
    admin,
    appointments,
    campaigns,
    client,
    human_handoff,
    leads,
    manual_dial,
    onboarding,
    payments,
    prompt_boxes,
    prompt_templates,
    qa,
    webhooks,
)
from app.voice_os.services.livekit_service import livekit_service

router = APIRouter(prefix="/api/v1/voice-os", tags=["Voice OS"])

router.include_router(admin.router)
router.include_router(appointments.router)
router.include_router(client.router)
router.include_router(human_handoff.router)
router.include_router(leads.router)
router.include_router(onboarding.router)
router.include_router(payments.router)
router.include_router(prompt_boxes.router)
router.include_router(prompt_templates.router)
router.include_router(campaigns.router)
router.include_router(manual_dial.router)
router.include_router(qa.router)
router.include_router(webhooks.router)


@router.get("/health")
async def voice_os_health() -> Dict[str, Any]:
    """Liveness check for isolated Voice OS module."""
    return {
        "status": "ok",
        "module": "voice_os",
        "calendar_mode": "open_source_ics_caldav",
    }


@router.get("/ready")
async def voice_os_ready() -> Dict[str, Any]:
    """Readiness probe reporting Supabase, Redis, and LiveKit connectivity."""
    db_status = await get_service_supabase_client().health_check()
    redis_status = await voice_os_redis.ping()
    livekit_status = await livekit_service.health_check()
    return {
        "ready": bool(db_status.get("ok")),
        "dependencies": {
            "supabase": db_status,
            "redis": redis_status,
            "livekit": livekit_status,
        },
    }
