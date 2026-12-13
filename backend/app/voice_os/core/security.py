"""Authentication, strict RBAC, tier enforcement, and webhook signature verification."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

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


def _decode_vos_jwt_with_origin(token: str) -> Tuple[Optional[Dict[str, Any]], bool]:
    """Decode Bearer JWT and report whether it was signed with SUPABASE_JWT_SECRET."""
    cfg = get_voice_os_settings()
    if cfg.supabase_jwt_secret:
        try:
            payload = jwt.decode(
                token,
                cfg.supabase_jwt_secret,
                algorithms=["HS256"],
                options={"verify_aud": False, "require_exp": True, "require_sub": True},
            )
            return payload, True
        except JWTError:
            pass
    return decode_access_token(token), False


def decode_vos_jwt(token: str) -> Optional[Dict[str, Any]]:
    """Verify Bearer JWT using Voice OS SUPABASE_JWT_SECRET or app fallback."""
    payload, _ = _decode_vos_jwt_with_origin(token)
    return payload


def _mint_scoped_supabase_rls_jwt(
    *,
    user_id: str,
    email: Optional[str],
    effective_role: str,
    jwt_secret: str,
) -> str:
    """Mint a short-lived Supabase-compatible RLS JWT for verified TaloxTech login tokens."""
    now = datetime.now(timezone.utc)
    claims: Dict[str, Any] = {
        "sub": user_id,
        "aud": "authenticated",
        "role": "authenticated",
        "email": email or "",
        "app_metadata": {
            "provider": "talox_session",
            "role": effective_role,
        },
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=60)).timestamp()),
    }
    return jwt.encode(claims, jwt_secret, algorithm="HS256")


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
    payload, is_supabase_jwt = _decode_vos_jwt_with_origin(token)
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

    postgrest_token = (
        _mint_scoped_supabase_rls_jwt(
            user_id=user_id,
            email=email,
            effective_role=effective_role,
            jwt_secret=cfg.supabase_jwt_secret,
        )
        if (not is_supabase_jwt and cfg.supabase_jwt_secret)
        else token
    )

    tenant_id = (x_tenant_id or app_meta.get("tenant_id") or payload.get("tenant_id") or "").strip() or None
    user_client = get_user_supabase_client(postgrest_token)

    tenant_config: Optional[Dict[str, Any]] = None
    if not tenant_id:
        if not is_super_admin and jwt_role != "human_rep":
            membership = await user_client.select_one(
                "tenant_members",
                columns="tenant_id,role",
                filters={"user_id": user_id},
            )
            if membership and membership.get("tenant_id"):
                tenant_id = str(membership["tenant_id"])
            else:
                service_db = get_service_supabase_client()
                try:
                    profile = await service_db.select_one(
                        "profiles",
                        columns="id,email,full_name",
                        filters={"id": user_id},
                    )
                    if profile and profile.get("id"):
                        existing_member = await service_db.select_one(
                            "tenant_members",
                            columns="tenant_id",
                            filters={"user_id": user_id},
                        )
                        if existing_member and existing_member.get("tenant_id"):
                            tenant_id = str(existing_member["tenant_id"])
                        else:
                            raw_label = str(profile.get("full_name") or (email or "Client").split("@")[0]).strip()
                            base_name = f"{raw_label or 'Client'} Workspace"
                            base_slug = f"ws-{user_id[:8]}"
                            slug_taken = await service_db.select_one("tenants", columns="id", filters={"slug": base_slug})
                            if slug_taken:
                                base_slug = f"ws-{user_id[:8]}-{uuid.uuid4().hex[:4]}"
                            new_tenant = await service_db.insert(
                                "tenants",
                                {
                                    "name": base_name,
                                    "slug": base_slug,
                                    "contact_email": profile.get("email") or email,
                                    "industry": "General",
                                    "status": "pending_approval",
                                },
                            )
                            new_tid = str(new_tenant["id"])
                            await service_db.insert(
                                "tenant_members",
                                {
                                    "tenant_id": new_tid,
                                    "user_id": user_id,
                                    "role": "owner",
                                    "status": "active",
                                },
                            )
                            tenant_config = await service_db.insert(
                                "vos_tenant_configs",
                                {
                                    "tenant_id": new_tid,
                                    "business_name": base_name,
                                    "slug": base_slug,
                                    "plan_tier": "starter",
                                    "status": "active",
                                    "monthly_minute_limit": 300,
                                    "onboarding_status": "pending",
                                    "active_mode": "ai_agent",
                                    "primary_voice_provider": "open_source",
                                    "onboarding_voice_provider": "open_source",
                                },
                            )
                            tenant_id = new_tid
                except Exception:
                    pass
        elif is_super_admin:
            default_cfg = await user_client.select_one(
                "vos_tenant_configs",
                columns="tenant_id",
                filters={"slug": "teloxtech", "status": "active"},
            )
            if not default_cfg:
                default_cfg = await user_client.select_one(
                    "vos_tenant_configs",
                    columns="tenant_id",
                    filters={"status": "active"},
                )
            if default_cfg and default_cfg.get("tenant_id"):
                tenant_id = str(default_cfg["tenant_id"])

    if tenant_id and tenant_config is None:
        tenant_config = await user_client.select_one(
            "vos_tenant_configs",
            columns="*",
            filters={"tenant_id": tenant_id},
        )
        if tenant_config is None:
            if is_super_admin:
                fallback_cfg = await user_client.select_one(
                    "vos_tenant_configs",
                    columns="*",
                    filters={"slug": "teloxtech", "status": "active"},
                )
                if not fallback_cfg:
                    fallback_cfg = await user_client.select_one(
                        "vos_tenant_configs",
                        columns="*",
                        filters={"status": "active"},
                    )
                if fallback_cfg and fallback_cfg.get("tenant_id"):
                    tenant_config = fallback_cfg
                    tenant_id = str(fallback_cfg["tenant_id"])
            else:
                membership = await user_client.select_one(
                    "tenant_members",
                    columns="tenant_id,role",
                    filters={"user_id": user_id, "tenant_id": tenant_id},
                )
                if membership and membership.get("tenant_id"):
                    service_db = get_service_supabase_client()
                    try:
                        base_tenant = await service_db.select_one(
                            "tenants",
                            columns="id,name,slug",
                            filters={"id": tenant_id},
                        )
                        b_name = str((base_tenant or {}).get("name") or "My Business")
                        b_slug = str((base_tenant or {}).get("slug") or f"tenant-{tenant_id[:8]}")
                        try:
                            tenant_config = await service_db.insert(
                                "vos_tenant_configs",
                                {
                                    "tenant_id": tenant_id,
                                    "business_name": b_name,
                                    "slug": b_slug,
                                    "plan_tier": "starter",
                                    "status": "active",
                                    "monthly_minute_limit": 300,
                                    "onboarding_status": "pending",
                                    "active_mode": "ai_agent",
                                    "primary_voice_provider": "open_source",
                                    "onboarding_voice_provider": "open_source",
                                },
                            )
                        except Exception:
                            tenant_config = await user_client.select_one(
                                "vos_tenant_configs",
                                columns="*",
                                filters={"tenant_id": tenant_id},
                            )
                    except Exception:
                        tenant_config = None
                if tenant_config is None:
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
        jwt_token=postgrest_token,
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
