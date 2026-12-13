"""Unit & security tests for Voice OS Phase 2 isolated module."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from app.main import app
from app.voice_os.core import audit as vos_audit
from app.voice_os.core import security as vos_security
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import VoiceOsRedisClient
from app.voice_os.core.supabase_client import SupabaseRestClient
from app.voice_os.routers import campaigns as vos_campaigns_router
from app.voice_os.routers import client as vos_client_router
from app.voice_os.routers import webhooks as vos_webhooks_router
from app.voice_os.services import open_calendar_bridge, payment_service


class FakeSupabaseRestClient(SupabaseRestClient):
    """In-memory fake PostgREST client for deterministic Phase 2 tests."""

    def __init__(self, tables: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> None:
        super().__init__(base_url="https://fake.supabase.co", api_key="fake", bearer_token="fake")
        self.tables: Dict[str, List[Dict[str, Any]]] = tables if tables is not None else {
            "vos_tenant_configs": [],
            "vos_phone_numbers": [],
            "vos_onboarding_sessions": [],
            "vos_calls": [],
            "vos_payment_links": [],
            "vos_outreach_campaigns": [],
            "vos_consent_records": [],
            "vos_audit_logs": [],
            "tenant_members": [],
        }

    def _matches(self, row: Dict[str, Any], filters: Optional[Dict[str, str]]) -> bool:
        if not filters:
            return True
        for col, raw in filters.items():
            expected = raw[3:] if raw.startswith("eq.") else raw
            val = row.get(col)
            if isinstance(val, bool):
                if str(val).lower() != str(expected).lower():
                    return False
            elif str(val) != str(expected):
                return False
        return True

    async def select(self, table: str, *, columns: str = "*", filters: Optional[Dict[str, str]] = None, order: Optional[str] = None, limit: Optional[int] = None, offset: Optional[int] = None) -> List[Dict[str, Any]]:
        rows = [dict(r) for r in self.tables.get(table, []) if self._matches(r, filters)]
        if limit is not None:
            rows = rows[:limit]
        return rows

    async def insert(self, table: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        row = dict(payload)
        row.setdefault("id", f"{table}-{len(self.tables.get(table, [])) + 1}")
        self.tables.setdefault(table, []).append(row)
        return dict(row)

    async def update(self, table: str, payload: Dict[str, Any], *, filters: Dict[str, str]) -> List[Dict[str, Any]]:
        updated: List[Dict[str, Any]] = []
        for row in self.tables.get(table, []):
            if self._matches(row, filters):
                row.update(payload)
                updated.append(dict(row))
        return updated

    async def delete(self, table: str, *, filters: Dict[str, str]) -> List[Dict[str, Any]]:
        kept: List[Dict[str, Any]] = []
        deleted: List[Dict[str, Any]] = []
        for row in self.tables.get(table, []):
            if self._matches(row, filters):
                deleted.append(dict(row))
            else:
                kept.append(row)
        self.tables[table] = kept
        return deleted

    async def health_check(self) -> Dict[str, Any]:
        return {"ok": True, "configured": True}


class FakeRedisClient(VoiceOsRedisClient):
    """In-memory Redis Pub/Sub & Queue spy."""

    def __init__(self) -> None:
        super().__init__(redis_url="redis://fake:6379/0")
        self.published: List[tuple[str, Dict[str, Any]]] = []
        self.queued: List[tuple[str, Dict[str, Any]]] = []

    async def publish(self, channel: str, payload: Dict[str, Any]) -> bool:
        self.published.append((channel, payload))
        return True

    async def rpush(self, queue_name: str, payload: Dict[str, Any]) -> bool:
        self.queued.append((queue_name, payload))
        return True


def _mint_user_jwt(*, sub: str, email: str, role: str = "tenant_owner", tenant_id: Optional[str] = None) -> str:
    cfg = get_voice_os_settings()
    secret = cfg.supabase_jwt_secret or "test-voice-os-jwt-secret"
    now = int(datetime.now(timezone.utc).timestamp())
    claims: Dict[str, Any] = {
        "sub": sub,
        "email": email,
        "iat": now,
        "exp": now + 3600,
        "app_metadata": {"role": role},
    }
    if tenant_id:
        claims["app_metadata"]["tenant_id"] = tenant_id
    return jwt.encode(claims, secret, algorithm="HS256")


@pytest.fixture()
def voice_os_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-voice-os-jwt-secret")
    monkeypatch.setenv("VOICE_OS_INTERNAL_WEBHOOK_SECRET", "internal-secret-123")
    monkeypatch.setenv("LEMONSQUEEZY_WEBHOOK_SECRET", "ls-secret-abc")
    get_voice_os_settings.cache_clear()

    shared_tables: Dict[str, List[Dict[str, Any]]] = {
        "vos_tenant_configs": [
            {
                "id": "cfg-starter",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "business_name": "Starter Clinic",
                "slug": "starter-clinic",
                "plan_tier": "starter",
                "status": "active",
                "monthly_minute_limit": 300,
                "minutes_used": 12.0,
                "active_mode": "ai_agent",
                "crm_dashboard_enabled": False,
                "payment_links_enabled": False,
                "lead_gen_enabled": False,
                "stt_engine": "groq_whisper",
                "tts_engine": "kokoro",
                "voice_id": "af_bella",
                "llm_model": "deepseek-chat",
                "language": "en",
                "enable_rnnoise": True,
                "enable_silero_vad": True,
                "greeting_message": "Welcome to Starter Clinic.",
                "human_fallback_phone_e164": "+14155550199",
            },
            {
                "id": "cfg-growth",
                "tenant_id": "22222222-2222-2222-2222-222222222222",
                "business_name": "Growth Plumbing",
                "slug": "growth-plumbing",
                "plan_tier": "growth",
                "status": "active",
                "monthly_minute_limit": 1000,
                "minutes_used": 50.0,
                "active_mode": "human_rep",
                "crm_dashboard_enabled": True,
                "payment_links_enabled": True,
                "lead_gen_enabled": False,
                "human_fallback_phone_e164": "+14155550299",
            },
            {
                "id": "cfg-enterprise",
                "tenant_id": "33333333-3333-3333-3333-333333333333",
                "business_name": "Enterprise HVAC",
                "slug": "enterprise-hvac",
                "plan_tier": "enterprise",
                "status": "active",
                "monthly_minute_limit": 5000,
                "minutes_used": 100.0,
                "active_mode": "ai_agent",
                "crm_dashboard_enabled": True,
                "payment_links_enabled": True,
                "lead_gen_enabled": True,
            },
        ],
        "vos_phone_numbers": [
            {
                "id": "did-1",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "e164_number": "+14155550101",
                "assigned_engine": "open_source",
                "is_active": True,
            },
            {
                "id": "did-2",
                "tenant_id": "22222222-2222-2222-2222-222222222222",
                "e164_number": "+14155550202",
                "assigned_engine": "open_source",
                "is_active": True,
            },
        ],
        "vos_calls": [],
        "vos_payment_links": [
            {
                "id": "pay-1",
                "tenant_id": "22222222-2222-2222-2222-222222222222",
                "call_id": "call-live-99",
                "provider": "lemon_squeezy",
                "checkout_url": "https://checkout.example.com/pay-1",
                "external_checkout_id": "chk_999",
                "amount_cents": 5000,
                "currency": "USD",
                "status": "sent",
            }
        ],
        "vos_outreach_campaigns": [
            {
                "id": "camp-1",
                "tenant_id": "33333333-3333-3333-3333-333333333333",
                "name": "Texas HVAC Campaign",
                "niche_keyword": "hvac",
                "location_query": "Austin, TX",
                "status": "draft",
            }
        ],
        "vos_onboarding_sessions": [],
        "vos_consent_records": [],
        "vos_audit_logs": [],
        "tenant_members": [],
    }
    fake_db = FakeSupabaseRestClient(shared_tables)
    fake_redis = FakeRedisClient()

    monkeypatch.setattr(vos_security, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_security, "get_service_supabase_client", lambda: fake_db)
    monkeypatch.setattr(vos_client_router, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_campaigns_router, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_audit, "get_service_supabase_client", lambda: fake_db)
    app.dependency_overrides[vos_security.get_service_db] = lambda: fake_db
    monkeypatch.setattr(payment_service, "voice_os_redis", fake_redis, raising=False)
    monkeypatch.setattr(vos_webhooks_router, "payment_service", payment_service.payment_service)

    yield fake_db, fake_redis

    app.dependency_overrides.clear()
    get_voice_os_settings.cache_clear()


def test_health_and_unauthenticated_rejections(voice_os_env) -> None:
    client = TestClient(app)
    health = client.get("/api/v1/voice-os/health")
    assert health.status_code == 200
    assert health.json()["calendar_mode"] == "open_source_ics_caldav"

    assert client.get("/api/v1/voice-os/admin/tenants").status_code == 401
    assert client.get("/api/v1/voice-os/client/me").status_code == 401
    assert client.get("/api/v1/voice-os/campaigns/").status_code == 401


def test_non_admin_forbidden_and_tier_gating(voice_os_env) -> None:
    client = TestClient(app)
    starter_token = _mint_user_jwt(
        sub="user-1",
        email="owner@starter.com",
        tenant_id="11111111-1111-1111-1111-111111111111",
    )
    growth_token = _mint_user_jwt(
        sub="user-2",
        email="owner@growth.com",
        tenant_id="22222222-2222-2222-2222-222222222222",
    )
    enterprise_token = _mint_user_jwt(
        sub="user-3",
        email="owner@enterprise.com",
        tenant_id="33333333-3333-3333-3333-333333333333",
    )

    assert client.get(
        "/api/v1/voice-os/admin/tenants",
        headers={"Authorization": f"Bearer {starter_token}"},
    ).status_code == 403

    # Starter tier blocked from Growth & Enterprise features
    assert client.get(
        "/api/v1/voice-os/client/analytics",
        headers={"Authorization": f"Bearer {starter_token}"},
    ).status_code == 403
    assert client.post(
        "/api/v1/voice-os/payments/create-link",
        headers={"Authorization": f"Bearer {starter_token}"},
        json={"amount_cents": 2500, "currency": "USD", "description": "Deposit"},
    ).status_code == 403
    assert client.get(
        "/api/v1/voice-os/campaigns/",
        headers={"Authorization": f"Bearer {starter_token}"},
    ).status_code == 403

    # Growth tier gets CRM analytics, blocked from Enterprise campaigns
    assert client.get(
        "/api/v1/voice-os/client/analytics",
        headers={"Authorization": f"Bearer {growth_token}"},
    ).status_code == 200
    assert client.get(
        "/api/v1/voice-os/campaigns/",
        headers={"Authorization": f"Bearer {growth_token}"},
    ).status_code == 403

    # Enterprise tier gets campaigns
    assert client.get(
        "/api/v1/voice-os/campaigns/",
        headers={"Authorization": f"Bearer {enterprise_token}"},
    ).status_code == 200


def test_campaign_human_approval_and_destructive_delete_gates(voice_os_env) -> None:
    fake_db, _ = voice_os_env
    client = TestClient(app)

    enterprise_token = _mint_user_jwt(
        sub="user-3",
        email="owner@enterprise.com",
        tenant_id="33333333-3333-3333-3333-333333333333",
    )
    admin_token = _mint_user_jwt(
        sub="admin-1",
        email="talhaazam4t@gmail.com",
        role="super_admin",
    )

    bad_approve = client.post(
        "/api/v1/voice-os/campaigns/camp-1/approve",
        headers={"Authorization": f"Bearer {enterprise_token}"},
        json={"confirm_compliance": False},
    )
    assert bad_approve.status_code == 422

    good_approve = client.post(
        "/api/v1/voice-os/campaigns/camp-1/approve",
        headers={"Authorization": f"Bearer {enterprise_token}"},
        json={"confirm_compliance": True, "notes": "TCPA checked"},
    )
    assert good_approve.status_code == 200
    assert good_approve.json()["status"] == "approved"
    assert good_approve.json()["approved_by_user_id"] == "user-3"

    bad_delete = client.request(
        "DELETE",
        "/api/v1/voice-os/admin/tenants/11111111-1111-1111-1111-111111111111",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"confirm_destructive": False, "reason": "No"},
    )
    assert bad_delete.status_code == 422

    good_delete = client.request(
        "DELETE",
        "/api/v1/voice-os/admin/tenants/11111111-1111-1111-1111-111111111111",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"confirm_destructive": True, "reason": "Test tenant cleanup"},
    )
    assert good_delete.status_code == 200
    assert good_delete.json()["deleted"] is True
    assert any(log["action"] == "vos_admin_delete_tenant" for log in fake_db.tables["vos_audit_logs"])


def test_webhook_secret_did_routing_and_payment_pubsub(voice_os_env) -> None:
    fake_db, fake_redis = voice_os_env
    client = TestClient(app)

    unauth_hook = client.post(
        "/api/v1/voice-os/webhooks/asterisk-route",
        json={"callee_e164": "+14155550101", "caller_e164": "+14155550999"},
    )
    assert unauth_hook.status_code == 401

    ai_route = client.post(
        "/api/v1/voice-os/webhooks/asterisk-route",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={"callee_e164": "+14155550101", "caller_e164": "+14155550999"},
    )
    assert ai_route.status_code == 200
    assert ai_route.json()["action"] == "livekit_room"
    assert ai_route.json()["room_metadata"]["stt_engine"] == "groq_whisper"

    human_route = client.post(
        "/api/v1/voice-os/webhooks/asterisk-route",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={"callee_e164": "+14155550202", "caller_e164": "+14155550999"},
    )
    assert human_route.status_code == 200
    assert human_route.json()["action"] == "sip_forward"
    assert human_route.json()["forward_to_e164"] == "+14155550299"

    ls_payload = {
        "meta": {"event_name": "order_created", "custom_data": {"payment_link_id": "pay-1", "call_id": "call-live-99"}},
        "data": {"id": "order_1", "attributes": {"checkout_id": "chk_999"}},
    }
    raw_body = json.dumps(ls_payload).encode("utf-8")
    valid_sig = hmac.new(b"ls-secret-abc", raw_body, hashlib.sha256).hexdigest()

    assert client.post(
        "/api/v1/voice-os/webhooks/lemonsqueezy",
        content=raw_body,
        headers={"X-Signature": "bad-sig", "Content-Type": "application/json"},
    ).status_code == 401

    res = client.post(
        "/api/v1/voice-os/webhooks/lemonsqueezy",
        content=raw_body,
        headers={"X-Signature": valid_sig, "Content-Type": "application/json"},
    )
    # Patch payment_service module global redis explicitly for webhook test
    assert res.status_code == 200
    assert res.json()["processed"] is True
    assert fake_db.tables["vos_payment_links"][0]["status"] == "paid"
    assert any(ch == "call_events:call-live-99" and p["event"] == "payment_confirmed" for ch, p in fake_redis.published)


def test_open_source_calendar_bridge_zero_calcom() -> None:
    start = datetime(2027, 1, 12, 14, 0, tzinfo=timezone.utc)
    end = start + timedelta(minutes=30)
    ics = open_calendar_bridge.generate_ics_invite(
        uid="vos-test-123",
        summary="Dental Cleaning Appointment",
        start_dt=start,
        end_dt=end,
        attendee_name="Jane Doe",
        attendee_email="jane@example.com",
    )
    assert "BEGIN:VCALENDAR" in ics
    assert "BEGIN:VEVENT" in ics
    assert "UID:vos-test-123" in ics
    assert "END:VCALENDAR" in ics

    hours = {"tuesday": {"open": "09:00", "close": "12:00", "closed": False}}
    booked = [(datetime(2027, 1, 12, 14, 0, tzinfo=timezone.utc), datetime(2027, 1, 12, 14, 30, tzinfo=timezone.utc))]
    slots = open_calendar_bridge.compute_open_slots(
        business_hours=hours,
        timezone_name="America/New_York",
        target_date_str="2027-01-12",
        booked_intervals=booked,
        slot_minutes=30,
        buffer_minutes=10,
        now_utc=datetime(2027, 1, 11, 12, 0, tzinfo=timezone.utc),
    )
    displays = [s["display_local"] for s in slots]
    assert "9:00 AM" not in displays  # blocked by 9:00-9:30 booking (14:00 UTC = 9:00 AM EST)
    assert "9:30 AM" not in displays  # blocked by 10-minute buffer
    assert "10:00 AM" in displays


@pytest.mark.asyncio
async def test_talox_app_jwt_bridges_to_scoped_supabase_rls_jwt(
    voice_os_env,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.security import HTTPAuthorizationCredentials
    from app.config import settings as app_settings
    from app.core.security import create_access_token

    fake_db, _ = voice_os_env
    tenant_id = "11111111-1111-1111-1111-111111111111"
    user_id = "99999999-9999-9999-9999-999999999999"
    fake_db.tables["tenant_members"].append({"user_id": user_id, "tenant_id": tenant_id, "role": "owner"})

    captured_tokens: List[str] = []

    def _capture_client(jwt_token: str):
        captured_tokens.append(jwt_token)
        return fake_db

    monkeypatch.setattr(vos_security, "get_user_supabase_client", _capture_client)
    monkeypatch.setattr(app_settings, "supabase_jwt_secret", "test-voice-os-jwt-secret")

    talox_login_jwt = create_access_token(
        data={
            "sub": user_id,
            "email": "client@starterclinic.com",
            "name": "Starter Owner",
            "is_super_admin": False,
        }
    )

    auth_ctx = await vos_security.get_vos_current_user(
        credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials=talox_login_jwt),
        x_tenant_id=tenant_id,
    )

    assert auth_ctx.user_id == user_id
    assert auth_ctx.email == "client@starterclinic.com"
    assert auth_ctx.tenant_id == tenant_id
    assert auth_ctx.jwt_token != talox_login_jwt
    assert captured_tokens == [auth_ctx.jwt_token]

    decoded_rls = jwt.decode(
        auth_ctx.jwt_token,
        "test-voice-os-jwt-secret",
        algorithms=["HS256"],
        options={"verify_aud": False},
    )
    assert decoded_rls["sub"] == user_id
    assert decoded_rls["role"] == "authenticated"
    assert decoded_rls["aud"] == "authenticated"
    assert decoded_rls["email"] == "client@starterclinic.com"
    assert "tenant_id" not in decoded_rls.get("app_metadata", {})
