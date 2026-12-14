"""Industry Prompt Template library & Agent Prompt Setup endpoints (strict RLS)."""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.security import (
    VosAuthContext,
    get_request_ip,
    get_service_db,
    get_vos_current_user,
    require_super_admin,
    require_tenant_member,
    verify_internal_webhook_secret,
)
from app.voice_os.core.supabase_client import SupabaseRestClient, get_user_supabase_client
from app.voice_os.services.outbound_playbooks import (
    list_outbound_playbooks,
    load_outbound_playbook,
)
from app.voice_os.services.prompt_templates import (
    BUILTIN_PROMPT_TEMPLATES,
    compile_industry_prompt,
    get_builtin_template,
    get_niche_yaml_template,
    load_niche_index,
    match_niche_yaml_template,
    sanitize_kokoro_prompt,
)

router = APIRouter(tags=["Voice OS Prompt Templates"])


class PromptVariablesPayload(BaseModel):
    """Seven standard business variables injected into industry prompt templates."""

    business_name: str = Field(default="", max_length=160)
    agent_name: str = Field(default="Alex", max_length=80)
    business_hours: str = Field(default="Monday to Friday 9 AM - 5 PM", max_length=300)
    services_offered: str = Field(default="", max_length=600)
    booking_link: str = Field(default="", max_length=300)
    transfer_number: str = Field(default="", max_length=40)
    custom_notes: str = Field(default="", max_length=1500)


class PromptPreviewRequest(BaseModel):
    """Compile an industry template with business variables without saving."""

    template_slug: str = Field(min_length=2, max_length=64)
    variables: PromptVariablesPayload


class PromptSetupSaveRequest(BaseModel):
    """Save compiled (or user-edited) prompt into vos_tenant_configs.custom_system_prompt."""

    template_slug: str = Field(min_length=2, max_length=64)
    variables: PromptVariablesPayload
    edited_prompt: Optional[str] = Field(default=None, max_length=8000)


async def _fetch_template_from_db(db: SupabaseRestClient, slug: str) -> Dict[str, Any]:
    try:
        row = await db.select_one("vos_prompt_templates", filters={"slug": slug, "is_active": "true"})
        if row:
            return row
    except Exception:
        pass
    niche_tpl = get_niche_yaml_template(slug)
    if niche_tpl:
        return niche_tpl
    return get_builtin_template(slug)


@router.get("/prompt-templates/niches")
async def list_niche_yaml_templates(
    category: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 100,
    _auth: VosAuthContext = Depends(get_vos_current_user),
) -> Dict[str, Any]:
    """List modular LiveKit Voice AI niche YAML templates from configs/niches_index.json."""
    items = load_niche_index()
    if category:
        cat_clean = category.strip().lower()
        items = [i for i in items if i.get("category", "").lower() == cat_clean]
    if q:
        q_clean = q.strip().lower()
        items = [
            i
            for i in items
            if q_clean in i.get("niche_name", "").lower() or q_clean in i.get("slug", "").lower()
        ]
    bounded = items[: max(1, min(limit, 1000))]
    return {"items": bounded, "count": len(bounded), "total_available": len(items)}


@router.get("/prompt-templates/outbound-playbooks")
async def get_outbound_sales_playbooks(
    playbook_id: Optional[str] = None,
    _auth: VosAuthContext = Depends(get_vos_current_user),
) -> Dict[str, Any]:
    """Return SalesGPT 7-stage closer, 12 objection battlecards, BANT qualifier, and 10 niche hooks."""
    if playbook_id:
        doc = load_outbound_playbook(playbook_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outbound playbook not found")
        return doc
    return list_outbound_playbooks()


class MatchNicheRequest(BaseModel):
    """Internal request from Onboarding Voice Worker to match a client's industry niche."""

    industry_query: str = Field(min_length=2, max_length=200)


@router.post("/webhooks/internal/match-niche")
async def match_niche_internal(
    payload: MatchNicheRequest,
    _secret: None = Depends(verify_internal_webhook_secret),
) -> Dict[str, Any]:
    """Return best-matching Voice AI YAML niche config for the Onboarding Agent."""
    matched = match_niche_yaml_template(payload.industry_query)
    if not matched:
        return {"matched": False, "slug": None, "niche_name": None, "category": "general"}
    return {
        "matched": True,
        "slug": matched.get("slug"),
        "niche_name": matched.get("industry_name"),
        "category": matched.get("category"),
        "guardrails": matched.get("guardrails") or {},
    }


@router.get("/prompt-templates")
async def list_prompt_templates(
    auth: VosAuthContext = Depends(get_vos_current_user),
) -> Dict[str, Any]:
    """Return the 5 Kokoro-TTS-friendly industry receptionist prompt templates."""
    items: List[Dict[str, Any]] = []
    try:
        user_db = get_user_supabase_client(auth.jwt_token)
        items = await user_db.select(
            "vos_prompt_templates",
            filters={"is_active": "true"},
            order="sort_order.asc",
        )
    except Exception:
        items = []
    if not items:
        items = list(BUILTIN_PROMPT_TEMPLATES)
    return {"items": items, "count": len(items)}


@router.post("/prompt-templates/preview")
async def preview_compiled_prompt(
    payload: PromptPreviewRequest,
    auth: VosAuthContext = Depends(get_vos_current_user),
) -> Dict[str, Any]:
    """Compile an industry template with the supplied business variables."""
    user_db = get_user_supabase_client(auth.jwt_token)
    tpl = await _fetch_template_from_db(user_db, payload.template_slug)
    compiled = compile_industry_prompt(
        str(tpl.get("template_body") or ""),
        payload.variables.model_dump(),
    )
    return {
        "template_slug": tpl.get("slug"),
        "industry_name": tpl.get("industry_name"),
        "compiled_prompt": compiled,
    }


@router.post("/client/prompt-setup")
async def save_client_prompt_setup(
    payload: PromptSetupSaveRequest,
    request: Request,
    auth: VosAuthContext = Depends(require_tenant_member),
) -> Dict[str, Any]:
    """Compile and save custom_system_prompt for the authenticated tenant via strict RLS."""
    user_db = get_user_supabase_client(auth.jwt_token)
    tpl = await _fetch_template_from_db(user_db, payload.template_slug)
    vars_dict = payload.variables.model_dump()
    compiled = (
        sanitize_kokoro_prompt(payload.edited_prompt)
        if payload.edited_prompt and payload.edited_prompt.strip()
        else compile_industry_prompt(str(tpl.get("template_body") or ""), vars_dict)
    )
    updates: Dict[str, Any] = {"custom_system_prompt": compiled}
    if vars_dict.get("business_name", "").strip():
        updates["business_name"] = vars_dict["business_name"].strip()

    rows = await user_db.update(
        "vos_tenant_configs",
        updates,
        filters={"tenant_id": str(auth.tenant_id)},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant config not found")

    await log_vos_audit_event(
        action="vos_client_prompt_setup",
        target_table="vos_tenant_configs",
        target_id=str(rows[0].get("id") or auth.tenant_id),
        actor_user_id=auth.user_id,
        tenant_id=auth.tenant_id,
        details={"template_slug": payload.template_slug},
        ip_address=await get_request_ip(request),
    )
    return {
        "saved": True,
        "template_slug": payload.template_slug,
        "custom_system_prompt": compiled,
        "tenant_config": rows[0],
    }


@router.post("/admin/tenants/{tenant_id}/prompt-setup")
async def admin_save_tenant_prompt_setup(
    tenant_id: str,
    payload: PromptSetupSaveRequest,
    request: Request,
    admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Super Admin onboarding helper to compile and save custom_system_prompt for a tenant."""
    tpl = await _fetch_template_from_db(service_db, payload.template_slug)
    vars_dict = payload.variables.model_dump()
    compiled = (
        sanitize_kokoro_prompt(payload.edited_prompt)
        if payload.edited_prompt and payload.edited_prompt.strip()
        else compile_industry_prompt(str(tpl.get("template_body") or ""), vars_dict)
    )
    updates: Dict[str, Any] = {"custom_system_prompt": compiled}
    if vars_dict.get("business_name", "").strip():
        updates["business_name"] = vars_dict["business_name"].strip()

    rows = await service_db.update(
        "vos_tenant_configs",
        updates,
        filters={"tenant_id": tenant_id},
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice OS tenant config not found")

    await log_vos_audit_event(
        action="vos_admin_prompt_setup",
        target_table="vos_tenant_configs",
        target_id=str(rows[0].get("id") or tenant_id),
        actor_user_id=admin.user_id,
        tenant_id=tenant_id,
        details={"template_slug": payload.template_slug},
        ip_address=await get_request_ip(request),
        service_db=service_db,
    )
    return {
        "saved": True,
        "template_slug": payload.template_slug,
        "custom_system_prompt": compiled,
        "tenant_config": rows[0],
    }
