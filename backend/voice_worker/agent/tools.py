"""Tenant-scoped LLM function calling tools bound to active call and tenant_id."""

import json
from typing import Any, Dict, List, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings


class ReceptionistToolkit:
    """Executes 5 strictly tenant-scoped Voice OS tools against the backend API or client adapter."""

    def __init__(
        self,
        *,
        tenant_id: str,
        call_id: str,
        payment_links_enabled: bool = False,
        human_fallback_phone_e164: Optional[str] = None,
        bearer_jwt: Optional[str] = None,
        settings: Optional[VoiceWorkerSettings] = None,
        http_client: Optional[Any] = None,
    ) -> None:
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.payment_links_enabled = payment_links_enabled
        self.human_fallback_phone_e164 = human_fallback_phone_e164
        self.bearer_jwt = bearer_jwt
        self.settings = settings or get_worker_settings()
        self._http_client = http_client

    @staticmethod
    def tool_definitions() -> List[Dict[str, Any]]:
        """Return OpenAI/DeepSeek/Groq function definitions for all 5 receptionist tools."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "check_available_slots",
                    "description": "Check open appointment slots on YYYY-MM-DD for the current business.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "date_yyyy_mm_dd": {"type": "string"},
                            "service_name": {"type": "string"},
                        },
                        "required": ["date_yyyy_mm_dd", "service_name"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "book_appointment",
                    "description": "Book an open appointment slot for a caller.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_name": {"type": "string"},
                            "customer_phone": {"type": "string"},
                            "service_name": {"type": "string"},
                            "start_time_iso": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                        "required": ["customer_name", "customer_phone", "service_name", "start_time_iso"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "lookup_or_cancel_appointment",
                    "description": "Lookup or cancel an existing appointment by phone or appointment_id.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_phone": {"type": "string"},
                            "action": {"type": "string", "enum": ["lookup", "cancel"]},
                            "appointment_id": {"type": "string"},
                        },
                        "required": ["customer_phone", "action"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "send_payment_link",
                    "description": "Send a secure hosted checkout link (never ask for card numbers on the call).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "amount_usd": {"type": "number"},
                            "delivery_channel": {"type": "string", "enum": ["sms", "whatsapp", "email"]},
                            "recipient_contact": {"type": "string"},
                            "description": {"type": "string"},
                        },
                        "required": ["amount_usd", "delivery_channel", "recipient_contact", "description"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "transfer_to_human",
                    "description": "Transfer the active caller to a live human representative.",
                    "parameters": {
                        "type": "object",
                        "properties": {"reason": {"type": "string"}},
                        "required": ["reason"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "end_call",
                    "description": "End the call cleanly after answering the caller and saying goodbye.",
                    "parameters": {
                        "type": "object",
                        "properties": {"reason": {"type": "string"}},
                        "required": ["reason"],
                    },
                },
            },
        ]

    def _headers(self) -> Dict[str, str]:
        headers = {
            "X-Tenant-ID": self.tenant_id,
            "X-Voice-OS-Secret": self.settings.internal_webhook_secret,
            "Content-Type": "application/json",
        }
        if self.bearer_jwt:
            headers["Authorization"] = f"Bearer {self.bearer_jwt}"
        return headers

    async def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        url = f"{self.settings.backend_api_url.rstrip('/')}{path}"
        if self._http_client is not None:
            resp = await self._http_client.request(method, url, headers=self._headers(), **kwargs)
        else:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.request(method, url, headers=self._headers(), **kwargs)
        try:
            return resp.json()
        except Exception:
            return {"status_code": resp.status_code, "text": resp.text}

    async def execute_tool(self, name: str, arguments: Dict[str, Any] | str) -> Dict[str, Any]:
        """Dispatch a typed LLM tool call strictly inside the bound tenant_id."""
        args = json.loads(arguments) if isinstance(arguments, str) else dict(arguments)

        if name == "check_available_slots":
            return await self._request(
                "GET",
                "/appointments/slots",
                params={"date": args["date_yyyy_mm_dd"], "service_name": args.get("service_name", "")},
            )

        if name == "book_appointment":
            return await self._request(
                "POST",
                "/appointments/",
                json={
                    "customer_name": args["customer_name"],
                    "customer_phone_e164": args["customer_phone"],
                    "service_name": args["service_name"],
                    "start_time_iso": args["start_time_iso"],
                    "call_id": self.call_id,
                    "notes": args.get("notes") or "",
                    "created_by": "ai_agent",
                },
            )

        if name == "lookup_or_cancel_appointment":
            action = args.get("action", "lookup")
            if action == "cancel" and args.get("appointment_id"):
                return await self._request(
                    "DELETE",
                    f"/appointments/{args['appointment_id']}",
                    params={"reason": "Cancelled via AI voice call"},
                )
            return await self._request("GET", "/appointments/", params={"limit": 50})

        if name == "send_payment_link":
            if not self.payment_links_enabled:
                return {
                    "ok": False,
                    "error": "Hosted payment links are only available on Growth or Enterprise plans.",
                }
            amount_cents = max(100, int(round(float(args["amount_usd"]) * 100)))
            contact = str(args["recipient_contact"]).strip()
            payload: Dict[str, Any] = {
                "call_id": self.call_id,
                "provider": "lemon_squeezy",
                "amount_cents": amount_cents,
                "currency": "USD",
                "description": args["description"],
            }
            if "@" in contact:
                payload["customer_email"] = contact
            else:
                payload["customer_phone_e164"] = contact
            return await self._request("POST", "/payments/create-link", json=payload)

        if name == "transfer_to_human":
            return {
                "transfer_initiated": True,
                "target_phone_e164": self.human_fallback_phone_e164,
                "reason": args.get("reason", "Caller requested a human representative"),
            }

        if name == "end_call":
            return {
                "ended": True,
                "reason": args.get("reason", "Caller said goodbye"),
            }

        return {"ok": False, "error": f"Unknown tool: {name}"}
