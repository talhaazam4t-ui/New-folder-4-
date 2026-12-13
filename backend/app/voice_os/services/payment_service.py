"""PCI-safe hosted payment links + Redis Pub/Sub real-time call confirmation."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import httpx
from fastapi import HTTPException, status

from app.voice_os.core.audit import log_vos_audit_event
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import VoiceOsRedisClient, voice_os_redis
from app.voice_os.core.supabase_client import SupabaseRestClient, get_service_supabase_client


class PaymentService:
    """Creates hosted Lemon Squeezy / Stripe checkout URLs and reconciles payment webhooks."""

    async def create_hosted_payment_link(
        self,
        *,
        tenant_id: str,
        provider: str,
        amount_cents: int,
        currency: str,
        description: str,
        call_id: Optional[str] = None,
        customer_phone_e164: Optional[str] = None,
        customer_email: Optional[str] = None,
        actor_user_id: Optional[str] = None,
        service_db: Optional[SupabaseRestClient] = None,
    ) -> Dict[str, Any]:
        cfg = get_voice_os_settings()
        db = service_db or get_service_supabase_client()

        checkout_url: Optional[str] = None
        external_id: Optional[str] = None

        if provider == "lemon_squeezy":
            if not (cfg.lemonsqueezy_api_key and cfg.lemonsqueezy_store_id and cfg.lemonsqueezy_variant_id):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "PAYMENT_PROVIDER_UNCONFIGURED",
                        "message": "Lemon Squeezy API credentials (api_key, store_id, variant_id) are not configured",
                    },
                )
            payload = {
                "data": {
                    "type": "checkouts",
                    "attributes": {
                        "custom_price": amount_cents,
                        "product_options": {"name": description},
                        "checkout_data": {
                            "email": customer_email or "",
                            "custom": {
                                "tenant_id": tenant_id,
                                "call_id": call_id or "",
                            },
                        },
                    },
                    "relationships": {
                        "store": {"data": {"type": "stores", "id": str(cfg.lemonsqueezy_store_id)}},
                        "variant": {"data": {"type": "variants", "id": str(cfg.lemonsqueezy_variant_id)}},
                    },
                }
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.lemonsqueezy.com/v1/checkouts",
                    headers={
                        "Authorization": f"Bearer {cfg.lemonsqueezy_api_key}",
                        "Accept": "application/vnd.api+json",
                        "Content-Type": "application/vnd.api+json",
                    },
                    json=payload,
                )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={"code": "LEMONSQUEEZY_ERROR", "message": resp.text},
                )
            body = resp.json().get("data") or {}
            external_id = str(body.get("id") or "")
            checkout_url = (body.get("attributes") or {}).get("url")
        else:
            if not cfg.stripe_secret_key:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "PAYMENT_PROVIDER_UNCONFIGURED",
                        "message": "STRIPE_SECRET_KEY is not configured",
                    },
                )
            form_data = {
                "mode": "payment",
                "line_items[0][price_data][currency]": currency.lower(),
                "line_items[0][price_data][product_data][name]": description,
                "line_items[0][price_data][unit_amount]": str(amount_cents),
                "line_items[0][quantity]": "1",
                "success_url": "https://teloxtech.stream/payment-success",
                "cancel_url": "https://teloxtech.stream/payment-cancelled",
                "metadata[tenant_id]": tenant_id,
                "metadata[call_id]": call_id or "",
            }
            if customer_email:
                form_data["customer_email"] = customer_email
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.stripe.com/v1/checkout/sessions",
                    headers={"Authorization": f"Bearer {cfg.stripe_secret_key}"},
                    data=form_data,
                )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={"code": "STRIPE_ERROR", "message": resp.text},
                )
            data = resp.json()
            external_id = str(data.get("id") or "")
            checkout_url = data.get("url")

        if not checkout_url:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"code": "CHECKOUT_URL_MISSING", "message": "Payment provider did not return checkout URL"},
            )

        expires_at = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
        row = await db.insert(
            "vos_payment_links",
            {
                "tenant_id": tenant_id,
                "call_id": call_id,
                "provider": provider,
                "checkout_url": checkout_url,
                "external_checkout_id": external_id,
                "amount_cents": amount_cents,
                "currency": currency.upper(),
                "customer_phone_e164": customer_phone_e164,
                "customer_email": customer_email,
                "status": "sent",
                "expires_at": expires_at,
            },
        )
        await log_vos_audit_event(
            action="vos_payment_link_created",
            target_table="vos_payment_links",
            target_id=str(row.get("id") or ""),
            actor_user_id=actor_user_id,
            tenant_id=tenant_id,
            details={"provider": provider, "amount_cents": amount_cents, "call_id": call_id},
            service_db=db,
        )
        return row

    async def process_payment_webhook(
        self,
        *,
        provider: str,
        payload: Dict[str, Any],
        service_db: Optional[SupabaseRestClient] = None,
        redis_client: Optional[VoiceOsRedisClient] = None,
    ) -> Dict[str, Any]:
        """Mark hosted payment link paid and notify live call worker via Redis Pub/Sub."""
        db = service_db or get_service_supabase_client()
        rds = redis_client or voice_os_redis

        payment_link_id: Optional[str] = None
        external_checkout_id: Optional[str] = None
        call_id: Optional[str] = None

        if provider == "lemon_squeezy":
            meta = payload.get("meta") or {}
            custom = meta.get("custom_data") or {}
            payment_link_id = custom.get("payment_link_id")
            call_id = custom.get("call_id") or None
            data = payload.get("data") or {}
            attrs = data.get("attributes") or {}
            external_checkout_id = str(attrs.get("checkout_id") or data.get("id") or "") or None
        else:
            obj = ((payload.get("data") or {}).get("object") or {})
            meta = obj.get("metadata") or {}
            payment_link_id = meta.get("payment_link_id")
            call_id = meta.get("call_id") or None
            external_checkout_id = str(obj.get("id") or "") or None

        existing: Optional[Dict[str, Any]] = None
        if payment_link_id:
            existing = await db.select_one("vos_payment_links", filters={"id": str(payment_link_id)})
        if existing is None and external_checkout_id:
            existing = await db.select_one(
                "vos_payment_links",
                filters={"external_checkout_id": external_checkout_id},
            )
        if existing is None:
            return {"processed": False, "reason": "payment_link_not_found"}

        paid_at = datetime.now(timezone.utc).isoformat()
        updated_rows = await db.update(
            "vos_payment_links",
            {"status": "paid", "paid_at": paid_at},
            filters={"id": str(existing["id"])},
        )
        updated = updated_rows[0] if updated_rows else {**existing, "status": "paid", "paid_at": paid_at}
        resolved_call_id = call_id or updated.get("call_id")

        notified = False
        if resolved_call_id:
            notified = await rds.publish(
                f"call_events:{resolved_call_id}",
                {
                    "event": "payment_confirmed",
                    "payment_link_id": updated["id"],
                    "call_id": resolved_call_id,
                    "amount_cents": updated.get("amount_cents"),
                    "currency": updated.get("currency", "USD"),
                    "paid_at": paid_at,
                },
            )

        await log_vos_audit_event(
            action="vos_payment_link_paid",
            target_table="vos_payment_links",
            target_id=str(updated["id"]),
            tenant_id=str(updated.get("tenant_id") or ""),
            details={"provider": provider, "call_id": resolved_call_id, "redis_notified": notified},
            service_db=db,
        )
        return {
            "processed": True,
            "payment_link_id": updated["id"],
            "call_id": resolved_call_id,
            "redis_notified": notified,
        }


payment_service = PaymentService()
