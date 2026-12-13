"""Append-only Voice OS audit log helper."""

import logging
from typing import Any, Dict, Optional

from app.voice_os.core.supabase_client import SupabaseRestClient, get_service_supabase_client

logger = logging.getLogger("voice_os.audit")


async def log_vos_audit_event(
    *,
    action: str,
    target_table: str,
    target_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    service_db: Optional[SupabaseRestClient] = None,
) -> None:
    """Write an immutable audit trail entry into public.vos_audit_logs (best-effort)."""
    db = service_db or get_service_supabase_client()
    payload: Dict[str, Any] = {
        "actor_user_id": actor_user_id,
        "tenant_id": tenant_id,
        "action": action,
        "target_table": target_table,
        "target_id": target_id,
        "details": details or {},
        "ip_address": ip_address,
    }
    try:
        await db.insert("vos_audit_logs", payload)
    except Exception as exc:
        logger.warning(
            "Failed to persist Voice OS audit event",
            extra={"action": action, "target_table": target_table, "error": str(exc)},
        )
