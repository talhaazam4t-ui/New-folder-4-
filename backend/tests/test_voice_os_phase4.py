"""Automated tests for Voice OS Phase 4: AI Onboarding Agent, ProfileCompiler, Dispatcher & Handoff Queue."""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.voice_os.core import audit as vos_audit
from app.voice_os.core import security as vos_security
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.routers import human_handoff as vos_handoff_router
from app.voice_os.routers import onboarding as vos_onboarding_router
from app.voice_os.routers import webhooks as vos_webhooks_router
from app.voice_os.services.onboarding_dispatcher import OnboardingDispatcher
from app.voice_os.services.profile_compiler import validate_and_compile_onboarding_profile
from tests.test_voice_os_phase2 import FakeRedisClient, FakeSupabaseRestClient, _mint_user_jwt
from voice_worker.agent.onboarding_agent import OnboardingAgentSession, compute_resume_stage
from voice_worker.worker_main import create_session_for_room


class OnboardingFakeDb(FakeSupabaseRestClient):
    """Fake Supabase DB implementing vos_apply_onboarding_data_to_tenant RPC atomically."""

    async def rpc(self, fn_name: str, params: Optional[Dict[str, Any]] = None) -> Any:
        if fn_name != "vos_apply_onboarding_data_to_tenant":
            return {}
        session_id = str((params or {}).get("p_session_id") or "")
        session = next((s for s in self.tables["vos_onboarding_sessions"] if s["id"] == session_id), None)
        assert session is not None
        data = dict(session.get("extracted_data") or {})
        tenant_id = session["tenant_id"]
        cfg = next(c for c in self.tables["vos_tenant_configs"] if c["tenant_id"] == tenant_id)
        for field in (
            "business_name",
            "business_hours",
            "services",
            "faqs",
            "greeting_message",
            "timezone",
            "language",
            "voice_id",
            "human_fallback_phone_e164",
            "booking_provider",
            "booking_enabled",
            "booking_slot_duration_minutes",
            "booking_buffer_minutes",
        ):
            if field in data and data[field] is not None:
                cfg[field] = data[field]
        cfg["custom_system_prompt"] = data.get("custom_system_prompt") or session.get("generated_system_prompt")
        cfg["onboarding_status"] = "completed"
        session["status"] = "applied"
        session["current_stage"] = "completed"
        await self.insert(
            "vos_audit_logs",
            {
                "tenant_id": tenant_id,
                "action": "vos_onboarding_profile_applied",
                "target_table": "vos_tenant_configs",
                "target_id": cfg["id"],
                "details": {"onboarding_session_id": session_id},
            },
        )
        return dict(cfg)


@pytest.fixture()
def phase4_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-voice-os-jwt-secret")
    monkeypatch.setenv("VOICE_OS_INTERNAL_WEBHOOK_SECRET", "internal-secret-123")
    get_voice_os_settings.cache_clear()

    tables: Dict[str, List[Dict[str, Any]]] = {
        "vos_tenant_configs": [
            {
                "id": "cfg-1",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "business_name": "Pending Smile Clinic",
                "slug": "pending-smile",
                "plan_tier": "growth",
                "status": "active",
                "onboarding_status": "pending",
                "retell_agent_id": "legacy_retell_999",
                "calcom_event_type_id": "legacy_calcom_7689",
                "booking_provider": "native_open_source",
            }
        ],
        "vos_onboarding_sessions": [
            {
                "id": "sess-1",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "requested_mode": "ai_call",
                "target_phone_e164": "+14155550155",
                "status": "scheduled",
                "auto_apply_to_profile": True,
                "attempt_count": 0,
                "max_attempts": 2,
                "current_stage": "greeting",
                "extracted_data": {},
            },
            {
                "id": "sess-capped",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "requested_mode": "ai_call",
                "target_phone_e164": "+14155550166",
                "status": "scheduled",
                "auto_apply_to_profile": True,
                "attempt_count": 2,
                "max_attempts": 2,
                "current_stage": "greeting",
                "extracted_data": {},
            },
        ],
        "vos_human_handoff_queue": [
            {
                "id": "hq-1",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "onboarding_session_id": "sess-1",
                "request_type": "onboarding_human_call",
                "priority": "normal",
                "status": "pending",
                "target_phone_e164": "+14155550155",
                "context_summary": "Client requested callback",
            }
        ],
        "vos_phone_numbers": [
            {
                "id": "did-out-1",
                "e164_number": "+15550100009",
                "routing_purpose": "onboarding_outbound",
                "is_active": True,
            }
        ],
        "vos_calls": [],
        "vos_consent_records": [],
        "vos_audit_logs": [],
        "tenant_members": [],
    }

    fake_db = OnboardingFakeDb(tables)
    fake_redis = FakeRedisClient()

    monkeypatch.setattr(vos_security, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_security, "get_service_supabase_client", lambda: fake_db)
    monkeypatch.setattr(vos_onboarding_router, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_onboarding_router, "voice_os_redis", fake_redis)
    monkeypatch.setattr(vos_handoff_router, "voice_os_redis", fake_redis)
    monkeypatch.setattr(vos_webhooks_router, "voice_os_redis", fake_redis)
    monkeypatch.setattr(vos_audit, "get_service_supabase_client", lambda: fake_db)
    app.dependency_overrides[vos_security.get_service_db] = lambda: fake_db

    yield fake_db, fake_redis
    app.dependency_overrides.clear()
    get_voice_os_settings.cache_clear()


def test_profile_compiler_normalization_and_invalid_rejection(phase4_env) -> None:
    fake_db, _ = phase4_env
    client = TestClient(app)

    is_valid, normalized, errors = validate_and_compile_onboarding_profile(
        {
            "business_name": "Bright Smile Dental",
            "niche": "Dental Clinic",
            "business_hours": {"mon-fri": "9am - 5:30 PM", "sat": "closed"},
            "services": [{"name": "Exam", "price": "$99", "description": "Full dental checkup"}],
            "faqs": [{"question": "Parking available?", "answer": "Yes, free parking out front."}],
            "greeting_message": "Thank you for calling Bright Smile Dental. This call may be recorded.",
            "timezone": "America/New_York",
            "human_fallback_phone_e164": "+14155550188",
            "booking_provider": "native_open_source",
            "booking_slot_duration_minutes": 30,
        }
    )
    assert is_valid is True
    assert errors == []
    assert normalized["business_hours"]["monday"]["open"] == "09:00"
    assert normalized["business_hours"]["friday"]["close"] == "17:30"
    assert normalized["business_hours"]["saturday"]["closed"] is True
    assert "Bright Smile Dental" in normalized["custom_system_prompt"]

    # Invalid E.164 phone + empty services should be rejected cleanly without touching live config
    bad_res = client.post(
        "/api/v1/voice-os/webhooks/internal/onboarding-finalize",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={
            "session_id": "sess-1",
            "tenant_id": "11111111-1111-1111-1111-111111111111",
            "client_confirmed": True,
            "final_section_data": {
                "business_name": "X",
                "human_fallback_phone_e164": "not-e164",
                "services": [],
            },
        },
    )
    assert bad_res.status_code == 200
    assert bad_res.json()["applied"] is False
    assert bad_res.json()["status"] == "awaiting_review"
    assert len(bad_res.json()["validation_errors"]) >= 1
    assert fake_db.tables["vos_tenant_configs"][0]["business_name"] == "Pending Smile Clinic"
    assert fake_db.tables["vos_tenant_configs"][0]["onboarding_status"] == "pending"


def test_progressive_merge_and_atomic_apply_preserves_legacy_ids(phase4_env) -> None:
    fake_db, _ = phase4_env
    client = TestClient(app)

    step1 = client.post(
        "/api/v1/voice-os/webhooks/internal/onboarding-progress",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={
            "session_id": "sess-1",
            "tenant_id": "11111111-1111-1111-1111-111111111111",
            "stage": "identity",
            "section_data": {"business_name": "Summit Plumbing", "timezone": "America/Chicago"},
        },
    )
    assert step1.status_code == 200

    step2 = client.post(
        "/api/v1/voice-os/webhooks/internal/onboarding-progress",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={
            "session_id": "sess-1",
            "tenant_id": "11111111-1111-1111-1111-111111111111",
            "stage": "services",
            "section_data": {
                "business_hours": {"mon-fri": "08:00 - 17:00"},
                "services": [{"name": "Pipe Repair", "price": "$150"}],
                "greeting_message": "Thanks for calling Summit Plumbing, this call is recorded.",
            },
        },
    )
    assert step2.status_code == 200
    merged = step2.json()["session"]["extracted_data"]
    assert merged["business_name"] == "Summit Plumbing"
    assert merged["services"][0]["name"] == "Pipe Repair"

    final_res = client.post(
        "/api/v1/voice-os/webhooks/internal/onboarding-finalize",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={
            "session_id": "sess-1",
            "tenant_id": "11111111-1111-1111-1111-111111111111",
            "client_confirmed": True,
        },
    )
    assert final_res.status_code == 200
    assert final_res.json()["applied"] is True

    cfg = fake_db.tables["vos_tenant_configs"][0]
    assert cfg["business_name"] == "Summit Plumbing"
    assert cfg["onboarding_status"] == "completed"
    # Legacy Retell & Cal.com fields must remain intact
    assert cfg["retell_agent_id"] == "legacy_retell_999"
    assert cfg["calcom_event_type_id"] == "legacy_calcom_7689"
    assert any(log["action"] == "vos_onboarding_profile_applied" for log in fake_db.tables["vos_audit_logs"])


def test_dispatcher_retry_cap_and_concurrent_handoff_claim(phase4_env) -> None:
    fake_db, fake_redis = phase4_env
    client = TestClient(app)

    class StubLiveKit:
        async def create_sip_participant(self, **_kwargs):
            return {"participant_id": "sip-123"}

    dispatcher = OnboardingDispatcher()

    # Capped session (attempt_count=2, max_attempts=2) must NOT dial and must escalate
    capped_res = asyncio.run(
        dispatcher.process_job(
            {"session_id": "sess-capped"},
            service_db=fake_db,
            lk_service=StubLiveKit(),  # type: ignore[arg-type]
            redis_client=fake_redis,
        )
    )
    assert capped_res["dispatched"] is False
    assert capped_res["reason"] == "max_attempts_reached"
    assert capped_res["escalated"] is True
    assert any(ch == "events:human_handoff" for ch, _ in fake_redis.published)

    # Fresh session dispatches cleanly via Telnyx/LiveKit SIP
    ok_res = asyncio.run(
        dispatcher.process_job(
            {"session_id": "sess-1"},
            service_db=fake_db,
            lk_service=StubLiveKit(),  # type: ignore[arg-type]
            redis_client=fake_redis,
            now_utc=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
    )
    assert ok_res["dispatched"] is True
    assert ok_res["room_name"].startswith("onboarding-")

    # Concurrent human rep claim check: first succeeds, second gets 409 Conflict
    rep1_jwt = _mint_user_jwt(sub="rep-1", email="rep1@teloxtech.stream", role="human_rep")
    rep2_jwt = _mint_user_jwt(sub="rep-2", email="rep2@teloxtech.stream", role="human_rep")

    claim1 = client.post(
        "/api/v1/voice-os/handoff/queue/hq-1/claim",
        headers={"Authorization": f"Bearer {rep1_jwt}"},
    )
    assert claim1.status_code == 200
    assert claim1.json()["assigned_rep_id"] == "rep-1"

    claim2 = client.post(
        "/api/v1/voice-os/handoff/queue/hq-1/claim",
        headers={"Authorization": f"Bearer {rep2_jwt}"},
    )
    assert claim2.status_code == 409

    # Tenant owner starting human_call queues into handoff automatically
    owner_jwt = _mint_user_jwt(
        sub="owner-1",
        email="owner@pending.com",
        tenant_id="11111111-1111-1111-1111-111111111111",
    )
    human_req = client.post(
        "/api/v1/voice-os/onboarding/start",
        headers={"Authorization": f"Bearer {owner_jwt}"},
        json={
            "requested_mode": "human_call",
            "target_phone_e164": "+14155550177",
            "consent_confirmed": True,
        },
    )
    assert human_req.status_code == 201
    assert human_req.json()["handoff_item_id"] is not None


def test_onboarding_agent_resume_stage_and_worker_routing() -> None:
    resume = compute_resume_stage(
        {
            "business_name": "Acme Clinic",
            "timezone": "America/New_York",
            "business_hours": {"monday": {"open": "09:00", "close": "17:00", "closed": False}},
        }
    )
    assert resume == "services"

    session = create_session_for_room(
        {
            "call_type": "outbound_onboarding",
            "tenant_id": "11111111-1111-1111-1111-111111111111",
            "session_id": "sess-1",
            "call_id": "call-1",
            "existing_extracted_data": {"business_name": "Acme Clinic", "timezone": "America/New_York"},
        }
    )
    assert isinstance(session, OnboardingAgentSession)
    assert session.current_stage == "hours"
    opener = session.prepare_opening_disclosure()
    assert "Acme Clinic" in opener
    assert len(opener.split()) <= 24
    assert session.tcpa_disclosure_played is True

    end_res = asyncio.run(session.execute_tool("end_call", {"reason": "User said bye"}))
    assert end_res["ended"] is True
    assert session.should_end_call is True

    assert session.on_participant_connected("human_rep_42") is True
    assert session.ai_muted is True


def test_onboarding_niche_matching_and_hybrid_yaml_compile(phase4_env) -> None:
    client = TestClient(app)
    res = client.post(
        "/api/v1/voice-os/webhooks/internal/match-niche",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={"industry_query": "Real Estate Staging"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["matched"] is True
    assert body["slug"]

    is_valid, normalized, errors = validate_and_compile_onboarding_profile(
        {
            "business_name": "Skyline Realty",
            "niche": "Real Estate",
            "niche_slug": body["slug"],
            "business_hours": {"mon-fri": "9am - 5pm"},
            "services": [{"name": "Home Staging", "price": "$500"}],
            "faqs": [{"question": "Do you cover Austin?", "answer": "Yes, all of Austin."}],
            "greeting_message": "Thank you for calling Skyline Realty. This call may be recorded.",
            "timezone": "America/New_York",
        }
    )
    assert is_valid is True
    assert errors == []
    assert "NICHE SPECIALIST PERSONA" in normalized["custom_system_prompt"]
    assert "Skyline Realty" in normalized["custom_system_prompt"]
    assert "Home Staging" in normalized["custom_system_prompt"]
