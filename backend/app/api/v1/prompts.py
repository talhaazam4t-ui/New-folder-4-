"""Admin 4-Layer Versioned System Prompt Manager API (`/api/v1/prompts`)."""

import uuid
from typing import Any, Dict, Optional

from app.database.models.prompt_registry import PromptVersion
from app.database.models.tenant import Profile
from app.database.supabase import get_db
from app.dependencies import require_platform_role
from app.services.prompt_eval_service import prompt_eval_service
from app.services.prompt_registry_service import prompt_registry_service
from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/prompts", tags=["Prompt Registry"])


class PromptCreateRequest(BaseModel):
    scope_layer: str = Field(..., description="platform | service | niche | tenant")
    service_key: str = Field(default="all")
    niche_key: str = Field(default="all")
    tenant_id: Optional[uuid.UUID] = None
    name: str = Field(..., min_length=2, max_length=160)
    template_text: str = Field(..., min_length=10, max_length=16000)
    notes: Optional[str] = Field(default=None, max_length=1000)


class PromptUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    template_text: Optional[str] = Field(default=None, min_length=10, max_length=16000)
    notes: Optional[str] = Field(default=None, max_length=1000)


class PromptTransitionRequest(BaseModel):
    target_status: str = Field(..., description="draft | testing | approved | production | archived")


class PromptPreviewRequest(BaseModel):
    service_key: str = Field(default="whatsapp_automation")
    niche_key: str = Field(default="general_business")
    tenant_id: Optional[uuid.UUID] = None
    variables: Dict[str, Any] = Field(default_factory=dict)
    include_drafts: bool = False


def _serialize_prompt(row: PromptVersion) -> Dict[str, Any]:
    return {
        "id": str(row.id),
        "scope_layer": row.scope_layer,
        "service_key": row.service_key,
        "niche_key": row.niche_key,
        "tenant_id": str(row.tenant_id) if row.tenant_id else None,
        "name": row.name,
        "version": row.version,
        "status": row.status,
        "template_text": row.template_text,
        "variables": row.variables or [],
        "notes": row.notes,
        "created_by": str(row.created_by) if row.created_by else None,
        "approved_by": str(row.approved_by) if row.approved_by else None,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "activated_at": row.activated_at.isoformat() if row.activated_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/catalog")
async def get_prompt_catalog(
    _admin: Profile = Depends(require_platform_role("super_admin")),
):
    return {"success": True, "data": prompt_registry_service.get_catalog()}


@router.get("")
async def list_prompt_versions(
    scope_layer: Optional[str] = Query(default=None),
    service_key: Optional[str] = Query(default=None),
    niche_key: Optional[str] = Query(default=None),
    tenant_id: Optional[uuid.UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    rows = await prompt_registry_service.list_versions(
        session,
        scope_layer=scope_layer,
        service_key=service_key,
        niche_key=niche_key,
        tenant_id=tenant_id,
        status=status_filter,
    )
    return {"success": True, "data": [_serialize_prompt(r) for r in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_prompt_draft(
    payload: PromptCreateRequest,
    admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    row = await prompt_registry_service.create_draft(
        session,
        scope_layer=payload.scope_layer,
        service_key=payload.service_key,
        niche_key=payload.niche_key,
        tenant_id=payload.tenant_id,
        name=payload.name,
        template_text=payload.template_text,
        notes=payload.notes,
        actor_id=admin.id,
    )
    return {"success": True, "data": _serialize_prompt(row)}


@router.patch("/{prompt_id}")
async def update_prompt_draft(
    prompt_id: uuid.UUID,
    payload: PromptUpdateRequest,
    _admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    row = await prompt_registry_service.update_draft(
        session,
        prompt_id,
        name=payload.name,
        template_text=payload.template_text,
        notes=payload.notes,
    )
    return {"success": True, "data": _serialize_prompt(row)}


@router.post("/{prompt_id}/transition")
async def transition_prompt_status(
    prompt_id: uuid.UUID,
    payload: PromptTransitionRequest,
    admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    row = await prompt_registry_service.transition_status(
        session,
        prompt_id,
        payload.target_status,
        actor_id=admin.id,
    )
    return {"success": True, "data": _serialize_prompt(row)}


@router.post("/{prompt_id}/rollback")
async def rollback_prompt_version(
    prompt_id: uuid.UUID,
    admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    row = await prompt_registry_service.rollback_version(
        session,
        prompt_id,
        actor_id=admin.id,
    )
    return {"success": True, "data": _serialize_prompt(row)}


@router.post("/preview")
async def preview_prompt_stack(
    payload: PromptPreviewRequest,
    _admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    result = await prompt_registry_service.render_prompt_stack(
        session,
        service_key=payload.service_key,
        niche_key=payload.niche_key,
        tenant_id=payload.tenant_id,
        variables=payload.variables,
        include_drafts=payload.include_drafts,
    )
    return {"success": True, "data": result}


@router.get("/compare")
async def compare_prompt_versions(
    v1_id: uuid.UUID = Query(...),
    v2_id: uuid.UUID = Query(...),
    _admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    result = await prompt_registry_service.compare_versions(session, v1_id, v2_id)
    return {"success": True, "data": result}


@router.post("/{prompt_id}/evaluate")
async def evaluate_prompt_version(
    prompt_id: uuid.UUID,
    _admin: Profile = Depends(require_platform_role("super_admin")),
    session: AsyncSession = Depends(get_db),
):
    result = await prompt_eval_service.evaluate_prompt_version(session, prompt_id)
    return {"success": True, "data": result}
