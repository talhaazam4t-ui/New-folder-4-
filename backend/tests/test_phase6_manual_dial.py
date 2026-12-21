"""Unit tests for Phase 6 Manual Dialer API (DRY_RUN, DNC 409, E.164 400, JWT 401, cross-tenant 403, DNC upsert)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.voice_os.routers import manual_dial  # noqa: E402


def _make_app() -> FastAPI:
    app = FastAPI()
    app.include_router(manual_dial.router, prefix="/api/v1/voice-os")
    return app


def test_missing_jwt_returns_401() -> None:
    client = TestClient(_make_app())
    resp = client.post("/api/v1/voice-os/calls/manual/dial", json={"to_number": "+15125550199"})
    assert resp.status_code == 401


def test_bad_e164_returns_400(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app()
    app.dependency_overrides[manual_dial.verify_operator_jwt] = lambda: {"user_id": "u1", "tenant_id": "t1", "email": "a@b.com"}
    client = TestClient(app)
    resp = client.post("/api/v1/voice-os/calls/manual/dial", json={"to_number": "555-0199"})
    assert resp.status_code == 400


def test_dnc_returns_409_and_dry_run_simulates(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app()
    app.dependency_overrides[manual_dial.verify_operator_jwt] = lambda: {"user_id": "u1", "tenant_id": "t1", "email": "a@b.com"}
    monkeypatch.setenv("DRY_RUN", "true")

    async def fake_select(table: str, params: Dict[str, str]) -> List[Dict[str, Any]]:
        if table == "dnc_list" and "eq.+15125550100" in params.get("phone", ""):
            return [{"id": "dnc1"}]
        if table == "tenant_voice_config":
            return [{"daily_call_cap": 50, "campaigns_paused": False}]
        return []

    monkeypatch.setattr(manual_dial, "_sb_select", fake_select)
    client = TestClient(app)

    # DNC 409
    r_dnc = client.post("/api/v1/voice-os/calls/manual/dial", json={"to_number": "+15125550100"})
    assert r_dnc.status_code == 409

    # DRY_RUN simulated 200
    r_ok = client.post("/api/v1/voice-os/calls/manual/dial", json={"to_number": "+15125550199", "dial_mode": "manual_browser"})
    assert r_ok.status_code == 200
    assert r_ok.json()["dry_run"] is True
    assert r_ok.json()["simulated"] is True


def test_cross_tenant_403_and_disposition_dnc_upsert(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _make_app()
    app.dependency_overrides[manual_dial.verify_operator_jwt] = lambda: {"user_id": "u1", "tenant_id": "t1", "email": "a@b.com"}

    upserts: List[tuple[str, Dict[str, Any]]] = []

    async def fake_select(table: str, params: Dict[str, str]) -> List[Dict[str, Any]]:
        if table == "call_recordings" and "eq.call_other" in params.get("call_id", ""):
            return [{"call_id": "call_other", "tenant_id": "t_other", "remote_number": "+15125550199"}]
        if table == "call_recordings" and "eq.call_mine" in params.get("call_id", ""):
            return [{"call_id": "call_mine", "tenant_id": "t1", "remote_number": "+15125550199"}]
        return []

    async def fake_patch(table: str, params: Dict[str, str], payload: Dict[str, Any]) -> None:
        return None

    async def fake_upsert(table: str, payload: Dict[str, Any], on_conflict: str | None = None) -> None:
        upserts.append((table, payload))

    monkeypatch.setattr(manual_dial, "_sb_select", fake_select)
    monkeypatch.setattr(manual_dial, "_sb_patch", fake_patch)
    monkeypatch.setattr(manual_dial, "_sb_upsert", fake_upsert)
    client = TestClient(app)

    # Cross-tenant 403
    r_cross = client.post("/api/v1/voice-os/calls/call_other/control", json={"action": "mute"})
    assert r_cross.status_code == 403

    # Disposition='dnc' upserts dnc_list
    r_disp = client.post(
        "/api/v1/voice-os/calls/call_mine/disposition",
        json={"disposition": "dnc", "notes": "Requested removal"},
    )
    assert r_disp.status_code == 200
    assert r_disp.json()["dnc_added"] is True
    assert any(tbl == "dnc_list" and row["phone"] == "+15125550199" for tbl, row in upserts)
