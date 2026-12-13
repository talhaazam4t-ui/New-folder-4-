"""Dual-client Supabase PostgREST wrapper for Voice OS.

User requests use the authenticated user's JWT with SUPABASE_ANON_KEY so PostgreSQL
Row-Level Security (RLS) is enforced on every query. Server-only webhooks,
inbound DID lookup, and verified super_admin tasks use SUPABASE_SERVICE_ROLE_KEY.
"""

from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException, status

from app.voice_os.core.config import get_voice_os_settings


class SupabaseRestClient:
    """Lightweight async PostgREST + Auth Admin HTTP client."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        bearer_token: str,
        *,
        is_service_client: bool = False,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.bearer_token = bearer_token
        self.is_service_client = is_service_client

    def _headers(self, prefer: Optional[str] = None) -> Dict[str, str]:
        headers = {
            "apikey": self.api_key,
            "Content-Type": "application/json",
        }
        if self.bearer_token and not self.bearer_token.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _raise_for_postgrest(self, resp: httpx.Response) -> None:
        if resp.status_code < 400:
            return
        try:
            body = resp.json()
            message = body.get("message") or body.get("error_description") or resp.text
        except Exception:
            message = resp.text or f"Supabase error {resp.status_code}"
        if resp.status_code == 401 and self.is_service_client:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "code": "SUPABASE_SERVICE_KEY_INVALID",
                    "message": f"Supabase service-role authentication failed: {message}",
                },
            )
        if resp.status_code in (401, 403):
            raise HTTPException(
                status_code=resp.status_code,
                detail={"code": "SUPABASE_AUTH_OR_RLS_DENIED", "message": message},
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY if resp.status_code >= 500 else resp.status_code,
            detail={"code": "SUPABASE_QUERY_ERROR", "message": message},
        )

    async def select(
        self,
        table: str,
        *,
        columns: str = "*",
        filters: Optional[Dict[str, str]] = None,
        order: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Query rows from a PostgREST table with optional equality/operator filters."""
        params: Dict[str, Any] = {"select": columns}
        if filters:
            for col, expr in filters.items():
                params[col] = expr if any(expr.startswith(p) for p in ("eq.", "neq.", "gt.", "gte.", "lt.", "lte.", "in.", "is.", "ilike.")) else f"eq.{expr}"
        if order:
            params["order"] = order
        if limit is not None:
            params["limit"] = str(limit)
        if offset is not None:
            params["offset"] = str(offset)

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers(),
                params=params,
            )
        self._raise_for_postgrest(resp)
        data = resp.json()
        return data if isinstance(data, list) else []

    async def select_one(
        self,
        table: str,
        *,
        columns: str = "*",
        filters: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Return the first matching row or None."""
        rows = await self.select(table, columns=columns, filters=filters, limit=1)
        return rows[0] if rows else None

    async def insert(self, table: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a row and return the created representation."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers(prefer="return=representation"),
                json=payload,
            )
        self._raise_for_postgrest(resp)
        data = resp.json()
        if isinstance(data, list) and data:
            return data[0]
        return data if isinstance(data, dict) else payload

    async def update(
        self,
        table: str,
        payload: Dict[str, Any],
        *,
        filters: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        """Update rows matching filters and return updated representations."""
        params = {
            col: (expr if any(expr.startswith(p) for p in ("eq.", "neq.", "in.", "is.")) else f"eq.{expr}")
            for col, expr in filters.items()
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers(prefer="return=representation"),
                params=params,
                json=payload,
            )
        self._raise_for_postgrest(resp)
        data = resp.json()
        return data if isinstance(data, list) else []

    async def delete(self, table: str, *, filters: Dict[str, str]) -> List[Dict[str, Any]]:
        """Delete rows matching filters and return deleted rows."""
        params = {
            col: (expr if any(expr.startswith(p) for p in ("eq.", "neq.", "in.", "is.")) else f"eq.{expr}")
            for col, expr in filters.items()
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.delete(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers(prefer="return=representation"),
                params=params,
            )
        self._raise_for_postgrest(resp)
        data = resp.json()
        return data if isinstance(data, list) else []

    async def rpc(self, fn_name: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Invoke a PostgreSQL RPC function via PostgREST."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/rpc/{fn_name}",
                headers=self._headers(),
                json=params or {},
            )
        self._raise_for_postgrest(resp)
        return resp.json()

    async def health_check(self) -> Dict[str, Any]:
        """Check PostgREST reachability against vos_tenant_configs head."""
        if not self.base_url or "mock-project.supabase.co" in self.base_url:
            return {"ok": False, "configured": False, "detail": "SUPABASE_URL not configured"}
        if not self.api_key or self.api_key in ("mock-service-role-key", "mock-anon-key"):
            return {"ok": False, "configured": False, "detail": "SUPABASE_SERVICE_ROLE_KEY not configured"}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{self.base_url}/rest/v1/vos_tenant_configs",
                    headers=self._headers(),
                    params={"select": "id", "limit": "1"},
                )
            return {
                "ok": resp.status_code < 400,
                "configured": True,
                "status_code": resp.status_code,
            }
        except Exception as exc:
            return {"ok": False, "configured": True, "detail": str(exc)}


def get_user_supabase_client(jwt_token: str) -> SupabaseRestClient:
    """Return an RLS-enforced Supabase REST client scoped to the authenticated user JWT."""
    cfg = get_voice_os_settings()
    return SupabaseRestClient(
        base_url=cfg.supabase_url,
        api_key=cfg.supabase_anon_key,
        bearer_token=jwt_token,
        is_service_client=False,
    )


def get_service_supabase_client() -> SupabaseRestClient:
    """Return a privileged service-role Supabase client (webhooks & verified super_admin only)."""
    cfg = get_voice_os_settings()
    return SupabaseRestClient(
        base_url=cfg.supabase_url,
        api_key=cfg.supabase_service_role_key,
        bearer_token=cfg.supabase_service_role_key,
        is_service_client=True,
    )
