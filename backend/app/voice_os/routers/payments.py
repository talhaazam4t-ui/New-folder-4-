"""PCI-safe hosted payment link routes (Growth & Enterprise tiers only)."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, status

from app.voice_os.core.security import VosAuthContext, require_payment_tier
from app.voice_os.core.supabase_client import get_user_supabase_client
from app.voice_os.schemas.models import PaymentLinkCreateRequest
from app.voice_os.services.payment_service import payment_service

router = APIRouter(prefix="/payments", tags=["Voice OS Payments"])


@router.get("/links")
async def list_payment_links(
    auth: VosAuthContext = Depends(require_payment_tier),
) -> Dict[str, Any]:
    """List hosted payment links created for the authenticated tenant."""
    user_db = get_user_supabase_client(auth.jwt_token)
    rows = await user_db.select(
        "vos_payment_links",
        filters={"tenant_id": str(auth.tenant_id)},
        order="created_at.desc",
        limit=100,
    )
    return {"items": rows, "count": len(rows)}


@router.post("/create-link", status_code=status.HTTP_201_CREATED)
async def create_payment_link(
    payload: PaymentLinkCreateRequest,
    auth: VosAuthContext = Depends(require_payment_tier),
) -> Dict[str, Any]:
    """Generate a hosted Lemon Squeezy or Stripe checkout URL (zero card data handled)."""
    return await payment_service.create_hosted_payment_link(
        tenant_id=str(auth.tenant_id),
        call_id=payload.call_id,
        provider=payload.provider,
        amount_cents=payload.amount_cents,
        currency=payload.currency,
        description=payload.description,
        customer_phone_e164=payload.customer_phone_e164,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        actor_user_id=auth.user_id,
    )
