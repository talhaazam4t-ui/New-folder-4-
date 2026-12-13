"""Authentication, strict RBAC, tier enforcement, and webhook signature verification."""

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.security import decode_access_token
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.supabase_client import (
    SupabaseRestClient,
    get_service_supabase_client,
    get_user_supabase_client,
)

_bearer = HTTPBearer(auto_error=False)


@dataclass
class VosAuthContext:
    """Resolved authenticated principal and tenant context for Voice OS endpoints."""

    user_id: str
    email: Optional[str]
    role: str
    tenant_id: Optional[str]
    jwt_token: str
    is_super_admin: bool
    tenant_config: Optional[Dict[str, Any]] = field(default=None)


def decode_vos_jwt(token: str) -> Optional[Dict[str, Any]]:
    """Verify Bearer JWT using Voice OS SUPABASE_JWT_SECRET or app fallback."""
    cfg = get_voice_os_settings()
    if cfg.supabase_jwt_secret:
        try:
            return jwt.decode(
                token,
                cfg.supabase_jwt_secret,
                algorithms=["HS256"],
                options={"verify_aud": False, "require_exp": True, "require_sub": True},
            )
        except JWTError:
            pass
    return decode_access_token(token)


async def get_vos_user_db(
    auth: VosAuthContext = Depends(lambda: None),  # placeholder overridden below
) -> SupabaseRestClient:
    """Helper type alias placeholder."""
    return get_user_supabase_client(auth.jwt_token)


async def get_vos_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    x_tenant_id: Optional[str] = Header(default=None, alias="X-Tenant-ID"),
) -> VosAuthContext:
    """Authenticate caller JWT and resolve role, tenant_id, and vos_tenant_configs."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTHENTICATION_REQUIRED", "message": "Missing bearer access token"},
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = decode_vos_jwt(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Token expired or invalid"},
            headers={"WWW-Authenticate": "Bearer"},
        )

    cfg = get_voice_os_settings()
    user_id = str(payload["sub"])
    email = (payload.get("email") or "").strip().lower() or None
    app_meta = payload.get("app_metadata") if isinstance(payload.get("app_metadata"), dict) else {}
    jwt_role = str(payload.get("role") or app_meta.get("role") or "tenant_owner").strip().lower()

    allowed_admins = {item.strip().lower() for item in cfg.super_admin_emails if item.strip()}
    is_super_admin = bool((email and email in allowed_admins) or jwt_role == "super_admin")
    effective_role = "super_admin" if is_super_admin else jwt_role

    tenant_id = (x_tenant_id or app_meta.get("tenant_id") or payload.get("tenant_id") or "").strip() or None
    user_client = get_user_supabase_client(token)

    if not tenant_id and not is_super_admin:
        membership = await user_client.select_one(
            "tenant_members",
            columns="tenant_id,role",
            filters={"user_id": user_id},
        )
        if membership and membership.get("tenant_id"):
            tenant_id = str(membership["tenant_id"])

    tenant_config: Optional[Dict[str, Any]] = None
    if tenant_id:
        tenant_config = await user_client.select_one(
            "vos_tenant_configs",
            columns="*",
            filters={"tenant_id": tenant_id},
        )
        if tenant_config is None and not is_super_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "TENANT_ACCESS_DENIED",
                    "message": "Authenticated user does not belong to requested tenant",
                },
            )

    return VosAuthContext(
        user_id=user_id,
        email=email,
        role=effective_role,
        tenant_id=tenant_id,
        jwt_token=token,
        is_super_admin=is_super_admin,
        tenant_config=tenant_config,
    )


async def require_super_admin(
    auth: VosAuthContext = Depends(get_vos_current_user),
) -> VosAuthContext:
    """Require strict platform Super Admin role."""
    if not auth.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "SUPER_ADMIN_REQUIRED", "message": "Super Admin access required"},
        )
    return auth


async def require_super_admin_or_human_rep(
    auth: VosAuthContext = Depends(get_vos_current_user),
) -> VosAuthContext:
    """Allow Super Admin or an authenticated human_rep agent."""
    if not auth.is_super_admin and auth.role != "human_rep":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "HUMAN_REP_REQUIRED", "message": "Super Admin or human_rep role required"},
        )
    return auth


async def require_tenant_member(
    auth: VosAuthContext = Depends(get_vos_current_user),
) -> VosAuthContext:
    """Require an active tenant context (or Super Admin specifying X-Tenant-ID)."""
    if not auth.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_CONTEXT_REQUIRED", "message": "Tenant membership or X-Tenant-ID required"},
        )
    if auth.tenant_config and auth.tenant_config.get("status") == "suspended" and not auth.is_super_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "TENANT_SUSPENDED", "message": "Tenant account is suspended"},
        )
    return auth


def _assert_tier_flag(auth: VosAuthContext, flag_name: str, minimum_plan: str) -> VosAuthContext:
    if auth.is_super_admin:
        return auth
    cfg = auth.tenant_config or {}
    if not bool(cfg.get(flag_name)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "PLAN_UPGRADE_REQUIRED",
                "message": f"This feature requires the {minimum_plan} plan tier",
            },
        )
    return auth


async def require_crm_tier(
    auth: VosAuthContext = Depends(require_tenant_member),
) -> VosAuthContext:
    """Enforce Growth or Enterprise plan tier for CRM & Analytics endpoints."""
    return _assert_tier_flag(auth, "crm_dashboard_enabled", "Growth")


async def require_payment_tier(
    auth: VosAuthContext = Depends(require_tenant_member),
) -> VosAuthContext:
    """Enforce Growth or Enterprise plan tier for hosted payment links."""
    return _assert_tier_flag(auth, "payment_links_enabled", "Growth")


async def require_enterprise_tier(
    auth: VosAuthContext = Depends(require_tenant_member),
) -> VosAuthContext:
    """Enforce Enterprise plan tier for Lead Gen & Outbound AI Campaigns."""
    return _assert_tier_flag(auth, "lead_gen_enabled", "Enterprise")


async def verify_internal_webhook_secret(
    x_voice_os_secret: Optional[str] = Header(default=None, alias="X-Voice-OS-Secret"),
) -> None:
    """Verify internal Asterisk / LiveKit webhook secret using constant-time compare."""
    expected = get_voice_os_settings().voice_os_internal_webhook_secret
    if not expected or not x_voice_os_secret or not hmac.compare_digest(x_voice_os_secret, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_WEBHOOK_SECRET", "message": "Invalid or missing X-Voice-OS-Secret"},
        )


def verify_lemonsqueezy_signature(raw_body: bytes, signature_header: Optional[str]) -> None:
    """Verify Lemon Squeezy HMAC-SHA256 webhook signature."""
    secret = (get_voice_os_settings().lemonsqueezy_webhook_secret or "").strip()
    if not secret or not signature_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_PAYMENT_SIGNATURE", "message": "Missing Lemon Squeezy webhook signature"},
        )
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(digest, signature_header.strip()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_PAYMENT_SIGNATURE", "message": "Invalid Lemon Squeezy webhook signature"},
        )


def verify_stripe_signature(raw_body: bytes, signature_header: Optional[str]) -> None:
    """Verify Stripe-Signature (t=<ts>,v1=<hex>) HMAC-SHA256 webhook signature."""
    secret = (get_voice_os_settings().stripe_webhook_secret or "").strip()
    if not secret or not signature_header:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_PAYMENT_SIGNATURE", "message": "Missing Stripe webhook signature"},
        )
    parts: Dict[str, str] = {}
    for segment in signature_header.split(","):
        if "=" in segment:
            k, v = segment.strip().split("=", 1)
            parts[k] = v
    timestamp = parts.get("t", "")
    v1_sig = parts.get("v1", "")
    if not timestamp or not v1_sig:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_PAYMENT_SIGNATURE", "message": "Malformed Stripe signature header"},
        )
    signed_payload = f"{timestamp}.{raw_body.decode('utf-8', errors='replace')}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, v1_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_PAYMENT_SIGNATURE", "message": "Invalid Stripe webhook signature"},
        )


async def get_request_ip(request: Request) -> Optional[str]:
    """Extract client IP address safely for audit logging."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def get_service_db() -> SupabaseRestClient:
    """Expose service Supabase client cleanly for dependency injection."""
    return get_service_supabase_client()
