"""Controlled Tool Registry Inspection & Authorization Check API (`/api/v1/tools`)."""

import uuid
from typing import List, Optional

from app.core.tenant_context import TenantContext
from app.core.tool_registry import tool_registry
from app.dependencies import require_permission
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

router = APIRouter(prefix="/tools", tags=["Controlled Tool Registry"])


class ToolAuthorizeCheckRequest(BaseModel):
    target_tenant_id: Optional[uuid.UUID] = None
    allowed_tools: Optional[List[str]] = Field(default=None)
    approval_id: Optional[str] = None


@router.get("/registry")
async def list_registered_tools(
    category: Optional[str] = Query(default=None),
    context: TenantContext = Depends(require_permission("agents.execute")),
):
    """List tools permitted for the caller's role (outside-the-LLM allowlist)."""
    tools = tool_registry.list_tools(category=category, role=context.role)
    return {
        "success": True,
        "data": {
            "role": context.role,
            "count": len(tools),
            "tools": tools,
        },
    }


@router.post("/{tool_name}/authorize-check")
async def check_tool_authorization(
    tool_name: str,
    payload: ToolAuthorizeCheckRequest,
    context: TenantContext = Depends(require_permission("agents.execute")),
):
    """Verify RBAC, allowlist, cross-tenant isolation, and human-approval gates for a tool."""
    spec = tool_registry.check_authorization(
        tool_name,
        actor_role=context.role,
        actor_tenant_id=context.tenant_id,
        target_tenant_id=payload.target_tenant_id or context.tenant_id,
        allowed_tools=payload.allowed_tools,
        approval_id=payload.approval_id,
    )
    return {
        "success": True,
        "data": {
            "authorized": True,
            "tool": tool_registry.serialize_spec(spec),
        },
    }
