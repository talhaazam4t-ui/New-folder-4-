"""AI Auto-Onboarding Interviewer Voice Agent with resumable 9-stage flow and human escalation."""

import json
import time
from typing import Any, Dict, List, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings
from voice_worker.pipeline.audio_denoise import AudioDenoiser
from voice_worker.pipeline.llm import VoiceLlmEngine, is_farewell_utterance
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
            "You are TaloxTech's sharp, consultative AI Setup Specialist onboarding a client by live voice.",
            f"Resume at stage '{resume_stage}'. NEVER re-ask fields already in SAVED PROGRESS below.",
            "",
            "PLATFORM CAPABILITIES (share concisely only when asked):",
            "- Core Suite: 24/7 AI Voice Receptionist, Native Open-Source Appointment Calendar, WhatsApp Concierge, Lead CRM & Financial Tracking.",
            "- Plans: Starter (Receptionist & Booking), Growth (+ CRM Analytics & In-Call Payment Links), Enterprise (+ Lead Discovery & Outbound Campaigns).",
            "",
            "SMART INTERVIEW FLOW:",
            "- Capture multiple details from a single natural answer using save_onboarding_section right away.",
            "- When the client names their industry/niche, call match_industry_niche once to lock their specialized YAML receptionist persona and suggest 1-2 relevant services/FAQs.",
            "- Stages: identity (business_name, industry, timezone, primary language) -> hours (weekday/weekend open-close) -> services (names & starting prices) -> faqs (top 2-3 questions) -> booking (slot duration & calendar preference) -> fallback_voice (greeting_message, tone, optional human_fallback_phone_e164) -> tier_activation (only if asked, or offer send_activation_payment_link).",
            "- Never loop on a question. If an answer is short or casual, extract what you have, confirm briefly, and advance.",
            "- Once business_name, business_hours, services, and greeting_message are saved, read a 1-sentence summary and ask: 'Should I activate your AI receptionist with these details now?' On yes, call finalize_and_apply_onboarding(client_confirmed=True).",
            "- When setup finishes or the caller says bye/goodbye, say one brief warm goodbye and call end_call.",
            "",
            "GUARDRAILS:",
            "- Only call request_human_representative if the client explicitly asks to speak with a human.",
            "- NEVER collect credit card numbers or CVV by voice.",
            "- Speak warmly in ONE crisp sentence (maximum 18 words) per turn. Zero markdown, bullets, or emojis.",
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
        self.should_end_call: bool = False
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
                    "name": "match_industry_niche",
                    "description": "Match the client's industry/niche to a specialized Voice AI receptionist YAML template.",
                    "parameters": {
                        "type": "object",
                        "properties": {"industry_query": {"type": "string"}},
                        "required": ["industry_query"],
                    },
                },
            },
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
            {
                "type": "function",
                "function": {
                    "name": "end_call",
                    "description": "Hang up cleanly after onboarding finishes or the caller says goodbye.",
                    "parameters": {
                        "type": "object",
                        "properties": {"reason": {"type": "string"}},
                        "required": ["reason"],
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

        if name == "match_industry_niche":
            query = str(args.get("industry_query") or "").strip()
            res = await self._post_internal("/webhooks/internal/match-niche", {"industry_query": query})
            if res.get("matched") and res.get("slug"):
                self.extracted_data["niche"] = res.get("niche_name") or query
                self.extracted_data["niche_slug"] = res["slug"]
            return res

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

        if name == "end_call":
            self.should_end_call = True
            return {"ended": True, "reason": str(args.get("reason") or "Caller finished session")}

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

    def prepare_opening_disclosure(self) -> str:
        """Return crisp 1-sentence recorded TCPA opening and record it in conversation memory."""
        biz = str(self.extracted_data.get("business_name") or "").strip()
        if biz:
            intro = f"Hi! Welcome back to TaloxTech setup for {biz}. This call is recorded. Ready to finish your remaining details?"
        else:
            intro = "Hi! I'm TaloxTech's AI setup specialist—this brief call is recorded. What's your business name and industry?"
        self.tcpa_disclosure_played = True
        self.memory.add_turn("assistant", intro)
        return intro

    async def start_opening_disclosure(self) -> List[bytes]:
        """Deliver brief TCPA disclosure and tailored opening prompt based on resume stage."""
        intro = self.prepare_opening_disclosure()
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
        if is_farewell_utterance(transcript):
            self.should_end_call = True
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

        if self.should_end_call and not reply:
            reply = "Thanks for setting up with TaloxTech. Goodbye!"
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
