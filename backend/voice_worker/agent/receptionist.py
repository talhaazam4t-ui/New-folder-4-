"""Real-Time Voice Receptionist Session orchestrating VAD, RNNoise, STT, LLM, TTS, DTMF & Takeover."""

import json
import time
from typing import Any, Dict, List, Optional

import httpx

from voice_worker.agent.prompt_builder import build_receptionist_system_prompt
from voice_worker.agent.tools import ReceptionistToolkit
from voice_worker.config import VoiceWorkerSettings, get_worker_settings
from voice_worker.pipeline.amd_dsp import AnsweringMachineDetector
from voice_worker.pipeline.audio_denoise import AudioDenoiser
from voice_worker.pipeline.llm import VoiceLlmEngine, is_farewell_utterance
from voice_worker.pipeline.memory import ConversationMemory
from voice_worker.pipeline.stt import VoiceSttEngine
from voice_worker.pipeline.tts import VoiceTtsEngine
from voice_worker.pipeline.vad import SileroVadEngine


class ReceptionistSession:
    """Manages one tenant-isolated LiveKit call session end-to-end."""

    def __init__(
        self,
        *,
        room_metadata: Dict[str, Any] | str,
        tenant_config: Optional[Dict[str, Any]] = None,
        settings: Optional[VoiceWorkerSettings] = None,
    ) -> None:
        meta = json.loads(room_metadata) if isinstance(room_metadata, str) else dict(room_metadata or {})
        tenant_id = str(meta.get("tenant_id") or "").strip()
        call_id = str(meta.get("call_id") or "").strip()
        if not tenant_id:
            raise ValueError("LiveKit room metadata missing required tenant_id")
        if not call_id:
            raise ValueError("LiveKit room metadata missing required call_id")

        self.meta = meta
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.livekit_room_name = str(meta.get("livekit_room_name") or "")
        self.caller_e164 = str(meta.get("caller_e164") or "")
        self.call_type = str(meta.get("call_type") or "inbound")
        self.settings = settings or get_worker_settings()

        merged_cfg = dict(tenant_config or {})
        for key in (
            "business_name",
            "stt_engine",
            "tts_engine",
            "voice_id",
            "llm_model",
            "language",
            "enable_rnnoise",
            "enable_silero_vad",
            "greeting_message",
            "custom_system_prompt",
            "business_hours",
            "services",
            "faqs",
            "payment_links_enabled",
            "human_fallback_phone_e164",
            "timezone",
        ):
            if key in meta and key not in merged_cfg:
                merged_cfg[key] = meta[key]
        self.tenant_config = merged_cfg

        self.denoiser = AudioDenoiser()
        self.vad = SileroVadEngine(
            min_speech_duration=0.14,
            min_silence_duration=0.38,
            activation_threshold=0.52,
        )
        self.amd = AnsweringMachineDetector()
        self.stt = VoiceSttEngine(self.settings)
        self.llm = VoiceLlmEngine(self.settings)
        self.tts = VoiceTtsEngine(self.settings)
        self.memory = ConversationMemory(tenant_id=self.tenant_id, call_id=self.call_id)
        self.toolkit = ReceptionistToolkit(
            tenant_id=self.tenant_id,
            call_id=self.call_id,
            payment_links_enabled=bool(self.tenant_config.get("payment_links_enabled", False)),
            human_fallback_phone_e164=self.tenant_config.get("human_fallback_phone_e164"),
            settings=self.settings,
        )

        self.system_prompt = build_receptionist_system_prompt(self.tenant_config)
        self.tcpa_disclosure_played: bool = False
        self.ai_muted: bool = False
        self.human_takeover_active: bool = False
        self.should_end_call: bool = False
        self.handled_by: str = "ai_agent"
        self.amd_result: Optional[str] = None
        self.dtmf_inputs: List[Dict[str, Any]] = []
        self.started_monotonic: float = time.monotonic()

    def prepare_opening_disclosure(self) -> str:
        """Build crisp TCPA disclosure + tenant greeting and record in conversation memory."""
        greeting = str(
            self.tenant_config.get("greeting_message")
            or f"Hello, thank you for calling {self.tenant_config.get('business_name', 'our office')}. This call may be recorded. How can I help you today?"
        )
        self.tcpa_disclosure_played = True
        self.memory.add_turn("assistant", greeting)
        return greeting

    async def start_opening_disclosure(self) -> List[bytes]:
        """Synthesize initial TCPA disclosure + tenant greeting and mark tcpa_disclosure_played."""
        greeting = self.prepare_opening_disclosure()
        frames: List[bytes] = []
        async for frame in self.tts.stream_pcm_20ms(
            greeting,
            voice_id=self.tenant_config.get("voice_id"),
            language=str(self.tenant_config.get("language") or "en"),
            tts_engine=self.tenant_config.get("tts_engine"),
        ):
            if self.ai_muted:
                break
            frames.append(frame)
        return frames

    def on_dtmf_received(self, digit: str) -> None:
        """Record keypad DTMF digits pressed by the SIP caller."""
        clean = str(digit).strip()
        if clean:
            self.dtmf_inputs.append({"digit": clean, "at_offset_sec": round(time.monotonic() - self.started_monotonic, 2)})

    def on_participant_connected(self, participant_identity: str) -> bool:
        """Mute AI immediately when a live human_rep_ participant enters the room."""
        if str(participant_identity).startswith("human_rep_"):
            self.human_takeover_active = True
            self.ai_muted = True
            self.handled_by = "transferred_to_human"
            self.memory.add_turn(
                "system",
                f"Live human representative ({participant_identity}) joined the call. Stop speaking immediately.",
            )
            return True
        return False

    def on_redis_event(self, payload: Dict[str, Any]) -> Optional[str]:
        """Handle real-time Redis Pub/Sub call_events:{call_id} notifications."""
        if payload.get("event") == "payment_confirmed":
            amount_cents = int(payload.get("amount_cents") or 0)
            currency = str(payload.get("currency") or "USD")
            notice = (
                f"LIVE SYSTEM EVENT: Payment of {amount_cents / 100:.2f} {currency} was just confirmed! "
                "Politely thank the caller right now and confirm their payment succeeded."
            )
            self.memory.add_turn("system", notice)
            return notice
        return None

    def check_idle_state(self, silence_seconds: float) -> str:
        """Enforce 12s check-in and 25s polite hangup thresholds."""
        if silence_seconds >= 25.0:
            return "hangup"
        if silence_seconds >= 12.0:
            return "check_in"
        return "active"

    async def process_user_utterance(self, transcript: str) -> str:
        """Generate spoken response for a caller utterance unless muted by human takeover."""
        if self.ai_muted or self.human_takeover_active:
            return ""
        if is_farewell_utterance(transcript):
            self.should_end_call = True
        self.memory.add_turn("user", transcript)
        messages = self.memory.build_messages(self.system_prompt)
        llm_res = await self.llm.complete(
            messages=messages,
            tools=self.toolkit.tool_definitions(),
            model_override=self.tenant_config.get("llm_model"),
        )
        tool_calls = llm_res.get("tool_calls") or []
        if tool_calls:
            messages.append(llm_res["raw_message"])
            for call in tool_calls:
                fn = call.get("function") or {}
                tool_name = str(fn.get("name") or "")
                result = await self.toolkit.execute_tool(tool_name, fn.get("arguments") or "{}")
                if tool_name == "transfer_to_human" and result.get("transfer_initiated"):
                    self.handled_by = "transferred_to_human"
                if tool_name == "end_call" and result.get("ended"):
                    self.should_end_call = True
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(call.get("id") or tool_name),
                        "content": json.dumps(result),
                    }
                )
            follow = await self.llm.complete(
                messages=messages,
                model_override=self.tenant_config.get("llm_model"),
            )
            reply = follow["content"]
        else:
            reply = llm_res["content"]

        if self.should_end_call and not reply:
            reply = "Thank you for calling. Have a great day, goodbye!"
        if reply:
            self.memory.add_turn("assistant", reply)
        return reply

    async def finalize_and_report_call(
        self,
        *,
        duration_seconds: Optional[int] = None,
        http_client: Optional[Any] = None,
        max_retries: int = 3,
    ) -> Dict[str, Any]:
        """Summarize transcript and POST final call artifact to Render backend with retries."""
        turns = self.memory.export_turns()
        summary_data = await self.llm.summarize_call_json(turns)
        elapsed = duration_seconds if duration_seconds is not None else max(1, int(round(time.monotonic() - self.started_monotonic)))

        payload = {
            "call_id": self.call_id,
            "livekit_room_name": self.livekit_room_name or None,
            "tenant_id": self.tenant_id,
            "ai_summary": summary_data.get("ai_summary"),
            "caller_intent": summary_data.get("caller_intent"),
            "sentiment": summary_data.get("sentiment"),
            "appointment_booked": summary_data.get("appointment_booked", False),
            "transcript_turns": turns,
            "dtmf_inputs": self.dtmf_inputs,
            "tcpa_disclosure_played": self.tcpa_disclosure_played,
            "amd_result": self.amd_result,
            "duration_seconds": elapsed,
            "handled_by": self.handled_by,
        }

        url = f"{self.settings.backend_api_url.rstrip('/')}/webhooks/internal/call-artifact"
        headers = {
            "X-Voice-OS-Secret": self.settings.internal_webhook_secret,
            "Content-Type": "application/json",
        }
        last_error = ""
        for _attempt in range(max_retries):
            try:
                if http_client is not None:
                    resp = await http_client.post(url, headers=headers, json=payload)
                else:
                    async with httpx.AsyncClient(timeout=15.0) as client:
                        resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code < 400:
                    return {"posted": True, "payload": payload, "response": resp.json()}
                last_error = f"HTTP {resp.status_code}: {resp.text}"
            except Exception as exc:
                last_error = str(exc)
        return {"posted": False, "payload": payload, "error": last_error}
