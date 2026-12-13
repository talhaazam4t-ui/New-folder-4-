"""AI Auto-Onboarding Interviewer Voice Agent with resumable 9-stage flow and human escalation."""

import json
import time
from typing import Any, Dict, List, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings
from voice_worker.pipeline.audio_denoise import AudioDenoiser
from voice_worker.pipeline.llm import VoiceLlmEngine
from voice_worker.pipeline.memory import ConversationMemory
from voice_worker.pipeline.stt import VoiceSttEngine
from voice_worker.pipeline.tts import VoiceTtsEngine
from voice_worker.pipeline.vad import SileroVadEngine

ONBOARDING_STAGES = (
    "greeting",
    "identity",
    "hours",
    "services",
    "faqs",
    "booking",
    "fallback_voice",
    "tier_activation",
    "confirmation",
)

_STAGE_REQUIRED_KEYS: Dict[str, tuple[str, ...]] = {
    "greeting": (),
    "identity": ("business_name", "timezone"),
    "hours": ("business_hours",),
    "services": ("services",),
    "faqs": ("faqs",),
    "booking": ("booking_enabled", "booking_provider"),
    "fallback_voice": ("greeting_message",),
    "tier_activation": (),
    "confirmation": (),
}


def compute_resume_stage(existing_extracted_data: Dict[str, Any]) -> str:
    """Return the first incomplete onboarding stage based on already-saved section fields."""
    data = existing_extracted_data or {}
    if not data:
        return "greeting"
    for stage in ONBOARDING_STAGES:
        required = _STAGE_REQUIRED_KEYS.get(stage, ())
        if not required:
            continue
        if any(not data.get(key) for key in required):
            return stage
    return "confirmation"


def build_onboarding_system_prompt(
    *,
    existing_extracted_data: Dict[str, Any],
    resume_stage: str,
) -> str:
    """Build dynamic system prompt instructing the AI Onboarding Agent stage-by-stage."""
    saved_json = json.dumps(existing_extracted_data or {}, ensure_ascii=True)
    return "\n".join(
        [
            "You are the TeloxTech AI Onboarding Assistant helping a new client set up their account (via phone or browser voice).",
            f"Resume interview at stage: {resume_stage}. Skip stages already present in SAVED PROGRESS below.",
            "",
            "TELOXTECH PLATFORM SERVICES TO EXPLAIN WHEN ASKED:",
            "- Core Platform Services: 24/7 AI Voice Receptionist (calls, booking, transfers), WhatsApp Business Concierge, Lead Qualification & CRM, Business Financial Tracking, and Native Open-Source Appointment Calendar.",
            "- Plan Tiers: Starter (AI Receptionist & Calendar), Growth (adds CRM Analytics & In-Call Payment Links), Enterprise (adds Automated Lead Discovery & Outbound Campaigns).",
            "",
            "ORDERED INTERVIEW STAGES:",
            "1. greeting: Play brief TCPA recording notice, confirm now is a good time (~2-3 mins), and remind them they can ask for a human representative anytime.",
            "2. identity: Collect exact business_name, industry/niche, primary language, and timezone.",
            "3. hours: Collect opening and closing business_hours per weekday/weekend.",
            "4. services: Collect services/products offered and starting prices.",
            "5. faqs: Collect 3-5 frequent caller questions and answers.",
            "6. booking: Confirm whether AI should book appointments (default: Native Open-Source Calendar), plus slot duration (15/30/45/60m) and buffer.",
            "7. fallback_voice: Collect opening greeting preference, voice tone, and human_fallback_phone_e164.",
            "8. tier_activation: Only if asked or unselected, explain Starter (Receptionist), Growth (+ CRM & Payment Links), Enterprise (+ AI Lead Gen), and offer hosted checkout link via send_activation_payment_link.",
            "9. confirmation: Give a 20-second spoken recap, ask for verbal confirmation, and call finalize_and_apply_onboarding(client_confirmed=True).",
            "",
            "TOOLS & GUARDRAILS:",
            "- Call save_onboarding_section after every completed topic so dropped calls never lose data.",
            "- If the caller asks for a real person or seems stuck, call request_human_representative immediately.",
            "- NEVER collect credit card numbers or CVV over voice.",
            "- Speak warmly in ONE crisp sentence (maximum 18 words) per turn, with zero markdown or emojis.",
            "",
            f"SAVED PROGRESS JSON:\n{saved_json}",
        ]
    )


class OnboardingAgentSession:
    """Resumable AI Auto-Onboarding live voice call handler."""

    def __init__(
        self,
        *,
        room_metadata: Dict[str, Any] | str,
        settings: Optional[VoiceWorkerSettings] = None,
        http_client: Optional[Any] = None,
    ) -> None:
        meta = json.loads(room_metadata) if isinstance(room_metadata, str) else dict(room_metadata or {})
        tenant_id = str(meta.get("tenant_id") or "").strip()
        session_id = str(meta.get("session_id") or "").strip()
        call_id = str(meta.get("call_id") or "").strip()
        if not tenant_id or not session_id:
            raise ValueError("LiveKit onboarding room metadata requires tenant_id and session_id")

        self.meta = meta
        self.tenant_id = tenant_id
        self.session_id = session_id
        self.call_id = call_id
        self.livekit_room_name = str(meta.get("livekit_room_name") or "")
        self.target_phone_e164 = str(meta.get("target_phone_e164") or "")
        self.extracted_data: Dict[str, Any] = dict(meta.get("existing_extracted_data") or {})
        self.current_stage: str = compute_resume_stage(self.extracted_data)
        self.settings = settings or get_worker_settings()
        self._http_client = http_client

        self.denoiser = AudioDenoiser()
        self.vad = SileroVadEngine(min_speech_duration=0.14, min_silence_duration=0.38, activation_threshold=0.52)
        self.stt = VoiceSttEngine(self.settings)
        self.llm = VoiceLlmEngine(self.settings)
        self.tts = VoiceTtsEngine(self.settings)
        self.memory = ConversationMemory(tenant_id=self.tenant_id, call_id=self.call_id or self.session_id)
        self.system_prompt = build_onboarding_system_prompt(
            existing_extracted_data=self.extracted_data,
            resume_stage=self.current_stage,
        )

        self.tcpa_disclosure_played: bool = False
        self.ai_muted: bool = False
        self.human_takeover_active: bool = False
        self.handled_by: str = "ai_agent"
        self.dtmf_inputs: List[Dict[str, Any]] = []
        self.started_monotonic: float = time.monotonic()

    @staticmethod
    def tool_definitions() -> List[Dict[str, Any]]:
        """Typed LLM function schemas for the 4 AI Onboarding tools."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "save_onboarding_section",
                    "description": "Save progress for one interview stage without overwriting earlier stages.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "stage": {"type": "string"},
                            "section_data": {"type": "object"},
                        },
                        "required": ["stage", "section_data"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "send_activation_payment_link",
                    "description": "Send a PCI-safe hosted activation checkout link (never ask for cards).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "plan_tier": {"type": "string", "enum": ["starter", "growth", "enterprise"]},
                            "delivery_channel": {"type": "string", "enum": ["sms", "whatsapp", "email"]},
                            "recipient_contact": {"type": "string"},
                        },
                        "required": ["plan_tier", "delivery_channel", "recipient_contact"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "request_human_representative",
                    "description": "Escalate immediately to a human representative while keeping saved progress.",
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
                    "name": "finalize_and_apply_onboarding",
                    "description": "Validate collected profile and apply to tenant after verbal confirmation.",
                    "parameters": {
                        "type": "object",
                        "properties": {"client_confirmed": {"type": "boolean"}},
                        "required": ["client_confirmed"],
                    },
                },
            },
        ]

    async def _post_internal(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.settings.backend_api_url.rstrip('/')}{path}"
        headers = {
            "X-Voice-OS-Secret": self.settings.internal_webhook_secret,
            "Content-Type": "application/json",
        }
        if self._http_client is not None:
            resp = await self._http_client.post(url, headers=headers, json=payload)
        else:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
        try:
            return resp.json()
        except Exception:
            return {"status_code": resp.status_code, "text": resp.text}

    async def execute_tool(self, name: str, arguments: Dict[str, Any] | str) -> Dict[str, Any]:
        """Execute one onboarding interview tool cleanly."""
        args = json.loads(arguments) if isinstance(arguments, str) else dict(arguments)

        if name == "save_onboarding_section":
            stage = str(args.get("stage") or self.current_stage)
            section = dict(args.get("section_data") or {})
            self.extracted_data.update(section)
            self.current_stage = compute_resume_stage(self.extracted_data)
            return await self._post_internal(
                "/webhooks/internal/onboarding-progress",
                {
                    "session_id": self.session_id,
                    "tenant_id": self.tenant_id,
                    "stage": stage,
                    "section_data": section,
                    "transcript_turns": self.memory.export_turns(),
                },
            )

        if name == "request_human_representative":
            reason = str(args.get("reason") or "Client requested a human specialist")
            self.handled_by = "transferred_to_human"
            return await self._post_internal(
                "/webhooks/internal/onboarding-escalate",
                {
                    "session_id": self.session_id,
                    "tenant_id": self.tenant_id,
                    "call_id": self.call_id or None,
                    "livekit_room_name": self.livekit_room_name or None,
                    "target_phone_e164": self.target_phone_e164 or "+14155550100",
                    "reason": reason,
                    "partial_extracted_data": self.extracted_data,
                },
            )

        if name == "finalize_and_apply_onboarding":
            confirmed = bool(args.get("client_confirmed", False))
            return await self._post_internal(
                "/webhooks/internal/onboarding-finalize",
                {
                    "session_id": self.session_id,
                    "tenant_id": self.tenant_id,
                    "client_confirmed": confirmed,
                    "final_section_data": self.extracted_data,
                    "transcript_turns": self.memory.export_turns(),
                },
            )

        if name == "send_activation_payment_link":
            tier_prices_cents = {"starter": 4900, "growth": 14900, "enterprise": 29900}
            plan = str(args.get("plan_tier") or "starter").lower()
            contact = str(args.get("recipient_contact") or "").strip()
            body: Dict[str, Any] = {
                "call_id": self.call_id or None,
                "provider": "lemon_squeezy",
                "amount_cents": tier_prices_cents.get(plan, 4900),
                "currency": "USD",
                "description": f"TeloxTech Voice OS {plan.title()} Plan Activation",
            }
            if "@" in contact:
                body["customer_email"] = contact
            else:
                body["customer_phone_e164"] = contact
            return await self._post_internal("/payments/create-link", body)

        return {"ok": False, "error": f"Unknown onboarding tool: {name}"}

    def on_participant_connected(self, participant_identity: str) -> bool:
        """Mute AI immediately when a live human_rep_ enters the onboarding room."""
        if str(participant_identity).startswith("human_rep_"):
            self.human_takeover_active = True
            self.ai_muted = True
            self.handled_by = "transferred_to_human"
            self.memory.add_turn(
                "system",
                f"Live human rep ({participant_identity}) joined onboarding room. Stop speaking immediately.",
            )
            return True
        return False

    def on_dtmf_received(self, digit: str) -> None:
        clean = str(digit).strip()
        if clean:
            self.dtmf_inputs.append({"digit": clean, "at_offset_sec": round(time.monotonic() - self.started_monotonic, 2)})

    def on_redis_event(self, payload: Dict[str, Any]) -> Optional[str]:
        if payload.get("event") == "payment_confirmed":
            notice = "LIVE SYSTEM EVENT: Activation payment confirmed! Thank the client immediately."
            self.memory.add_turn("system", notice)
            return notice
        return None

    async def start_opening_disclosure(self) -> List[bytes]:
        """Deliver brief TCPA disclosure and tailored opening prompt based on resume stage."""
        intro = (
            "Hello! I am the TeloxTech AI Onboarding Assistant calling at your request to help set up your AI receptionist. "
            "This call may be recorded for setup quality, and you can ask for a human specialist anytime. "
            "Is now a good two minutes to get started?"
        )
        self.tcpa_disclosure_played = True
        self.memory.add_turn("assistant", intro)
        frames: List[bytes] = []
        async for frame in self.tts.stream_pcm_20ms(intro):
            if self.ai_muted:
                break
            frames.append(frame)
        return frames

    async def process_user_utterance(self, transcript: str) -> str:
        """Advance the AI onboarding interview for one spoken client utterance."""
        if self.ai_muted or self.human_takeover_active:
            return ""
        self.memory.add_turn("user", transcript)
        self.system_prompt = build_onboarding_system_prompt(
            existing_extracted_data=self.extracted_data,
            resume_stage=self.current_stage,
        )
        messages = self.memory.build_messages(self.system_prompt)
        llm_res = await self.llm.complete(
            messages=messages,
            tools=self.tool_definitions(),
        )
        tool_calls = llm_res.get("tool_calls") or []
        if tool_calls:
            messages.append(llm_res["raw_message"])
            for call in tool_calls:
                fn = call.get("function") or {}
                tool_name = str(fn.get("name") or "")
                result = await self.execute_tool(tool_name, fn.get("arguments") or "{}")
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(call.get("id") or tool_name),
                        "content": json.dumps(result),
                    }
                )
            follow = await self.llm.complete(messages=messages)
            reply = follow["content"]
        else:
            reply = llm_res["content"]

        if reply:
            self.memory.add_turn("assistant", reply)
        return reply

    async def finalize_on_disconnect(self) -> Dict[str, Any]:
        """Always persist collected progress, transcript, and final call artifact when call ends."""
        res = await self._post_internal(
            "/webhooks/internal/onboarding-progress",
            {
                "session_id": self.session_id,
                "tenant_id": self.tenant_id,
                "stage": self.current_stage,
                "section_data": self.extracted_data,
                "transcript_turns": self.memory.export_turns(),
            },
        )
        if self.call_id:
            try:
                elapsed = max(1, int(round(time.monotonic() - self.started_monotonic)))
                await self._post_internal(
                    "/webhooks/internal/call-artifact",
                    {
                        "call_id": self.call_id,
                        "livekit_room_name": self.livekit_room_name or None,
                        "tenant_id": self.tenant_id,
                        "ai_summary": f"Onboarding interview reached stage '{self.current_stage}'.",
                        "caller_intent": "onboarding",
                        "sentiment": "neutral",
                        "appointment_booked": False,
                        "transcript_turns": self.memory.export_turns(),
                        "dtmf_inputs": self.dtmf_inputs,
                        "tcpa_disclosure_played": self.tcpa_disclosure_played,
                        "duration_seconds": elapsed,
                        "handled_by": self.handled_by,
                    },
                )
            except Exception:
                pass
        return res
