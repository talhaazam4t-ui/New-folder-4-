"""Tests for the Native Cold Email Outreach & Sending Pipeline (Phase 3)."""

import uuid

import pytest
from app.config import settings
from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import RiOutreachItem
from app.database.supabase import get_session_factory
from app.main import app
from app.services.cold_email_outreach_service import (
    _NEXT_ALLOWED_SEND_AT,
    generate_unsubscribe_token,
)
from httpx import ASGITransport, AsyncClient


async def _create_tenant_workspace(client: AsyncClient, tag: str) -> tuple[dict, uuid.UUID]:
    email = f"cold_{tag}_{uuid.uuid4().hex[:6]}@example.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": f"Cold {tag}"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    t_res = await client.post(
        "/api/v1/tenants",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": f"Cold WS {tag}",
            "slug": f"cold-{tag}-{uuid.uuid4().hex[:6]}",
            "industry": "Clinics / Hospitals",
        },
    )
    assert t_res.status_code in (200, 201)
    body = t_res.json()
    tid = uuid.UUID(body["id"] if "id" in body else body["data"]["id"])
    return {"Authorization": f"Bearer {token}", "X-Tenant-ID": str(tid)}, tid


async def _seed_email_draft(
    tenant_id: uuid.UUID,
    *,
    recipient: str = "prospect@example.com",
    status: str = "pending_approval",
) -> tuple[uuid.UUID, uuid.UUID]:
    factory = get_session_factory()
    async with factory() as session:
        lead = HunterLead(
            tenant_id=tenant_id,
            business_name=f"Clinic {uuid.uuid4().hex[:6]}",
            country="USA",
            city="New York",
            category="Dental Clinic",
            email=recipient,
        )
        session.add(lead)
        await session.flush()

        item = RiOutreachItem(
            tenant_id=tenant_id,
            lead_id=lead.id,
            channel="email",
            recipient=recipient,
            subject="Complimentary 24/7 AI Receptionist Audit",
            body="Hello team,\n\nSharing a quick complimentary audit.",
            status=status,
        )
        session.add(item)
        await session.commit()
        return lead.id, item.id


@pytest.mark.asyncio
async def test_cold_email_hitl_enforcement_and_dry_run_flow(monkeypatch):
    monkeypatch.setattr(settings, "email_dry_run", True)
    _NEXT_ALLOWED_SEND_AT.clear()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers_a, tenant_a = await _create_tenant_workspace(client, "hitl")
        _, item_id = await _seed_email_draft(tenant_a, recipient="clinic1@example.com", status="pending_approval")

        # Unapproved draft must NOT be picked up by the sender worker
        unapproved_tick = await client.post(
            "/api/v1/revenue-intelligence/outreach/process-queue?ignore_jitter=true",
            headers=headers_a,
        )
        assert unapproved_tick.status_code == 200
        assert unapproved_tick.json()["data"]["sent"] == 0

        # Human approves & queues the draft
        queue_res = await client.post(
            "/api/v1/revenue-intelligence/outreach/approve-queue",
            headers=headers_a,
            json={"item_ids": [str(item_id)]},
        )
        assert queue_res.status_code == 200
        assert queue_res.json()["data"]["queued_count"] == 1

        # Process queue sends 1 DRY_RUN email
        tick_res = await client.post(
            "/api/v1/revenue-intelligence/outreach/process-queue?ignore_jitter=true",
            headers=headers_a,
        )
        assert tick_res.status_code == 200
        assert tick_res.json()["data"]["sent"] == 1
        assert tick_res.json()["data"]["dry_run_sent"] == 1

        stats_res = await client.get("/api/v1/revenue-intelligence/outreach/stats", headers=headers_a)
        assert stats_res.status_code == 200
        stats = stats_res.json()["data"]
        assert stats["sent_today"] == 1
        assert stats["dry_run"] is True

        app_res = await client.get("/api/v1/revenue-intelligence/approvals", headers=headers_a)
        assert app_res.status_code == 200
        cards = app_res.json()["data"]
        card = next(c for c in cards if c["id"] == str(item_id))
        assert card["status"] == "sent"
        assert card["is_dry_run"] is True
        assert str(card["provider_message_id"] or "").startswith("dryrun_")


@pytest.mark.asyncio
async def test_cold_email_cross_tenant_isolation():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        _, tenant_a = await _create_tenant_workspace(client, "isoa")
        headers_b, _ = await _create_tenant_workspace(client, "isob")
        _, item_id = await _seed_email_draft(tenant_a, recipient="victim@example.com")

        cross_res = await client.post(
            "/api/v1/revenue-intelligence/outreach/approve-queue",
            headers=headers_b,
            json={"item_ids": [str(item_id)]},
        )
        assert cross_res.status_code == 404


@pytest.mark.asyncio
async def test_cold_email_hmac_unsubscribe_and_opt_out_guard(monkeypatch):
    monkeypatch.setattr(settings, "email_dry_run", True)
    _NEXT_ALLOWED_SEND_AT.clear()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers_a, tenant_a = await _create_tenant_workspace(client, "unsub")
        target_email = "optout@example.com"
        lead_id, item1_id = await _seed_email_draft(tenant_a, recipient=target_email, status="draft")

        # Queue item1 before unsubscribe
        q1 = await client.post(
            "/api/v1/revenue-intelligence/outreach/approve-queue",
            headers=headers_a,
            json={"item_ids": [str(item1_id)]},
        )
        assert q1.status_code == 200
        assert q1.json()["data"]["queued_count"] == 1

        # Invalid token must be rejected
        bad_unsub = await client.get(
            "/api/v1/revenue-intelligence/outreach/unsubscribe?token=invalid.tamperedtoken123"
        )
        assert bad_unsub.status_code == 400

        # Valid HMAC token unsubscribes and cancels remaining queued draft
        token = generate_unsubscribe_token(tenant_a, lead_id, target_email)
        good_unsub = await client.get(
            f"/api/v1/revenue-intelligence/outreach/unsubscribe?token={token}"
        )
        assert good_unsub.status_code == 200
        assert "You are unsubscribed" in good_unsub.text

        # Creating a new draft for the opted-out email cannot be queued
        _, item2_id = await _seed_email_draft(tenant_a, recipient=target_email, status="draft")
        q2 = await client.post(
            "/api/v1/revenue-intelligence/outreach/approve-queue",
            headers=headers_a,
            json={"item_ids": [str(item2_id)]},
        )
        assert q2.status_code == 200
        assert str(item2_id) in q2.json()["data"]["opted_out_ids"]
        assert q2.json()["data"]["queued_count"] == 0


@pytest.mark.asyncio
async def test_cold_email_daily_cap_enforcement(monkeypatch):
    monkeypatch.setattr(settings, "email_dry_run", True)
    monkeypatch.setattr(settings, "daily_email_limit", 1)
    _NEXT_ALLOWED_SEND_AT.clear()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers_a, tenant_a = await _create_tenant_workspace(client, "cap")
        _, item1_id = await _seed_email_draft(tenant_a, recipient="cap1@example.com")
        _, item2_id = await _seed_email_draft(tenant_a, recipient="cap2@example.com")

        q_res = await client.post(
            "/api/v1/revenue-intelligence/outreach/approve-queue",
            headers=headers_a,
            json={"item_ids": [str(item1_id), str(item2_id)]},
        )
        assert q_res.status_code == 200
        assert q_res.json()["data"]["queued_count"] == 2

        t1 = await client.post(
            "/api/v1/revenue-intelligence/outreach/process-queue?ignore_jitter=true",
            headers=headers_a,
        )
        assert t1.status_code == 200
        assert t1.json()["data"]["sent"] == 1

        t2 = await client.post(
            "/api/v1/revenue-intelligence/outreach/process-queue?ignore_jitter=true",
            headers=headers_a,
        )
        assert t2.status_code == 200
        assert t2.json()["data"]["sent"] == 0
        assert t2.json()["data"]["deferred"] >= 1
