"""Controlled Tool Registry & Outside-the-LLM Execution Guardrails (Phase 3).

Every agent-callable tool MUST be explicitly registered here with:
- Input & output schemas
- Required RBAC permissions (checked outside the LLM via ROLE_PERMISSIONS_MAP)
- Tenant scope & auth method
- Timeout, per-tenant RPM rate limit, idempotency, retry policy & human-approval gate
- Structured audit logging without secret leakage
"""

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence

from app.core.exceptions import PermissionDeniedError, ResourceNotFoundError, TaloxException, TenantIsolationError
from app.core.logging import logger
from app.core.permissions import ROLE_PERMISSIONS_MAP

ToolHandler = Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    category: str  # whatsapp | retell | lead_generation | crm_booking
    description: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    required_permissions: List[str]
    tenant_scoped: bool = True
    auth_method: str = "tenant_session_rbac"
    timeout_seconds: float = 15.0
    rate_limit_rpm: int = 30
    idempotent: bool = False
    requires_human_approval: bool = False
    max_retries: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)


class ControlledToolRegistry:
    """Central allowlist, RBAC verifier, rate-limiter, and audited executor for agent tools."""

    def __init__(self) -> None:
        self._specs: Dict[str, ToolSpec] = {}
        self._handlers: Dict[str, ToolHandler] = {}
        self._rate_buckets: Dict[str, List[float]] = {}
        self._idempotency_cache: Dict[str, Dict[str, Any]] = {}
        self._register_builtin_catalog()

    def register_tool(self, spec: ToolSpec, handler: Optional[ToolHandler] = None) -> None:
        self._specs[spec.name] = spec
        if handler is not None:
            self._handlers[spec.name] = handler

    def attach_handler(self, tool_name: str, handler: ToolHandler) -> None:
        if tool_name not in self._specs:
            raise ResourceNotFoundError("ToolSpec", tool_name)
        self._handlers[tool_name] = handler

    def get_spec(self, tool_name: str) -> ToolSpec:
        spec = self._specs.get(tool_name)
        if not spec:
            raise ResourceNotFoundError("ToolSpec", tool_name)
        return spec

    def list_tools(
        self,
        *,
        category: Optional[str] = None,
        role: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        role_perms = ROLE_PERMISSIONS_MAP.get((role or "").lower(), set()) if role else None
        out: List[Dict[str, Any]] = []
        for spec in self._specs.values():
            if category and spec.category != category:
                continue
            if role_perms is not None and not set(spec.required_permissions).issubset(role_perms):
                continue
            out.append(self.serialize_spec(spec))
        return out

    @staticmethod
    def serialize_spec(spec: ToolSpec) -> Dict[str, Any]:
        return {
            "name": spec.name,
            "category": spec.category,
            "description": spec.description,
            "input_schema": spec.input_schema,
            "output_schema": spec.output_schema,
            "required_permissions": list(spec.required_permissions),
            "tenant_scoped": spec.tenant_scoped,
            "auth_method": spec.auth_method,
            "timeout_seconds": spec.timeout_seconds,
            "rate_limit_rpm": spec.rate_limit_rpm,
            "idempotent": spec.idempotent,
            "requires_human_approval": spec.requires_human_approval,
            "retry_policy": {"max_retries": spec.max_retries, "backoff": "exponential"},
        }

    def check_authorization(
        self,
        tool_name: str,
        *,
        actor_role: str,
        actor_tenant_id: Optional[uuid.UUID],
        target_tenant_id: Optional[uuid.UUID],
        allowed_tools: Optional[Sequence[str]] = None,
        approval_id: Optional[str] = None,
    ) -> ToolSpec:
        """Enforce allowlist, RBAC, tenant isolation, and human approval strictly outside the LLM."""
        spec = self.get_spec(tool_name)

        if allowed_tools is not None and tool_name not in allowed_tools:
            raise PermissionDeniedError(f"Tool '{tool_name}' is not in the active agent tool allowlist.")

        role_key = (actor_role or "").strip().lower()
        granted_perms = ROLE_PERMISSIONS_MAP.get(role_key, set())
        missing = [p for p in spec.required_permissions if p not in granted_perms]
        if missing:
            raise PermissionDeniedError(
                f"Role '{role_key or 'unknown'}' lacks required permission(s) {missing} for tool '{tool_name}'."
            )

        if spec.tenant_scoped and role_key != "super_admin":
            if actor_tenant_id is None or target_tenant_id is None or actor_tenant_id != target_tenant_id:
                raise TenantIsolationError(
                    f"Cross-tenant tool execution denied for '{tool_name}'."
                )

        if spec.requires_human_approval and not (approval_id and str(approval_id).strip()):
            raise PermissionDeniedError(
                f"Human approval is mandatory before executing high-risk tool '{tool_name}'."
            )

        return spec

    def _enforce_rate_limit(self, tenant_key: str, spec: ToolSpec) -> None:
        now = time.monotonic()
        bucket_key = f"{tenant_key}:{spec.name}"
        timestamps = [ts for ts in self._rate_buckets.get(bucket_key, []) if now - ts < 60.0]
        if len(timestamps) >= spec.rate_limit_rpm:
            raise TaloxException(
                message=f"Rate limit exceeded for tool '{spec.name}' ({spec.rate_limit_rpm} rpm).",
                code="TOOL_RATE_LIMIT_EXCEEDED",
                status_code=429,
            )
        timestamps.append(now)
        self._rate_buckets[bucket_key] = timestamps

    async def execute_tool(
        self,
        tool_name: str,
        payload: Dict[str, Any],
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        actor_tenant_id: Optional[uuid.UUID],
        target_tenant_id: Optional[uuid.UUID],
        allowed_tools: Optional[Sequence[str]] = None,
        approval_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Authorize, rate-limit, deduplicate, execute with timeout, and audit-log a tool call."""
        spec = self.check_authorization(
            tool_name,
            actor_role=actor_role,
            actor_tenant_id=actor_tenant_id,
            target_tenant_id=target_tenant_id,
            allowed_tools=allowed_tools,
            approval_id=approval_id,
        )

        tenant_key = str(target_tenant_id or actor_tenant_id or "platform")
        if spec.idempotent and idempotency_key:
            idem_key = f"{tenant_key}:{tool_name}:{idempotency_key}"
            if idem_key in self._idempotency_cache:
                return {"idempotent_replay": True, **self._idempotency_cache[idem_key]}

        self._enforce_rate_limit(tenant_key, spec)

        handler = self._handlers.get(tool_name)
        if handler is None:
            raise TaloxException(
                message=f"Tool '{tool_name}' is registered in schema catalog but has no runtime handler attached.",
                code="TOOL_HANDLER_UNBOUND",
                status_code=501,
            )

        started = time.monotonic()
        try:
            result = await asyncio.wait_for(handler(payload), timeout=spec.timeout_seconds)
        except asyncio.TimeoutError:
            logger.warning(
                "Controlled tool execution timed out",
                tool=tool_name,
                tenant_id=tenant_key,
                actor_id=str(actor_id),
                timeout_seconds=spec.timeout_seconds,
            )
            raise TaloxException(
                message=f"Tool '{tool_name}' timed out after {spec.timeout_seconds}s.",
                code="TOOL_TIMEOUT",
                status_code=504,
            )

        latency_ms = round((time.monotonic() - started) * 1000, 2)
        logger.info(
            "Controlled tool executed",
            tool=tool_name,
            category=spec.category,
            tenant_id=tenant_key,
            actor_id=str(actor_id),
            actor_role=actor_role,
            latency_ms=latency_ms,
            approval_id=approval_id,
        )

        if spec.idempotent and idempotency_key:
            if len(self._idempotency_cache) > 1000:
                self._idempotency_cache.clear()
            self._idempotency_cache[f"{tenant_key}:{tool_name}:{idempotency_key}"] = result

        return {"idempotent_replay": False, "latency_ms": latency_ms, "result": result}

    def _register_builtin_catalog(self) -> None:
        specs = [
            # --- WhatsApp ---
            ToolSpec(
                name="whatsapp.send_message",
                category="whatsapp",
                description="Send a permitted WhatsApp Cloud API message using tenant-specific credentials.",
                input_schema={"to": "string (E.164)", "text": "string", "template_name": "optional string"},
                output_schema={"message_id": "string", "status": "string"},
                required_permissions=["notifications.send"],
                auth_method="tenant_oauth_token",
                rate_limit_rpm=30,
                idempotent=True,
                requires_human_approval=False,
            ),
            ToolSpec(
                name="whatsapp.fetch_conversations",
                category="whatsapp",
                description="Fetch tenant-scoped WhatsApp conversation threads.",
                input_schema={"limit": "integer"},
                output_schema={"conversations": "array"},
                required_permissions=["leads.read"],
                auth_method="tenant_session_rbac",
                rate_limit_rpm=60,
                idempotent=True,
            ),
            ToolSpec(
                name="whatsapp.fetch_message_status",
                category="whatsapp",
                description="Check delivery/read status for a tenant WhatsApp message.",
                input_schema={"message_id": "string"},
                output_schema={"status": "string"},
                required_permissions=["leads.read"],
                auth_method="tenant_oauth_token",
                rate_limit_rpm=60,
                idempotent=True,
            ),
            ToolSpec(
                name="whatsapp.assign_human_agent",
                category="whatsapp",
                description="Escalate and assign a WhatsApp thread to a human team member.",
                input_schema={"session_id": "uuid", "reason": "string"},
                output_schema={"assigned": "boolean"},
                required_permissions=["leads.update"],
                rate_limit_rpm=30,
                idempotent=True,
            ),
            ToolSpec(
                name="whatsapp.toggle_automation",
                category="whatsapp",
                description="Pause or resume approved WhatsApp automation for a tenant.",
                input_schema={"paused": "boolean"},
                output_schema={"paused": "boolean"},
                required_permissions=["integrations.manage"],
                rate_limit_rpm=10,
                requires_human_approval=True,
            ),
            # --- Retell ---
            ToolSpec(
                name="retell.fetch_call_info",
                category="retell",
                description="Retrieve tenant-scoped Retell AI call details and transcript.",
                input_schema={"call_id": "string"},
                output_schema={"call_id": "string", "status": "string", "summary": "string"},
                required_permissions=["business.metrics.read"],
                auth_method="platform_retell_key",
                rate_limit_rpm=60,
                idempotent=True,
            ),
            ToolSpec(
                name="retell.retrieve_call_outcomes",
                category="retell",
                description="Fetch call outcomes and booking status for a tenant.",
                input_schema={"limit": "integer"},
                output_schema={"outcomes": "array"},
                required_permissions=["business.metrics.read"],
                auth_method="platform_retell_key",
                rate_limit_rpm=60,
                idempotent=True,
            ),
            ToolSpec(
                name="retell.initiate_call",
                category="retell",
                description="Initiate an authorized outbound voice call (requires opt-in & approval).",
                input_schema={"to_number": "string (E.164)", "consent_record_id": "string"},
                output_schema={"call_id": "string", "status": "string"},
                required_permissions=["agents.execute", "notifications.send"],
                auth_method="platform_retell_key",
                rate_limit_rpm=10,
                requires_human_approval=True,
            ),
            ToolSpec(
                name="retell.transfer_to_human",
                category="retell",
                description="Transfer an active AI receptionist call to a human agent.",
                input_schema={"call_id": "string", "target_number": "string"},
                output_schema={"transferred": "boolean"},
                required_permissions=["agents.execute"],
                auth_method="platform_retell_key",
                rate_limit_rpm=30,
            ),
            ToolSpec(
                name="retell.update_call_config",
                category="retell",
                description="Update approved Retell receptionist script/hours configuration.",
                input_schema={"config_id": "uuid", "greeting": "string"},
                output_schema={"updated": "boolean"},
                required_permissions=["agents.configure"],
                rate_limit_rpm=10,
                requires_human_approval=True,
            ),
            # --- Lead Generation ---
            ToolSpec(
                name="leadgen.search_prospects",
                category="lead_generation",
                description="Search prospects via free OSM/Overpass/Nominatim/CMS registries.",
                input_schema={"country": "string", "city": "string", "category": "string"},
                output_schema={"leads": "array"},
                required_permissions=["marketing.research"],
                timeout_seconds=30.0,
                rate_limit_rpm=15,
                idempotent=True,
            ),
            ToolSpec(
                name="leadgen.analyze_website",
                category="lead_generation",
                description="Run SSRF-safe, robots-compliant website scan and DNS MX sanity check.",
                input_schema={"lead_id": "uuid", "website": "string"},
                output_schema={"crawled": "boolean", "email_mx_status": "string"},
                required_permissions=["marketing.research"],
                timeout_seconds=25.0,
                rate_limit_rpm=20,
                idempotent=True,
            ),
            ToolSpec(
                name="leadgen.qualify_lead",
                category="lead_generation",
                description="Qualify lead against tenant ICP using observed evidence.",
                input_schema={"lead_id": "uuid"},
                output_schema={"qualified": "boolean", "reasons": "array"},
                required_permissions=["leads.update"],
                rate_limit_rpm=30,
                idempotent=True,
            ),
            ToolSpec(
                name="leadgen.score_lead",
                category="lead_generation",
                description="Compute 0-100 evidence-backed lead qualification score.",
                input_schema={"lead_id": "uuid"},
                output_schema={"score": "number", "evidence_urls": "array"},
                required_permissions=["leads.update"],
                rate_limit_rpm=30,
                idempotent=True,
            ),
            ToolSpec(
                name="leadgen.update_crm",
                category="lead_generation",
                description="Update lead stage or notes in tenant CRM pipeline.",
                input_schema={"lead_id": "uuid", "stage": "string"},
                output_schema={"updated": "boolean"},
                required_permissions=["leads.update"],
                rate_limit_rpm=40,
            ),
            ToolSpec(
                name="leadgen.schedule_followup",
                category="lead_generation",
                description="Draft/schedule a follow-up requiring human approval before external send.",
                input_schema={"lead_id": "uuid", "channel": "string"},
                output_schema={"queued_for_approval": "boolean"},
                required_permissions=["marketing.campaign.create"],
                rate_limit_rpm=20,
                requires_human_approval=True,
            ),
            # --- CRM & Booking ---
            ToolSpec(
                name="crm.upsert_lead",
                category="crm_booking",
                description="Create or update a tenant-scoped CRM lead.",
                input_schema={"name": "string", "email": "optional string", "phone": "optional string"},
                output_schema={"lead_id": "uuid"},
                required_permissions=["leads.create"],
                rate_limit_rpm=40,
            ),
            ToolSpec(
                name="crm.add_note",
                category="crm_booking",
                description="Append an internal note to a tenant CRM lead.",
                input_schema={"lead_id": "uuid", "note": "string"},
                output_schema={"saved": "boolean"},
                required_permissions=["leads.update"],
                rate_limit_rpm=60,
            ),
            ToolSpec(
                name="booking.check_availability",
                category="crm_booking",
                description="Check available appointment slots on connected Cal.com / Google Calendar.",
                input_schema={"date": "string (YYYY-MM-DD)"},
                output_schema={"slots": "array"},
                required_permissions=["leads.read"],
                auth_method="tenant_oauth_token",
                rate_limit_rpm=60,
                idempotent=True,
            ),
            ToolSpec(
                name="booking.create_booking",
                category="crm_booking",
                description="Create a permitted appointment booking for a verified time slot.",
                input_schema={"slot": "string", "attendee_name": "string", "attendee_email": "string"},
                output_schema={"booking_id": "string", "status": "string"},
                required_permissions=["leads.create"],
                auth_method="tenant_oauth_token",
                rate_limit_rpm=20,
                idempotent=True,
            ),
            ToolSpec(
                name="crm.escalate_request",
                category="crm_booking",
                description="Escalate a customer conversation or task to a human operator.",
                input_schema={"reason": "string", "priority": "string"},
                output_schema={"escalated": "boolean"},
                required_permissions=["leads.update"],
                rate_limit_rpm=30,
            ),
        ]
        for spec in specs:
            self._specs[spec.name] = spec


tool_registry = ControlledToolRegistry()
