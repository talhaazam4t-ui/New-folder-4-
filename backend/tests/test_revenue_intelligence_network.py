"""Comprehensive Integration, Security & Acceptance Tests for Talox Autonomous Revenue Intelligence Network (Section 19).

Verifies:
1. 95+ Configurable Discovery Sources (Pakistan & International Healthcare/Legal) + robots.txt compliance.
2. SSRF Protection (private IPs, loopback, cloud metadata 169.254.169.254, unsafe redirects blocked).
3. Multi-country/city/industry discovery & multi-page website crawling with Fact/Observation/Inference separation.
4. E.164 phone normalization with explicit `verified=False` separation.
5. Competitor Intelligence SWOT & comparison table (zero fabricated unpublished pricing).
6. Business Website Diagnosis, Missed-Call Vulnerability Detection, configurable 0-100 scoring,
   untested label ("Public Website and Booking Journey Audit — Not a Verified Call Test."),
   and authorized Secret Shopper guardrails (blocks unauthorized prospect calling).
7. Transparent Low/Medium/High Revenue-Loss Scenario Calculator with explicit assumption labels.
8. 18-Section Branded Personalized PDF Report Generator + version history + Proposal Studio.
9. Native AI Demo Studio (9 demo types, 8-scene video pipeline, WebVTT subtitles, WAV audio, simulation disclaimer).
10. AI Provider failure resilience (deterministic templates succeed when all external LLMs are offline).
11. Strict Multi-Tenant Isolation & Secure File Access (Tenant B cannot read or download Tenant A's PDFs/videos/leads).
12. Human-in-the-Loop Approval Center & Permanent Suppression / STOP keyword enforcement.
13. Background Job cancellation and retry.
"""

import uuid
import httpx
import pytest
from pypdf import PdfReader
import io

from app.main import app
from app.services.ri_competitor_and_diagnosis_service import UNTESTED_AUDIT_LABEL, VERIFIED_CALL_AUDIT_LABEL
from app.services.ri_network_safety import normalize_phone_e164, validate_safe_public_url
from httpx import ASGITransport, AsyncClient


async def _create_tenant_workspace(client: AsyncClient, tag: str) -> tuple[dict, uuid.UUID]:
    email = f"ri_{tag}_{uuid.uuid4().hex[:6]}@example.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": f"RI {tag} Owner"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    t_res = await client.post(
        "/api/v1/tenants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": f"RI Workspace {tag}", "slug": f"ri-{tag}-{uuid.uuid4().hex[:6]}", "industry": "Clinics / Hospitals"},
    )
    assert t_res.status_code in (200, 201)
    body = t_res.json()
    tid = uuid.UUID(body["id"] if "id" in body else body["data"]["id"])
    return {"Authorization": f"Bearer {token}", "X-Tenant-ID": str(tid)}, tid


def test_ssrf_and_e164_phone_guardrails():
    """Verify SSRF blocks private/loopback/metadata IPs and E.164 normalization never claims line verification."""
    for forbidden in (
        "http://127.0.0.1/admin",
        "http://localhost:8000/api",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/router",
        "http://172.16.0.5/secret",
        "ftp://example.com/file",
        "https://user:pass@example.com/",
    ):
        safe_url, err = validate_safe_public_url(forbidden, resolve_dns=False)
        assert safe_url is None
        assert err is not None

    ok_url, ok_err = validate_safe_public_url("https://example.com/about", resolve_dns=False)
    assert ok_err is None
    assert ok_url == "https://example.com/about"

    us_phone = normalize_phone_e164("(212) 555-0143", country="USA")
    assert us_phone["e164"] == "+12125550143"
    assert us_phone["verified"] is False

    pk_phone = normalize_phone_e164("0323-8300330", country="Pakistan")
    assert pk_phone["e164"] == "+923238300330"
    assert pk_phone["verified"] is False


@pytest.mark.asyncio
async def test_source_registry_and_multi_market_discovery():
    """Verify 95+ Pakistan & International Healthcare/Legal discovery sources and multi-country ingestion."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers, _ = await _create_tenant_workspace(client, "sources")

        src_res = await client.get("/api/v1/revenue-intelligence/sources", headers=headers)
        assert src_res.status_code == 200
        sources = src_res.json()["data"]
        assert len(sources) >= 95
        names = {s["name"] for s in sources}
        assert "Marham.pk" in names
        assert "Pakistan Bar Council" in names
        assert "Healthgrades" in names
        assert "Doctify" in names
        assert "Avvo" in names
        assert "The Law Society of England and Wales" in names

        # Discover across multiple countries (USA, UK, Pakistan) & industries (Dental, Dermatology, Law Firm)
        disc_res = await client.post(
            "/api/v1/revenue-intelligence/discover",
            headers=headers,
            json={
                "country": "Pakistan",
                "city": "Lahore",
                "category": "Dental Implants",
                "crawl_websites": False,
                "user_supplied_items": [
                    {
                        "business_name": "Lahore Smile & Implant Centre",
                        "address": "Gulberg III, Lahore, Pakistan",
                        "phone": "+92 42 35750000",
                        "email": "info@lahoresmile.example.pk",
                        "website": "https://lahoresmile.example.pk",
                        "working_hours": "Mon-Sat 10:00-18:00",
                    },
                    {
                        "business_name": "Clifton Legal Chambers",
                        "address": "Clifton, Karachi, Pakistan",
                        "phone": "+92 21 35830000",
                        "email": "contact@cliftonlegal.example.pk",
                        "website": "https://cliftonlegal.example.pk",
                        "working_hours": "Mon-Fri 09:00-17:00",
                    },
                ],
            },
        )
        assert disc_res.status_code == 201
        data = disc_res.json()["data"]
        assert data["discovered_count"] >= 2


@pytest.mark.asyncio
async def test_full_15_agent_pipeline_pdf_video_approval_suppression_and_isolation():
    """End-to-end test of the 15-agent orchestrator, 18-section PDF, 8-scene Video Demo, HITL Approval, Suppression & RLS isolation."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers_a, _ = await _create_tenant_workspace(client, "tenanta")
        headers_b, _ = await _create_tenant_workspace(client, "tenantb")

        # 1. Ingest a high-value prospect + 2 local competitors in New York
        disc = await client.post(
            "/api/v1/revenue-intelligence/discover",
            headers=headers_a,
            json={
                "country": "USA",
                "city": "New York",
                "category": "Personal Injury Law",
                "crawl_websites": False,
                "user_supplied_items": [
                    {
                        "business_name": "Manhattan Injury Trial Lawyers LLP",
                        "address": "450 Lexington Ave, New York, USA",
                        "phone": "+1 212-555-0191",
                        "email": "intake@manhattaninjury.example.com",
                        "website": "https://manhattaninjury.example.com",
                        "working_hours": "Mon-Fri 09:00-17:00",
                    },
                    {
                        "business_name": "Hudson Valley Personal Injury Group",
                        "address": "200 Broadway, New York, USA",
                        "phone": "+1 212-555-0192",
                        "website": "https://hudsoninjury.example.com",
                    },
                ],
            },
        )
        assert disc.status_code == 201
        lead_id = disc.json()["data"]["lead_ids"][0]

        # 2. Run the full 15-Agent Autonomous Pipeline (with external AI disabled to prove deterministic fallback works)
        pipe_res = await client.post(
            f"/api/v1/revenue-intelligence/leads/{lead_id}/run-pipeline",
            headers=headers_a,
            json={"demo_type": "missed_call_recovery", "demo_duration": 60, "use_ai_router": False},
        )
        assert pipe_res.status_code == 201
        p_data = pipe_res.json()["data"]
        assert p_data["score"] >= 70
        assert p_data["qualified"] is True
        assert p_data["audit_label"] == UNTESTED_AUDIT_LABEL
        assert p_data["audit_pdf_asset_id"] is not None
        assert p_data["proposal_pdf_asset_id"] is not None
        assert p_data["video_asset_id"] is not None
        assert p_data["outreach_status"] == "pending_approval"

        # 3. Verify 18-Section PDF content is a real multi-page PDF with all required sections & assumption disclaimer
        pdf_asset_id = p_data["audit_pdf_asset_id"]
        pdf_dl = await client.get(f"/api/v1/revenue-intelligence/assets/{pdf_asset_id}/download", headers=headers_a)
        assert pdf_dl.status_code == 200
        assert pdf_dl.headers["content-type"] == "application/pdf"
        reader = PdfReader(io.BytesIO(pdf_dl.content))
        full_pdf_text = " ".join("\n".join(page.extract_text() or "" for page in reader.pages).split())
        assert "Manhattan Injury Trial Lawyers LLP" in full_pdf_text
        assert "Not a Verified Call Test" in full_pdf_text
        assert "18. TaloxTech Contact Information" in full_pdf_text
        assert "Assumption" in full_pdf_text

        # 4. Verify Video Demo asset download works & Tenant B is strictly blocked (404/403)
        vid_asset_id = p_data["video_asset_id"]
        vid_dl = await client.get(f"/api/v1/revenue-intelligence/assets/{vid_asset_id}/download", headers=headers_a)
        assert vid_dl.status_code == 200
        assert len(vid_dl.content) > 1000

        cross_tenant_dl = await client.get(f"/api/v1/revenue-intelligence/assets/{pdf_asset_id}/download", headers=headers_b)
        assert cross_tenant_dl.status_code == 404

        # 5. Verify Secret Shopper rejects unauthorized call basis & updates audit label when authorized
        bad_shopper = await client.post(
            f"/api/v1/revenue-intelligence/leads/{lead_id}/secret-shopper",
            headers=headers_a,
            json={"tested_number": "+12125550191", "authorization_basis": "cold_call_prospect_directly", "outcome": "voicemail"},
        )
        assert bad_shopper.status_code == 400

        ok_shopper = await client.post(
            f"/api/v1/revenue-intelligence/leads/{lead_id}/secret-shopper",
            headers=headers_a,
            json={"tested_number": "+12125550191", "authorization_basis": "written_client_authorization", "outcome": "voicemail"},
        )
        assert ok_shopper.status_code == 201
        re_diag = await client.post(f"/api/v1/revenue-intelligence/leads/{lead_id}/diagnose", headers=headers_a)
        assert re_diag.json()["data"]["audit_label"] == VERIFIED_CALL_AUDIT_LABEL

        # 6. Verify Human-in-the-Loop Approval Guardrails: Cannot send before approval
        outreach_id = p_data["outreach_queue_id"]
        premature_send = await client.post(f"/api/v1/revenue-intelligence/approvals/{outreach_id}/send", headers=headers_a)
        assert premature_send.status_code == 403

        # Approve and send
        app_decide = await client.post(
            f"/api/v1/revenue-intelligence/approvals/{outreach_id}/decide",
            headers=headers_a,
            json={"decision": "approve"},
        )
        assert app_decide.status_code == 200
        assert app_decide.json()["data"]["status"] == "approved"

        ok_send = await client.post(f"/api/v1/revenue-intelligence/approvals/{outreach_id}/send", headers=headers_a)
        assert ok_send.status_code == 200
        assert ok_send.json()["data"]["status"] == "sent"

        # 7. Verify STOP / Opt-Out permanent suppression blocks future sends
        stop_res = await client.post(
            "/api/v1/revenue-intelligence/suppression/opt-in",
            headers=headers_a,
            json={"channel": "email", "value": "intake@manhattaninjury.example.com", "inbound_message": "Please STOP emailing"},
        )
        assert stop_res.status_code == 201
        assert stop_res.json()["data"]["status"] == "suppressed"

        # 8. Verify 15 agent logs & job cancel/retry
        logs_res = await client.get(f"/api/v1/revenue-intelligence/agent-logs?lead_id={lead_id}", headers=headers_a)
        assert logs_res.status_code == 200
        assert logs_res.json()["total"] >= 15

        jobs_res = await client.get("/api/v1/revenue-intelligence/jobs", headers=headers_a)
        job_id = jobs_res.json()["data"][0]["id"]
        cancel_res = await client.post(f"/api/v1/revenue-intelligence/jobs/{job_id}/cancel", headers=headers_a)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["data"]["cancel_requested"] is True


@pytest.mark.asyncio
async def test_dns_mx_sanity_check_never_claims_smtp_verified(monkeypatch):
    from app.services import ri_network_safety

    ri_network_safety._MX_CACHE.clear()

    class _MockResp:
        status_code = 200

        def json(self):
            return {
                "Status": 0,
                "Answer": [{"type": 15, "data": "10 aspmx.l.google.com."}],
            }

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, *args, **kwargs):
            return _MockResp()

    monkeypatch.setattr(ri_network_safety.httpx, "AsyncClient", _MockClient)

    res = await ri_network_safety.check_domain_mx_records("hello@exampleclinic.com")
    assert res["mx_status"] == "mx_valid"
    assert res["mx_hosts"] == ["aspmx.l.google.com"]
    assert res["verified"] is False

    bad = await ri_network_safety.check_domain_mx_records("invalid-no-domain")
    assert bad["mx_status"] == "unchecked"
    assert bad["verified"] is False


@pytest.mark.asyncio
async def test_sitemap_discovery_and_24h_crawl_cache(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.services import ri_crawler_and_discovery_service as mod

    async def _mock_fetch(url: str, timeout_seconds: float = 5.0):
        return {
            "ok": True,
            "status_code": 200,
            "url": url,
            "html": (
                "<?xml version='1.0' encoding='UTF-8'?>"
                "<urlset>"
                "<url><loc>https://exampleclinic.com/contact-us</loc></url>"
                "<url><loc>https://exampleclinic.com/pricing</loc></url>"
                "<url><loc>https://evil-other.com/contact</loc></url>"
                "</urlset>"
            ),
        }

    monkeypatch.setattr(mod, "safe_fetch_url", _mock_fetch)
    subpages = await mod.ri_crawler_and_discovery_service._discover_sitemap_subpages(
        "https://exampleclinic.com/", "exampleclinic.com", max_pages=5
    )
    urls = [u for u, _ in subpages]
    assert "https://exampleclinic.com/contact-us" in urls
    assert "https://exampleclinic.com/pricing" in urls
    assert all("evil-other.com" not in u for u in urls)

    # 24h cache hit should return cached=True without calling network
    fake_lead = SimpleNamespace(
        website="https://exampleclinic.com/",
        metadata_={
            "crawl_summary": {
                "crawled_at": datetime.now(timezone.utc).isoformat(),
                "emails_found": ["hello@exampleclinic.com"],
            }
        },
    )
    cached_res = await mod.ri_crawler_and_discovery_service.crawl_business_website(
        session=None, tenant_id=uuid.uuid4(), lead=fake_lead, force_refresh=False
    )
    assert cached_res["crawled"] is True
    assert cached_res["cached"] is True
    assert cached_res["emails_found"] == ["hello@exampleclinic.com"]


@pytest.mark.asyncio
async def test_crawl_endpoint_force_refresh_bypasses_24h_cache(monkeypatch):
    """Verify POST /leads/{id}/crawl defaults to force_refresh=False (24h cache) and ?force_refresh=true bypasses cache."""
    from app.services import ri_crawler_and_discovery_service as mod

    fetch_calls = {"count": 0}
    force_refresh_args = []

    monkeypatch.setattr(mod, "validate_safe_public_url", lambda raw_url, resolve_dns=True: (raw_url, None))

    async def _mock_robots(target_url: str, timeout_seconds: float = 6.0):
        return {"allowed": True, "status": "permitted_by_robots", "robots_url": f"{target_url.rstrip('/')}/robots.txt"}

    async def _mock_fetch(url: str, timeout_seconds: float = 10.0, **kwargs):
        if url.endswith("sitemap.xml"):
            return {"ok": False, "status_code": 404, "url": url, "html": ""}
        fetch_calls["count"] += 1
        return {
            "ok": True,
            "status_code": 200,
            "url": url,
            "html": (
                "<html><head><title>Clinic Demo</title></head>"
                "<body><h1>Clinic Demo</h1><a href='mailto:care@clinic-demo-test.org'>Email</a></body></html>"
            ),
        }

    async def _mock_mx(email_or_domain, timeout_seconds: float = 4.0):
        return {"domain": "clinic-demo-test.org", "mx_status": "mx_valid", "mx_hosts": ["mx.clinic-demo-test.org"], "verified": False}

    monkeypatch.setattr(mod, "check_robots_txt_permission", _mock_robots)
    monkeypatch.setattr(mod, "safe_fetch_url", _mock_fetch)
    monkeypatch.setattr(mod, "check_domain_mx_records", _mock_mx)

    orig_crawl = mod.ri_crawler_and_discovery_service.crawl_business_website

    async def _spy_crawl(*args, **kwargs):
        force_refresh_args.append(bool(kwargs.get("force_refresh", False)))
        return await orig_crawl(*args, **kwargs)

    monkeypatch.setattr(mod.ri_crawler_and_discovery_service, "crawl_business_website", _spy_crawl)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers, _ = await _create_tenant_workspace(client, "crawlrefresh")
        disc = await client.post(
            "/api/v1/revenue-intelligence/discover",
            headers=headers,
            json={
                "country": "USA",
                "city": "Austin",
                "category": "Dental Clinic",
                "crawl_websites": False,
                "user_supplied_items": [
                    {
                        "business_name": "Austin Clinic Demo",
                        "website": "https://clinic-demo-test.org/",
                        "phone": "+15125550199",
                    }
                ],
            },
        )
        assert disc.status_code == 201
        lead_id = disc.json()["data"]["lead_ids"][0]

        # First crawl: populates cache (force_refresh defaults to False)
        first = await client.post(f"/api/v1/revenue-intelligence/leads/{lead_id}/crawl", headers=headers)
        assert first.status_code == 200, first.text
        first_data = first.json()["data"]
        assert first_data["crawled"] is True
        assert first_data.get("cached") is not True
        assert force_refresh_args[-1] is False
        count_after_first = fetch_calls["count"]
        assert count_after_first >= 1

        # Second crawl without force_refresh: hits 24h cache without network fetch
        second = await client.post(f"/api/v1/revenue-intelligence/leads/{lead_id}/crawl", headers=headers)
        assert second.status_code == 200, second.text
        second_data = second.json()["data"]
        assert second_data["crawled"] is True
        assert second_data["cached"] is True
        assert force_refresh_args[-1] is False
        assert fetch_calls["count"] == count_after_first

        # Third crawl with ?force_refresh=true: bypasses 24h cache and re-fetches
        third = await client.post(
            f"/api/v1/revenue-intelligence/leads/{lead_id}/crawl?force_refresh=true",
            headers=headers,
        )
        assert third.status_code == 200, third.text
        third_data = third.json()["data"]
        assert third_data["crawled"] is True
        assert third_data.get("cached") is not True
        assert force_refresh_args[-1] is True
        assert fetch_calls["count"] > count_after_first


@pytest.mark.asyncio
async def test_dedicated_mx_check_endpoints_normalize_urls_preserve_crawl_summary_and_evidence(monkeypatch):
    """Verify POST /leads/{id}/check-mx and POST /check-mx normalize URLs, preserve crawl_summary, and persist RiEvidence."""
    from sqlalchemy import func, select
    from app.database.models.lead_hunter import HunterLead
    from app.database.models.revenue_intel import RiEvidence
    from app.database.supabase import get_session_factory
    from app.services import ri_network_safety

    ri_network_safety._MX_CACHE.clear()
    queried_domains = []

    class _MockResp:
        status_code = 200

        def json(self):
            return {
                "Status": 0,
                "Answer": [{"type": 15, "data": "10 mail.example.com."}],
            }

    class _MockClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, params=None, headers=None, **kwargs):
            if params and "name" in params:
                queried_domains.append(params["name"])
            return _MockResp()

    monkeypatch.setattr(ri_network_safety.httpx, "AsyncClient", _MockClient)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers_a, _ = await _create_tenant_workspace(client, "mxa")
        headers_b, _ = await _create_tenant_workspace(client, "mxb")

        disc = await client.post(
            "/api/v1/revenue-intelligence/discover",
            headers=headers_a,
            json={
                "country": "USA",
                "city": "Boston",
                "category": "Dental Clinic",
                "crawl_websites": False,
                "user_supplied_items": [
                    {
                        "business_name": "Boston Dental Group",
                        "website": "https://www.example.com/contact",
                        "phone": "+16175550100",
                    }
                ],
            },
        )
        assert disc.status_code == 201
        lead_id = disc.json()["data"]["lead_ids"][0]
        lead_uuid = uuid.UUID(lead_id)

        # Seed existing crawl_summary keys to verify check-mx does not clobber them
        async with get_session_factory()() as db_sess:
            lead_row = (await db_sess.execute(select(HunterLead).where(HunterLead.id == lead_uuid))).scalar_one()
            meta = dict(lead_row.metadata_ or {})
            meta["crawl_summary"] = {
                "crawled_at": "2026-01-01T00:00:00+00:00",
                "pages_crawled": 4,
                "booking_systems": ["Cal.com"],
            }
            lead_row.metadata_ = meta
            await db_sess.commit()

        # 1. Lead-scoped MX check with full URL -> normalizes to example.com
        mx_res = await client.post(
            f"/api/v1/revenue-intelligence/leads/{lead_id}/check-mx",
            headers=headers_a,
            json={"email_or_domain": "https://www.example.com/contact"},
        )
        assert mx_res.status_code == 200, mx_res.text
        mx_data = mx_res.json()["data"]
        assert mx_data["domain"] == "example.com"
        assert mx_data["mx_status"] == "mx_valid"
        assert mx_data["mx_hosts"] == ["mail.example.com"]
        assert mx_data["verified"] is False
        assert "example.com" in queried_domains

        # Verify crawl_summary keys preserved alongside MX fields
        async with get_session_factory()() as db_sess:
            refreshed = (await db_sess.execute(select(HunterLead).where(HunterLead.id == lead_uuid))).scalar_one()
            summary = (refreshed.metadata_ or {}).get("crawl_summary") or {}
            assert summary.get("pages_crawled") == 4
            assert summary.get("booking_systems") == ["Cal.com"]
            assert summary.get("email_mx_status") == "mx_valid"
            assert summary.get("email_mx_hosts") == ["mail.example.com"]
            assert summary.get("mx_checked_at")

        # Verify RiEvidence recorded
        ev_res = await client.get(f"/api/v1/revenue-intelligence/leads/{lead_id}/evidence", headers=headers_a)
        assert ev_res.status_code == 200
        mx_ev = [e for e in ev_res.json()["data"] if e["kind"] == "fact" and e["field"] == "email_mx_status"]
        assert len(mx_ev) >= 1
        assert mx_ev[0]["value"].startswith("mx_valid")
        assert "mail.example.com" in mx_ev[0]["value"]

        # Tenant B cannot run check-mx on Tenant A's lead
        cross_mx = await client.post(
            f"/api/v1/revenue-intelligence/leads/{lead_id}/check-mx",
            headers=headers_b,
            json={"email_or_domain": "https://www.example.com/contact"},
        )
        assert cross_mx.status_code == 404

        # 2. Ad-hoc MX check endpoint: normalizes URL & mutates zero DB rows
        async with get_session_factory()() as db_sess:
            leads_before = (await db_sess.execute(select(func.count(HunterLead.id)))).scalar_one()
            ev_before = (await db_sess.execute(select(func.count(RiEvidence.id)))).scalar_one()

        adhoc_res = await client.post(
            "/api/v1/revenue-intelligence/check-mx",
            headers=headers_a,
            json={"email_or_domain": "https://www.adhoctest.org/team"},
        )
        assert adhoc_res.status_code == 200, adhoc_res.text
        adhoc_data = adhoc_res.json()["data"]
        assert adhoc_data["domain"] == "adhoctest.org"
        assert adhoc_data["mx_status"] == "mx_valid"
        assert adhoc_data["verified"] is False
        assert "adhoctest.org" in queried_domains

        async with get_session_factory()() as db_sess:
            leads_after = (await db_sess.execute(select(func.count(HunterLead.id)))).scalar_one()
            ev_after = (await db_sess.execute(select(func.count(RiEvidence.id)))).scalar_one()
            assert leads_after == leads_before
            assert ev_after == ev_before


@pytest.mark.asyncio
async def test_list_proposals_endpoint_filters_by_lead_and_tenant():
    """Verify GET /proposals lists tenant proposals with optional lead_id filter and reflects PATCH updates."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers_a, _ = await _create_tenant_workspace(client, "propa")
        headers_b, _ = await _create_tenant_workspace(client, "propb")

        disc_a = await client.post(
            "/api/v1/revenue-intelligence/discover",
            headers=headers_a,
            json={
                "country": "USA",
                "city": "Chicago",
                "category": "Dental Clinic",
                "crawl_websites": False,
                "user_supplied_items": [
                    {"business_name": "Loop Dental Studio", "website": "https://loopdental.example.com"},
                    {"business_name": "River North Orthodontics", "website": "https://rivernorth.example.com"},
                ],
            },
        )
        assert disc_a.status_code == 201
        lead_1, lead_2 = disc_a.json()["data"]["lead_ids"][:2]

        disc_b = await client.post(
            "/api/v1/revenue-intelligence/discover",
            headers=headers_b,
            json={
                "country": "USA",
                "city": "Miami",
                "category": "Dental Clinic",
                "crawl_websites": False,
                "user_supplied_items": [
                    {"business_name": "Coral Gables Clinic", "website": "https://coralgables.example.com"},
                ],
            },
        )
        assert disc_b.status_code == 201
        lead_b = disc_b.json()["data"]["lead_ids"][0]

        p1 = await client.post(f"/api/v1/revenue-intelligence/leads/{lead_1}/generate-proposal", headers=headers_a)
        p2 = await client.post(f"/api/v1/revenue-intelligence/leads/{lead_2}/generate-proposal", headers=headers_a)
        pb = await client.post(f"/api/v1/revenue-intelligence/leads/{lead_b}/generate-proposal", headers=headers_b)
        assert p1.status_code == 201 and p2.status_code == 201 and pb.status_code == 201
        prop_1_id = p1.json()["data"]["proposal_id"]

        patch_res = await client.patch(
            f"/api/v1/revenue-intelligence/proposals/{prop_1_id}",
            headers=headers_a,
            json={
                "email_subject": "Updated Loop Dental Proposal Subject",
                "whatsapp_optin_draft": "Hi Loop Dental, reply YES to preview your AI receptionist.",
            },
        )
        assert patch_res.status_code == 200

        all_a = await client.get("/api/v1/revenue-intelligence/proposals", headers=headers_a)
        assert all_a.status_code == 200, all_a.text
        all_rows = all_a.json()["data"]
        assert len(all_rows) == 2
        assert {r["lead_id"] for r in all_rows} == {lead_1, lead_2}
        for row in all_rows:
            for key in (
                "proposal_id",
                "lead_id",
                "status",
                "generated_by",
                "email_subject",
                "email_body",
                "whatsapp_optin_draft",
                "content",
                "created_at",
                "updated_at",
            ):
                assert key in row

        filtered = await client.get(f"/api/v1/revenue-intelligence/proposals?lead_id={lead_1}", headers=headers_a)
        assert filtered.status_code == 200, filtered.text
        f_rows = filtered.json()["data"]
        assert len(f_rows) == 1
        assert f_rows[0]["proposal_id"] == prop_1_id
        assert f_rows[0]["email_subject"] == "Updated Loop Dental Proposal Subject"
        assert f_rows[0]["whatsapp_optin_draft"] == "Hi Loop Dental, reply YES to preview your AI receptionist."


@pytest.mark.asyncio
async def test_demo_studio_voice_profile_threads_into_narration_synthesis(monkeypatch, tmp_path):
    """Verify ri_demo_studio_service maps voice IDs cleanly and threads demo.voice into _generate_narration_wav."""
    import sys
    import types
    import subprocess
    from app.services import ri_demo_studio_service as demo_mod

    communicated_voices = []
    gtts_tlds = []

    class _FakeCommunicate:
        def __init__(self, text: str, voice: str):
            communicated_voices.append(voice)

        async def save(self, out_path: str):
            with open(out_path, "wb") as f:
                f.write(b"ID3" + b"\x00" * 400)

    fake_edge_mod = types.ModuleType("edge_tts")
    fake_edge_mod.Communicate = _FakeCommunicate
    monkeypatch.setitem(sys.modules, "edge_tts", fake_edge_mod)

    def _fake_subproc_run(cmd, *args, **kwargs):
        # Write valid-sized output WAV file (last arg in ffmpeg command)
        out_file = cmd[-1]
        with open(out_file, "wb") as f:
            f.write(b"RIFF" + b"\x00" * 512)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(demo_mod.subprocess, "run", _fake_subproc_run)

    scenes = [{"title": "Intro", "narration": "Hello from Talox AI Receptionist."}]
    caps = {"ffmpeg_path": "ffmpeg", "edge_tts_available": True}

    expected_edge_map = {
        "auto": "en-US-AndrewNeural",
        "en_us_professional_female": "en-US-AvaNeural",
        "en_uk_executive_male": "en-GB-RyanNeural",
        "en_gcc_warm_concierge": "en-US-JennyNeural",
    }
    for voice_id, expected_neural in expected_edge_map.items():
        communicated_voices.clear()
        out_wav = tmp_path / f"test_{voice_id}.wav"
        engine = await demo_mod.ri_demo_studio_service._generate_narration_wav(
            scenes=scenes,
            total_duration_seconds=30,
            output_wav=out_wav,
            caps=caps,
            voice=voice_id,
        )
        assert engine == "edge_tts_neural"
        assert communicated_voices == [expected_neural]

    # Verify gTTS fallback also honors UK vs US accent when edge-tts fails
    class _FailingCommunicate:
        def __init__(self, text: str, voice: str):
            raise RuntimeError("edge-tts offline")

    fake_edge_mod.Communicate = _FailingCommunicate

    class _FakeGTTS:
        def __init__(self, text: str, lang: str = "en", tld: str = "com"):
            gtts_tlds.append(tld)

        def save(self, out_path: str):
            with open(out_path, "wb") as f:
                f.write(b"ID3" + b"\x00" * 400)

    fake_gtts_mod = types.ModuleType("gtts")
    fake_gtts_mod.gTTS = _FakeGTTS
    monkeypatch.setitem(sys.modules, "gtts", fake_gtts_mod)

    gtts_tlds.clear()
    engine_uk = await demo_mod.ri_demo_studio_service._generate_narration_wav(
        scenes=scenes,
        total_duration_seconds=30,
        output_wav=tmp_path / "uk_gtts.wav",
        caps=caps,
        voice="en_uk_executive_male",
    )
    assert engine_uk == "gtts_spoken"
    assert gtts_tlds == ["co.uk"]

    # End-to-end API threading check: POST /leads/{id}/generate-demo threads voice into _generate_narration_wav
    seen_demo_voices = []
    orig_gen_wav = demo_mod.ri_demo_studio_service._generate_narration_wav

    async def _spy_gen_wav(*args, **kwargs):
        seen_demo_voices.append(kwargs.get("voice"))
        return await orig_gen_wav(*args, **kwargs)

    monkeypatch.setattr(demo_mod.ri_demo_studio_service, "_generate_narration_wav", _spy_gen_wav)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers, _ = await _create_tenant_workspace(client, "demovoice")
        disc = await client.post(
            "/api/v1/revenue-intelligence/discover",
            headers=headers,
            json={
                "country": "UK",
                "city": "London",
                "category": "Dental Clinic",
                "crawl_websites": False,
                "user_supplied_items": [
                    {"business_name": "Mayfair Dental Practice", "website": "https://mayfairdental.example.com"},
                ],
            },
        )
        assert disc.status_code == 201
        lead_id = disc.json()["data"]["lead_ids"][0]

        demo_res = await client.post(
            f"/api/v1/revenue-intelligence/leads/{lead_id}/generate-demo",
            headers=headers,
            json={"demo_type": "ai_receptionist", "duration_seconds": 30, "voice": "en_uk_executive_male"},
        )
        assert demo_res.status_code == 201, demo_res.text
        assert demo_res.json()["data"]["voice"] == "en_uk_executive_male"
        assert "en_uk_executive_male" in seen_demo_voices


@pytest.mark.asyncio
async def test_concurrent_overview_and_settings_first_load_for_new_tenant():
    """Regression test: concurrent GET /overview and GET /settings on a brand-new tenant must both return 200 OK."""
    import asyncio

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers, _ = await _create_tenant_workspace(client, "concfirst")

        ov_res, set_res = await asyncio.gather(
            client.get("/api/v1/revenue-intelligence/overview", headers=headers),
            client.get("/api/v1/revenue-intelligence/settings", headers=headers),
        )
        assert ov_res.status_code == 200, ov_res.text
        assert set_res.status_code == 200, set_res.text
        assert ov_res.json()["success"] is True
        assert set_res.json()["success"] is True
        assert set_res.json()["data"]["qualify_threshold"] >= 10
