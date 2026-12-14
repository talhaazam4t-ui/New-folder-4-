"""Automated tests for Voice OS Phase 5: Enterprise OSM Discovery, DNC, Approval Dialer & Outreach Agent."""

import asyncio
from datetime import datetime, timezone
import json
from typing import Any, Dict, List

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.voice_os.core import audit as vos_audit
from app.voice_os.core import security as vos_security
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.routers import campaigns as vos_campaigns_router
from app.voice_os.routers import leads as vos_leads_router
from app.voice_os.routers import webhooks as vos_webhooks_router
from app.voice_os.services.hot_lead_bridge import build_personalized_call_brief, resolve_industry_playbook
from lead_engine.osm_taxonomy import resolve_osm_tags
from lead_engine.outbound_dispatcher import OutboundDispatcher
from lead_engine.web_enricher import enrich_business_website, normalize_phone_e164
from tests.test_voice_os_phase2 import FakeRedisClient, FakeSupabaseRestClient, _mint_user_jwt
from voice_worker.agent.lead_outreach_agent import LeadOutreachAgentSession
from voice_worker.worker_main import create_session_for_room


@pytest.fixture()
def phase5_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-voice-os-jwt-secret")
    monkeypatch.setenv("VOICE_OS_INTERNAL_WEBHOOK_SECRET", "internal-secret-123")
    get_voice_os_settings.cache_clear()

    tables: Dict[str, List[Dict[str, Any]]] = {
        "vos_tenant_configs": [
            {
                "id": "cfg-starter",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "business_name": "Starter Shop",
                "slug": "starter-shop",
                "plan_tier": "starter",
                "status": "active",
                "lead_gen_enabled": False,
                "monthly_minute_limit": 300,
                "minutes_used": 0.0,
            },
            {
                "id": "cfg-growth",
                "tenant_id": "22222222-2222-2222-2222-222222222222",
                "business_name": "Growth Shop",
                "slug": "growth-shop",
                "plan_tier": "growth",
                "status": "active",
                "lead_gen_enabled": False,
                "monthly_minute_limit": 1000,
                "minutes_used": 0.0,
            },
            {
                "id": "cfg-ent",
                "tenant_id": "33333333-3333-3333-3333-333333333333",
                "business_name": "Enterprise HVAC Partner",
                "slug": "enterprise-hvac",
                "plan_tier": "enterprise",
                "status": "active",
                "lead_gen_enabled": True,
                "payment_links_enabled": True,
                "monthly_minute_limit": 5000,
                "minutes_used": 10.0,
            },
        ],
        "vos_outreach_campaigns": [
            {
                "id": "camp-draft",
                "tenant_id": "33333333-3333-3333-3333-333333333333",
                "name": "Draft HVAC Outreach",
                "niche_keyword": "hvac",
                "location_query": "Austin, TX",
                "timezone": "America/New_York",
                "calling_window_start": "09:00:00",
                "calling_window_end": "17:30:00",
                "daily_call_cap": 2,
                "calls_placed_today": 0,
                "calls_placed_date": "2027-01-12",
                "max_attempts_per_lead": 2,
                "cooldown_hours_between_attempts": 24,
                "status": "draft",
                "approved_by_user_id": None,
                "approved_at": None,
                "script_prompt": "Original approved script",
            }
        ],
        "vos_leads": [
            {
                "id": "lead-dnc",
                "tenant_id": "33333333-3333-3333-3333-333333333333",
                "campaign_id": "camp-draft",
                "business_name": "Suppressed HVAC Co",
                "phone_e164": "+14155550110",
                "status": "approved_for_call",
                "dnc_flag": False,
                "attempt_count": 0,
            },
            {
                "id": "lead-ok",
                "tenant_id": "33333333-3333-3333-3333-333333333333",
                "campaign_id": "camp-draft",
                "business_name": "Clean Cool Air LLC",
                "phone_e164": "+14155550120",
                "status": "approved_for_call",
                "dnc_flag": False,
                "attempt_count": 0,
            },
        ],
        "vos_dnc_registry": [
            {
                "id": "dnc-1",
                "tenant_id": None,  # global DNC
                "phone_e164": "+14155550110",
                "source": "manual_admin",
                "reason": "Global DNC",
            }
        ],
        "vos_lead_discovery_jobs": [],
        "vos_phone_numbers": [
            {
                "id": "did-lead-1",
                "e164_number": "+15550100002",
                "routing_purpose": "lead_outreach",
                "is_active": True,
            }
        ],
        "vos_calls": [],
        "vos_audit_logs": [],
        "tenant_members": [],
    }
    fake_db = FakeSupabaseRestClient(tables)
    fake_redis = FakeRedisClient()

    monkeypatch.setattr(vos_security, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_security, "get_service_supabase_client", lambda: fake_db)
    monkeypatch.setattr(vos_leads_router, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_campaigns_router, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_leads_router, "voice_os_redis", fake_redis)
    monkeypatch.setattr(vos_webhooks_router, "voice_os_redis", fake_redis)
    monkeypatch.setattr(vos_audit, "get_service_supabase_client", lambda: fake_db)
    app.dependency_overrides[vos_security.get_service_db] = lambda: fake_db

    yield fake_db, fake_redis
    app.dependency_overrides.clear()
    get_voice_os_settings.cache_clear()


def test_enterprise_tier_gating_campaign_start_and_script_revocation(phase5_env) -> None:
    fake_db, _ = phase5_env
    client = TestClient(app)

    starter_jwt = _mint_user_jwt(sub="u-start", email="s@example.com", tenant_id="11111111-1111-1111-1111-111111111111")
    growth_jwt = _mint_user_jwt(sub="u-growth", email="g@example.com", tenant_id="22222222-2222-2222-2222-222222222222")
    ent_jwt = _mint_user_jwt(sub="u-ent", email="e@example.com", tenant_id="33333333-3333-3333-3333-333333333333")

    for tok in (starter_jwt, growth_jwt):
        assert client.post(
            "/api/v1/voice-os/leads/discover",
            headers={"Authorization": f"Bearer {tok}"},
            json={"niche_keyword": "hvac", "location_query": "Austin, TX"},
        ).status_code == 403
        assert client.get(
            "/api/v1/voice-os/campaigns/",
            headers={"Authorization": f"Bearer {tok}"},
        ).status_code == 403

    # Enterprise cannot start draft campaign before human approval
    unapproved_start = client.post(
        "/api/v1/voice-os/campaigns/camp-draft/start",
        headers={"Authorization": f"Bearer {ent_jwt}"},
    )
    assert unapproved_start.status_code == 400

    # Approve campaign cleanly
    app_res = client.post(
        "/api/v1/voice-os/campaigns/camp-draft/approve",
        headers={"Authorization": f"Bearer {ent_jwt}"},
        json={"confirm_compliance": True, "notes": "Reviewed script"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"
    assert app_res.json()["approved_by_user_id"] == "u-ent"

    # Editing approved script_prompt revokes human approval immediately
    edit_res = client.patch(
        "/api/v1/voice-os/campaigns/camp-draft",
        headers={"Authorization": f"Bearer {ent_jwt}"},
        json={"script_prompt": "New changed prompt"},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["status"] == "pending_human_approval"
    assert edit_res.json()["approved_by_user_id"] is None


def test_web_enricher_robots_txt_and_e164_normalization() -> None:
    assert normalize_phone_e164("(415) 555-0198", "US") == "+14155550198"
    assert normalize_phone_e164("not-a-phone", "US") is None
    tags = resolve_osm_tags("HVAC & Cooling")
    assert any(t["key"] == "craft" and t["value"] == "hvac" for t in tags)

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        return httpx.Response(200, text="<a href='tel:+14155550198'>Call</a>")

    transport = httpx.MockTransport(_handler)
    async def _run() -> Dict[str, Any]:
        async with httpx.AsyncClient(transport=transport) as mock_http:
            return await enrich_business_website("https://blocked.example.com/", http_client=mock_http)

    res = asyncio.run(_run())
    assert res.get("robots_blocked") is True
    assert res["phone_e164"] is None


def test_outbound_dispatcher_dnc_window_cap_and_dnc_webhook(phase5_env) -> None:
    fake_db, fake_redis = phase5_env
    client = TestClient(app)

    # Approve and activate campaign for dialing tests
    fake_db.tables["vos_outreach_campaigns"][0].update(
        {
            "status": "running",
            "approved_by_user_id": "u-ent",
            "approved_at": "2027-01-12T13:00:00Z",
        }
    )

    class StubLiveKit:
        def __init__(self) -> None:
            self.created_rooms: List[Dict[str, Any]] = []

        async def create_room(self, *, name: str, metadata: str = "", **_kwargs):
            self.created_rooms.append({"name": name, "metadata": json.loads(metadata) if metadata else {}})
            return {"name": name}

        async def create_sip_participant(self, **_kwargs):
            return {"participant_id": "sip-lead-1"}

    stub_lk = StubLiveKit()
    dispatcher = OutboundDispatcher()

    # Outside calling window (22:00 EST -> 03:00 UTC next day) skips cleanly
    after_hours = datetime(2027, 1, 13, 3, 0, tzinfo=timezone.utc)
    off_res = asyncio.run(
        dispatcher.run_once(
            service_db=fake_db,
            lk_service=stub_lk,  # type: ignore[arg-type]
            redis_client=fake_redis,
            now_utc=after_hours,
        )
    )
    assert off_res[0]["skipped"] == "outside_calling_window"

    # Inside calling window (11:00 EST = 16:00 UTC): skips lead-dnc (+14155550110) and dials lead-ok (+14155550120)
    in_window = datetime(2027, 1, 12, 16, 0, tzinfo=timezone.utc)
    ok_res = asyncio.run(
        dispatcher.run_once(
            service_db=fake_db,
            lk_service=stub_lk,  # type: ignore[arg-type]
            redis_client=fake_redis,
            now_utc=in_window,
        )
    )
    assert ok_res[0]["dispatched"] is True
    assert ok_res[0]["lead_id"] == "lead-ok"
    assert fake_db.tables["vos_leads"][0]["status"] == "do_not_call"
    assert len(stub_lk.created_rooms) == 1
    assert stub_lk.created_rooms[0]["metadata"]["call_type"] == "outbound_lead"
    assert stub_lk.created_rooms[0]["metadata"]["lead_id"] == "lead-ok"

    # Simulate daily_call_cap reached (cap = 2, placed = 2)
    fake_db.tables["vos_outreach_campaigns"][0]["calls_placed_today"] = 2
    cap_res = asyncio.run(
        dispatcher.run_once(
            service_db=fake_db,
            lk_service=StubLiveKit(),  # type: ignore[arg-type]
            redis_client=fake_redis,
            now_utc=in_window,
        )
    )
    assert cap_res[0]["skipped"] == "daily_call_cap_reached"

    # Mark lead do_not_call via webhook + verify audit log & dnc_registry insert
    dnc_res = client.post(
        "/api/v1/voice-os/webhooks/internal/lead-call-result",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={
            "tenant_id": "33333333-3333-3333-3333-333333333333",
            "campaign_id": "camp-draft",
            "lead_id": "lead-ok",
            "phone_e164": "+14155550120",
            "call_outcome": "dnc",
            "lead_score": 0,
            "mark_dnc": True,
            "dnc_reason": "Asked to remove number",
        },
    )
    assert dnc_res.status_code == 200
    assert dnc_res.json()["dnc_marked"] is True
    assert any(r["phone_e164"] == "+14155550120" for r in fake_db.tables["vos_dnc_registry"])
    assert fake_db.tables["vos_leads"][1]["dnc_flag"] is True
    assert any(log["action"] == "vos_lead_dnc_opt_out" for log in fake_db.tables["vos_audit_logs"])

    # Worker router dispatches outbound_lead to LeadOutreachAgentSession
    sess = create_session_for_room(
        {
            "call_type": "outbound_lead",
            "tenant_id": "33333333-3333-3333-3333-333333333333",
            "lead_id": "lead-ok",
            "lead_business_name": "Clean Cool Air LLC",
            "lead_category": "HVAC",
            "business_name": "Enterprise HVAC Partner",
        }
    )
    assert isinstance(sess, LeadOutreachAgentSession)
    opener = sess.prepare_opening_disclosure()
    assert "Clean Cool Air LLC" in opener
    assert len(opener.split()) <= 24
    assert sess.tcpa_disclosure_played is True

    end_res = asyncio.run(sess.execute_tool("end_call", {"reason": "Prospect said goodbye"}))
    assert end_res["ended"] is True
    assert sess.should_end_call is True

    playbook = resolve_industry_playbook("Personal Injury Law Firm")
    assert playbook["industry_key"] == "law"
    brief = asyncio.run(
        build_personalized_call_brief(
            business_name="Smith Law",
            category="Personal Injury Law Firm",
            city="Austin",
            strategy_prompt="Anchor lost retainers.",
            use_ai=False,
        )
    )
    assert brief["industry_key"] == "law"
    assert "OBJECTION PLAYBOOK" in brief["summary_block"]


def test_approve_and_call_single_lead_with_whatsapp_handoff(phase5_env, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_db, _ = phase5_env
    client = TestClient(app)
    ent_jwt = _mint_user_jwt(sub="u-ent", email="e@example.com", tenant_id="33333333-3333-3333-3333-333333333333")

    fake_db.tables["vos_leads"].append(
        {
            "id": "lead-ca-1",
            "tenant_id": "33333333-3333-3333-3333-333333333333",
            "business_name": "Toronto Smile Dental",
            "phone_e164": "+14165550199",
            "city": "Toronto",
            "category": "Dental Clinic",
            "status": "new",
            "dnc_flag": False,
            "attempt_count": 0,
            "website_summary": "OPENING HOOK: Missed dental calls.",
        }
    )
    fake_db.tables["vos_leads"].append(
        {
            "id": "lead-uk-1",
            "tenant_id": "33333333-3333-3333-3333-333333333333",
            "business_name": "London Shop",
            "phone_e164": "+442079460192",
            "status": "new",
            "dnc_flag": False,
            "attempt_count": 0,
        }
    )

    # Non-+1 number must be rejected (USA/Canada +1 only)
    bad_geo = client.post(
        "/api/v1/voice-os/leads/lead-uk-1/approve-and-call",
        headers={"Authorization": f"Bearer {ent_jwt}"},
        json={"confirm_compliance": True},
    )
    assert bad_geo.status_code == 422

    created_rooms: List[Dict[str, Any]] = []

    class StubLk:
        async def create_room(self, *, name: str, metadata: str = "", **_kwargs):
            created_rooms.append({"name": name, "metadata": json.loads(metadata)})
            return {"name": name}

        async def create_sip_participant(self, **_kwargs):
            return {"participant_id": "sip-direct-1"}

    monkeypatch.setattr(vos_leads_router, "livekit_service", StubLk())

    ok_dial = client.post(
        "/api/v1/voice-os/leads/lead-ca-1/approve-and-call",
        headers={"Authorization": f"Bearer {ent_jwt}"},
        json={
            "edited_script_summary": "Custom Toronto Dental Hook",
            "whatsapp_contact_number": "03238300330 (+92 323 8300330)",
            "confirm_compliance": True,
        },
    )
    assert ok_dial.status_code == 200
    body = ok_dial.json()
    assert body["dispatched"] is True
    assert body["phone_e164"] == "+14165550199"
    assert len(created_rooms) == 1
    meta = created_rooms[0]["metadata"]
    assert meta["call_type"] == "outbound_lead"
    assert "03238300330" in meta["whatsapp_contact_number"]

    sess = create_session_for_room(meta)
    assert isinstance(sess, LeadOutreachAgentSession)
    assert "03238300330" in sess.system_prompt


def test_outbound_sales_playbooks_and_live_objection_battlecards() -> None:
    """Verify SalesGPT 7-stage closer, 12 objection battlecards, and 10 niche pitch hooks."""
    from app.voice_os.services.outbound_playbooks import (
        detect_objection_battlecard,
        get_niche_pitch_hook,
        list_outbound_playbooks,
    )
    from voice_worker.agent.lead_outreach_agent import (
        build_lead_outreach_prompt,
        detect_worker_objection,
    )

    summary = list_outbound_playbooks()
    ids = {p["id"] for p in summary["playbooks"]}
    assert {"salesgpt_7stage_closer", "objection_battlecards", "bant_meddic_qualifier", "niche_pitch_hooks"} <= ids

    dental = get_niche_pitch_hook("Dental Clinic")
    assert dental["niche"] == "dental_medical"
    assert "patient" in dental["roi_anchor"].lower()

    card = detect_objection_battlecard("We already have a receptionist at the front desk")
    assert card is not None and card["id"] == "already_have_staff"

    worker_card = detect_worker_objection("That sounds too expensive for us right now")
    assert worker_card is not None and worker_card["id"] == "price"

    prompt = build_lead_outreach_prompt(
        {
            "business_name": "TaloxTech",
            "lead_business_name": "Austin Rapid HVAC",
            "lead_category": "HVAC Repair",
            "lead_city": "Austin, TX",
        }
    )
    assert "hvac_plumbing_electrical" in prompt
    assert "SALESGPT 7-STAGE CONSULTATIVE FLOW" in prompt
    assert "03238300330" in prompt


def test_gmaps_scraper_csv_parser_and_phone_normalization() -> None:
    """Verify gosom/google-maps-scraper CSV parsing, E.164 normalization, email extraction, and niche hook."""
    from app.voice_os.services.gmaps_scraper_client import normalize_phone_e164, parse_gmaps_csv_rows

    assert normalize_phone_e164("(512) 555-0199", "US") == "+15125550199"
    sample_csv = (
        "title,category,address,website,phone,review_count,review_rating,emails\n"
        "Austin Smile Dental,Dentist,\"123 Congress Ave, Austin, TX\",https://austinsmile.example,(512) 555-0199,142,4.9,hello@austinsmile.example\n"
        "Duplicate Phone Clinic,Dentist,\"123 Congress Ave\",https://dup.example,512-555-0199,10,4.5,dup@example.com\n"
    )
    rows = parse_gmaps_csv_rows(sample_csv, niche="Dental Clinics", city="Austin, TX", default_region="US")
    assert len(rows) == 1
    lead = rows[0]
    assert lead["business_name"] == "Austin Smile Dental"
    assert lead["phone_e164"] == "+15125550199"
    assert lead["email"] == "hello@austinsmile.example"
    assert lead["niche_hook"] == "dental_medical"
    assert "OPENING HOOK:" in lead["website_summary"]


@pytest.mark.asyncio
async def test_linphone_warm_transfer_and_ai_mute() -> None:
    """Verify hot-lead transfer calls /webhooks/internal/warm-transfer-linphone and human_rep_linphone mutes AI."""
    from voice_worker.agent.lead_outreach_agent import LeadOutreachAgentSession

    posted: List[tuple[str, Dict[str, Any]]] = []

    class FakeHttp:
        async def post(self, url: str, headers: Dict[str, str], json: Dict[str, Any]):
            posted.append((url, json))

            class _Resp:
                status_code = 200
                text = '{"transferred": true, "linphone_ext": "1001"}'

                def json(self):
                    return {"transferred": True, "linphone_ext": "1001"}

            return _Resp()

    sess = LeadOutreachAgentSession(
        room_metadata={
            "tenant_id": "t-1",
            "lead_id": "l-1",
            "call_id": "c-1",
            "livekit_room_name": "vos-lead-room-1",
            "transfer_hot_leads_to_human": True,
        },
        http_client=FakeHttp(),
    )
    res = await sess.execute_tool("transfer_hot_lead_to_human", {"lead_summary": "Ready to sign today"})
    assert res["transferred"] is True
    assert any(u.endswith("/webhooks/internal/warm-transfer-linphone") for u, _ in posted)
    assert sess.on_participant_connected("human_rep_linphone") is True
    assert sess.ai_muted is True



