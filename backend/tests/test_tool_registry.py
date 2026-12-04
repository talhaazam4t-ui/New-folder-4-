"""Tests for Phase 3: Controlled Tool Registry & Outside-the-LLM Guardrails."""

import asyncio
import uuid

import pytest
from app.core.exceptions import PermissionDeniedError, TaloxException, TenantIsolationError
from app.core.tool_registry import ControlledToolRegistry, ToolSpec
from app.main import app
from httpx import ASGITransport, AsyncClient


async def _create_workspace_headers(client: AsyncClient, tag: str) -> tuple[dict, uuid.UUID]:
    email = f"tool_{tag}_{uuid.uuid4().hex[:6]}@example.com"
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": f"Tool {tag}"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    t_res = await client.post(
        "/api/v1/tenants",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": f"Tool WS {tag}", "slug": f"tool-{tag}-{uuid.uuid4().hex[:6]}", "industry": "General"},
    )
    assert t_res.status_code in (200, 201)
    body = t_res.json()
    tid = uuid.UUID(body["id"] if "id" in body else body["data"]["id"])
    return {"Authorization": f"Bearer {token}", "X-Tenant-ID": str(tid)}, tid


@pytest.mark.asyncio
async def test_tool_registry_api_allowlist_and_cross_tenant_isolation():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers_a, tenant_a = await _create_workspace_headers(client, "a")
        _, tenant_b = await _create_workspace_headers(client, "b")

        reg_res = await client.get("/api/v1/tools/registry", headers=headers_a)
        assert reg_res.status_code == 200
        tools = reg_res.json()["data"]["tools"]
        categories = {t["category"] for t in tools}
        assert {"whatsapp", "retell", "lead_generation", "crm_booking"}.issubset(categories)

        # Cross-tenant execution must be denied even if requested in payload
        cross_res = await client.post(
            "/api/v1/tools/whatsapp.fetch_conversations/authorize-check",
            headers=headers_a,
            json={"target_tenant_id": str(tenant_b)},
        )
        assert cross_res.status_code == 403

        # Disallowed by agent allowlist
        allow_res = await client.post(
            "/api/v1/tools/whatsapp.fetch_conversations/authorize-check",
            headers=headers_a,
            json={"target_tenant_id": str(tenant_a), "allowed_tools": ["crm.add_note"]},
        )
        assert allow_res.status_code == 403

        # High-risk tool requires human approval_id
        no_app = await client.post(
            "/api/v1/tools/retell.initiate_call/authorize-check",
            headers=headers_a,
            json={"target_tenant_id": str(tenant_a)},
        )
        assert no_app.status_code == 403

        with_app = await client.post(
            "/api/v1/tools/retell.initiate_call/authorize-check",
            headers=headers_a,
            json={"target_tenant_id": str(tenant_a), "approval_id": "apr-123"},
        )
        assert with_app.status_code == 200
        assert with_app.json()["data"]["authorized"] is True


@pytest.mark.asyncio
async def test_tool_registry_execution_idempotency_ratelimit_and_timeout():
    registry = ControlledToolRegistry()
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()
    actor_id = uuid.uuid4()
    calls = {"count": 0}

    async def _fast_handler(payload):
        calls["count"] += 1
        return {"echo": payload.get("msg")}

    async def _slow_handler(_payload):
        await asyncio.sleep(0.2)
        return {"ok": True}

    registry.register_tool(
        ToolSpec(
            name="test.echo",
            category="crm_booking",
            description="Echo test",
            input_schema={"msg": "string"},
            output_schema={"echo": "string"},
            required_permissions=["leads.read"],
            rate_limit_rpm=2,
            idempotent=True,
        ),
        handler=_fast_handler,
    )
    registry.register_tool(
        ToolSpec(
            name="test.slow",
            category="crm_booking",
            description="Slow test",
            input_schema={},
            output_schema={},
            required_permissions=["leads.read"],
            timeout_seconds=0.05,
        ),
        handler=_slow_handler,
    )

    # Role 'viewer' lacks permission or 'unknown' fails
    with pytest.raises(PermissionDeniedError):
        await registry.execute_tool(
            "test.echo", {"msg": "hi"},
            actor_id=actor_id, actor_role="unknown_role",
            actor_tenant_id=tenant_a, target_tenant_id=tenant_a,
        )

    # Cross-tenant blocked
    with pytest.raises(TenantIsolationError):
        await registry.execute_tool(
            "test.echo", {"msg": "hi"},
            actor_id=actor_id, actor_role="owner",
            actor_tenant_id=tenant_a, target_tenant_id=tenant_b,
        )

    # Idempotency replay does not re-run handler
    r1 = await registry.execute_tool(
        "test.echo", {"msg": "hello"},
        actor_id=actor_id, actor_role="owner",
        actor_tenant_id=tenant_a, target_tenant_id=tenant_a,
        idempotency_key="k1",
    )
    r2 = await registry.execute_tool(
        "test.echo", {"msg": "hello"},
        actor_id=actor_id, actor_role="owner",
        actor_tenant_id=tenant_a, target_tenant_id=tenant_a,
        idempotency_key="k1",
    )
    assert r1["idempotent_replay"] is False
    assert r2["idempotent_replay"] is True
    assert calls["count"] == 1

    # Rate limit enforcement (limit = 2)
    await registry.execute_tool(
        "test.echo", {"msg": "2"},
        actor_id=actor_id, actor_role="owner",
        actor_tenant_id=tenant_a, target_tenant_id=tenant_a,
    )
    with pytest.raises(TaloxException) as exc_rl:
        await registry.execute_tool(
            "test.echo", {"msg": "3"},
            actor_id=actor_id, actor_role="owner",
            actor_tenant_id=tenant_a, target_tenant_id=tenant_a,
        )
    assert exc_rl.value.status_code == 429

    # Timeout enforcement
    with pytest.raises(TaloxException) as exc_to:
        await registry.execute_tool(
            "test.slow", {},
            actor_id=actor_id, actor_role="owner",
            actor_tenant_id=tenant_a, target_tenant_id=tenant_a,
        )
    assert exc_to.value.status_code == 504
