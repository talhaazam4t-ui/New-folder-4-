"""API router for 1-Click Modular Prompt & Playbook Boxes (Client Inbound + Admin Outbound)."""

from __future__ import annotations

import re
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.voice_os.core.security import (
    VosAuthContext,
    get_service_db,
    get_vos_current_user,
    require_super_admin,
)
from app.voice_os.core.supabase_client import SupabaseRestClient
from app.voice_os.services.prompt_compiler import (
    InboundPromptBlocks,
    OutboundPlaybookBoxes,
    compile_inbound_prompt,
    compile_outbound_playbook,
    load_industry_presets,
)

router = APIRouter(tags=["Voice OS Modular Prompt Boxes"])

SAFE_NICHE_RE = re.compile(r"^[a-z0-9_-]{2,64}$")


def _default_inbound_blocks_for_industry(industry_slug: str = "general_local_business") -> InboundPromptBlocks:
    presets = load_industry_presets()
    industries = presets.get("inbound_industries") or []
    chosen = next((i for i in industries if i.get("slug") == industry_slug), None)
    if chosen is None and industries:
        chosen = industries[-1]
    if not chosen:
        return InboundPromptBlocks()
    return InboundPromptBlocks(
        industry_slug=str(chosen.get("slug") or "general_local_business"),
        tone_id=str(chosen.get("default_tone") or "warm_friendly"),
        call_goal_id=str(chosen.get("default_goal") or "book_calcom"),
        quote_prices_on_call=True,
        custom_greeting=str(chosen.get("default_greeting") or ""),
        services=list(chosen.get("services") or []),
        custom_rules=[],
    )


async def _load_tenant_prompt_boxes(
    service_db: SupabaseRestClient,
    tenant_id: str,
) -> Dict[str, Any]:
    rows = await service_db.select(
        "vos_tenant_configs",
        columns="tenant_id,business_name,greeting_message,custom_system_prompt,prompt_blocks_json",
        filters={"tenant_id": f"eq.{tenant_id}"},
        limit=1,
    )
    row = rows[0] if rows else {}
    raw_blocks = row.get("prompt_blocks_json") or {}
    if isinstance(raw_blocks, dict) and raw_blocks:
        blocks = InboundPromptBlocks.model_validate(raw_blocks)
    else:
        blocks = _default_inbound_blocks_for_industry("general_local_business")
        if row.get("greeting_message"):
            blocks.custom_greeting = str(row["greeting_message"])
    biz_name = str(row.get("business_name") or "our business")
    compiled = str(row.get("custom_system_prompt") or "") or compile_inbound_prompt(blocks, business_name=biz_name)
    return {
        "tenant_id": tenant_id,
        "business_name": biz_name,
        "prompt_blocks": blocks.model_dump(),
        "compiled_prompt": compiled,
    }


async def _save_tenant_prompt_boxes(
    service_db: SupabaseRestClient,
    tenant_id: str,
    blocks: InboundPromptBlocks,
) -> Dict[str, Any]:
    rows = await service_db.select(
        "vos_tenant_configs",
        columns="tenant_id,business_name",
        filters={"tenant_id": f"eq.{tenant_id}"},
        limit=1,
    )
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant Voice OS config not found")
    biz_name = str(rows[0].get("business_name") or "our business")
    compiled = compile_inbound_prompt(blocks, business_name=biz_name)

    patch_body: Dict[str, Any] = {
        "prompt_blocks_json": blocks.model_dump(),
        "custom_system_prompt": compiled,
    }
    if blocks.custom_greeting.strip():
        patch_body["greeting_message"] = blocks.custom_greeting.strip()

    await service_db.update(
        "vos_tenant_configs",
        patch_body,
        filters={"tenant_id": f"eq.{tenant_id}"},
    )
    return {
        "tenant_id": tenant_id,
        "business_name": biz_name,
        "prompt_blocks": blocks.model_dump(),
        "compiled_prompt": compiled,
    }


@router.get("/prompt-boxes/presets")
async def get_prompt_box_presets(
    q: str = Query(default="", max_length=80),
    _user: VosAuthContext = Depends(get_vos_current_user),
) -> Dict[str, Any]:
    """Return 1-click Inbound/Outbound option presets and searchable 655-niche catalog."""
    presets = load_industry_presets()
    catalog = list(presets.get("niches_catalog") or [])
    if q.strip():
        ql = q.strip().lower()
        catalog = [
            it for it in catalog
            if ql in str(it.get("niche_name") or "").lower() or ql in str(it.get("category") or "").lower()
        ]
    return {
        "success": True,
        "data": {
            "tone_options": presets.get("tone_options") or [],
            "call_goal_options": presets.get("call_goal_options") or [],
            "default_closing_tricks": presets.get("default_closing_tricks") or [],
            "default_rate_card": presets.get("default_rate_card") or {},
            "inbound_industries": presets.get("inbound_industries") or [],
            "niches_catalog_total": len(presets.get("niches_catalog") or []),
            "niches_catalog": catalog[:60],
        },
    }


@router.get("/client/prompt-boxes")
async def get_my_inbound_prompt_boxes(
    auth: VosAuthContext = Depends(get_vos_current_user),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Authenticated client reads ONLY their own Inbound Receptionist option boxes."""
    if not auth.tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active tenant workspace")
    data = await _load_tenant_prompt_boxes(service_db, auth.tenant_id)
    return {"success": True, "data": data}


@router.put("/client/prompt-boxes")
async def update_my_inbound_prompt_boxes(
    payload: InboundPromptBlocks,
    auth: VosAuthContext = Depends(get_vos_current_user),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Authenticated client updates their Inbound boxes -> auto-compiles & activates live prompt."""
    if not auth.tenant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active tenant workspace")
    data = await _save_tenant_prompt_boxes(service_db, auth.tenant_id, payload)
    return {"success": True, "data": data}


@router.get("/admin/tenants/{tenant_id}/prompt-boxes")
async def admin_get_tenant_prompt_boxes(
    tenant_id: str,
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Super Admin reads any client's Inbound Receptionist option boxes."""
    data = await _load_tenant_prompt_boxes(service_db, tenant_id)
    return {"success": True, "data": data}


@router.put("/admin/tenants/{tenant_id}/prompt-boxes")
async def admin_update_tenant_prompt_boxes(
    tenant_id: str,
    payload: InboundPromptBlocks,
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Super Admin updates & immediately activates any client's Inbound Receptionist boxes."""
    data = await _save_tenant_prompt_boxes(service_db, tenant_id, payload)
    return {"success": True, "data": data}


@router.get("/admin/outbound-playbooks")
async def admin_list_outbound_playbooks(
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Super Admin lists all Outbound industry playbooks (10 defaults merged with live DB overrides)."""
    presets = load_industry_presets()
    by_slug: Dict[str, Dict[str, Any]] = {}
    for item in presets.get("outbound_industries") or []:
        slug = str(item.get("niche_slug") or "")
        if slug:
            boxes = OutboundPlaybookBoxes.model_validate(item)
            compiled = compile_outbound_playbook(boxes)
            by_slug[slug] = {**boxes.model_dump(), "compiled_preview": compiled["compiled_preview"], "is_customized": False}

    db_rows = await service_db.select("outbound_playbook_boxes", order="updated_at.desc", limit=100)
    for row in db_rows:
        slug = str(row.get("niche_slug") or "")
        if not slug:
            continue
        boxes = OutboundPlaybookBoxes.model_validate(row)
        compiled = compile_outbound_playbook(boxes)
        by_slug[slug] = {**boxes.model_dump(), "compiled_preview": compiled["compiled_preview"], "is_customized": True}

    return {"success": True, "data": {"playbooks": list(by_slug.values())}}


@router.put("/admin/outbound-playbooks/{niche_slug}")
async def admin_upsert_outbound_playbook(
    niche_slug: str,
    payload: OutboundPlaybookBoxes,
    _admin: VosAuthContext = Depends(require_super_admin),
    service_db: SupabaseRestClient = Depends(get_service_db),
) -> Dict[str, Any]:
    """Super Admin saves/activates 1-click Outbound hooks, closing tricks, objections, and rate card."""
    slug = niche_slug.strip().lower()
    if not SAFE_NICHE_RE.match(slug):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid niche_slug format")

    normalized = payload.model_copy(update={"niche_slug": slug})
    compiled = compile_outbound_playbook(normalized)
    existing = await service_db.select_one(
        "outbound_playbook_boxes",
        columns="niche_slug",
        filters={"niche_slug": f"eq.{slug}"},
    )
    if existing:
        await service_db.update(
            "outbound_playbook_boxes",
            normalized.model_dump(),
            filters={"niche_slug": f"eq.{slug}"},
        )
    else:
        await service_db.insert("outbound_playbook_boxes", normalized.model_dump())
    return {
        "success": True,
        "data": {
            **normalized.model_dump(),
            "compiled_preview": compiled["compiled_preview"],
            "is_customized": True,
        },
    }
