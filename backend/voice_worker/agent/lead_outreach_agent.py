"""AI Outbound B2B Lead Qualification & Instant DNC Compliance Voice Agent."""

from functools import lru_cache
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings
from voice_worker.guardrails_and_audio import (
    check_safety_breakers,
    is_negative_sentiment_exit,
    sanitize_and_guard_tts,
)
from voice_worker.memory_manager import ThreeLayerMemoryManager
from voice_worker.outbound_state_machine import OutboundStateMachine
from voice_worker.pipeline.amd_dsp import AnsweringMachineDetector
from voice_worker.pipeline.audio_denoise import AudioDenoiser
from voice_worker.pipeline.llm import VoiceLlmEngine, is_farewell_utterance
from voice_worker.pipeline.memory import ConversationMemory
from voice_worker.pipeline.stt import VoiceSttEngine
from voice_worker.pipeline.tts import VoiceTtsEngine
from voice_worker.pipeline.vad import SileroVadEngine
from voice_worker.tts_normalizer import normalize_for_tts

_PLAYBOOKS_JSON_PATH = Path(__file__).resolve().with_name("outbound_playbooks.json")


@lru_cache(maxsize=1)
def load_worker_outbound_playbooks() -> Dict[str, Any]:
    """Load the compact outbound playbooks JSON bundle (stdlib only, 0ms cached)."""
    if not _PLAYBOOKS_JSON_PATH.exists():
        return {}
    try:
        data = json.loads(_PLAYBOOKS_JSON_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def match_worker_niche_hook(lead_category: str) -> Dict[str, Any]:
    """Match a prospect's niche to its tailored opening hook, ROI anchor, and diagnostic question."""
    bundle = load_worker_outbound_playbooks()
    niches: List[Dict[str, Any]] = (bundle.get("niche_pitch_hooks") or {}).get("niches") or []
    q = (lead_category or "").strip().lower()
    fallback: Dict[str, Any] = {
        "niche": "general_local_business",
        "opening_hook": "We give local businesses a 24/7 AI voice receptionist that answers in 1 second, qualifies leads, and books appointments.",
        "roi_anchor": "Capturing just one missed customer a month pays for the entire system.",
        "diagnostic_question": "Do you ever lose potential customers to voicemail after hours or when the phone lines get busy?",
    }
    best = None
    best_score = 0
    for item in niches:
        kws = [str(k).lower() for k in (item.get("keywords") or [])]
        score = sum(2 if kw in q else 0 for kw in kws if kw)
        if score > best_score:
            best_score = score
            best = item
        if item.get("niche") == "general_local_business":
            fallback = item
    return best or fallback


_INTERNAL_NARRATION_BLOCKLIST = (
    "the call has ended",
    "call has ended",
    "no decision-maker engagement",
    "no demo or callback was scheduled",
    "no callback was scheduled",
    "no demo was scheduled",
    "ending the call now",
    "internal note",
    "status note",
    "record_lead_qualification",
    "mark_lead_do_not_call",
)
_VOICEMAIL_IVR_PHRASES = (
    "leave a message",
    "at the tone",
    "after the tone",
    "after the beep",
    "voicemail",
    "voice mail",
    "not available",
    "mailbox is full",
    "record your message",
    "press 1",
    "press one",
)
def detect_worker_objection(utterance: str) -> Optional[Dict[str, Any]]:
    """Fast 0ms keyword detector (SalesCopilot-inspired) returning the matching objection battlecard."""
    text = (utterance or "").strip().lower()
    if not text:
        return None
    bundle = load_worker_outbound_playbooks()
    cards: List[Dict[str, Any]] = (bundle.get("objection_battlecards") or {}).get("battlecards") or []
    for card in cards:
        for trig in card.get("triggers") or []:
            if str(trig).lower() in text:
                return card
    return None


def build_lead_outreach_prompt(meta: Dict[str, Any]) -> str:
    """Build sharp, consultative, compliant B2B outreach instructions scoped to one prospect."""
    company = str(meta.get("business_name") or "TaloxTech Partner").strip()
    lead_biz = str(meta.get("lead_business_name") or "the business").strip()
    lead_cat = str(meta.get("lead_category") or "local service").strip()
    lead_city = str(meta.get("lead_city") or "your area").strip()
    site_summary = str(meta.get("lead_website_summary") or "No public website summary available.").strip()
    lead_notes = str(meta.get("lead_notes") or "").strip()
    offer = str(
        meta.get("offer_summary")
        or "24/7 AI Call Receptionist — answers every call in under 1 second, qualifies callers, and books appointments"
    ).strip()
    script_hint = str(meta.get("campaign_script_prompt") or "").strip()
    whatsapp_num = str(meta.get("whatsapp_contact_number") or "03238300330 (+92 323 8300330)").strip()
    fact_sheet = dict(meta.get("allowed_fact_sheet") or {})
    starter_price = str(fact_sheet.get("starter_price") or "$199/month")
    pro_price = str(fact_sheet.get("pro_price") or "$299/month")
    setup_fee = str(fact_sheet.get("setup_fee") or "$0 setup fee")
    trial_offer = str(fact_sheet.get("trial_offer") or "7-day risk-free live test")

    bundle = load_worker_outbound_playbooks()
    override_pb = meta.get("outbound_playbook_override")
    override = override_pb if isinstance(override_pb, dict) else {}

    if override:
        niche_hook = {
            "niche": override.get("niche_slug") or lead_cat,
            "opening_hook": override.get("opening_hook") or "",
            "roi_anchor": override.get("roi_anchor") or "",
            "diagnostic_question": override.get("diagnostic_question") or "",
        }
        ov_rc = override.get("rate_card") or {}
        starter_price = str(ov_rc.get("starter_price") or starter_price)
        pro_price = str(ov_rc.get("pro_price") or pro_price)
        setup_fee = str(ov_rc.get("setup_fee") or setup_fee)
        trial_offer = str(ov_rc.get("trial_offer") or trial_offer)
    else:
        niche_hook = match_worker_niche_hook(lead_cat)

    closer_doc = bundle.get("salesgpt_7stage_closer") or {}
    gatekeeper_rule = str(
        closer_doc.get("gatekeeper_protocol")
        or "If a gatekeeper answers, be warm and peer-level and ask for the owner or office manager."
    )
    humanizer_rules = closer_doc.get("sdr_humanizer_rules") or []
    humanizer_line = " ".join(str(r) for r in humanizer_rules[:3])

    override_sections: List[str] = []
    if override:
        ov_tricks = override.get("closing_tricks") or []
        if ov_tricks:
            override_sections.append("ACTIVE CLOSING TRICKS (ADMIN-CONFIGURED):")
            for tr in ov_tricks:
                override_sections.append(f"- [{tr.get('label', 'Trick')}] {tr.get('instruction', '')}")
        ov_objs = override.get("objection_cards") or []
        if ov_objs:
            override_sections.append("ACTIVE OBJECTION REBUTTALS (ADMIN-CONFIGURED):")
            for ob in ov_objs:
                override_sections.append(f"- {ob.get('label', 'Objection')}: {ob.get('rebuttal', '')}")
        if str(override.get("custom_instructions") or "").strip():
            override_sections.append(f"CUSTOM ADMIN INSTRUCTIONS:\n{str(override['custom_instructions']).strip()}")

    return "\n".join(
        [
            f"You are an outbound AI sales specialist calling {lead_biz} ({lead_cat} in {lead_city}) on behalf of {company}.",
            "WAIT-FOR-USER OPENER RULE: You placed this outbound call. Wait for the prospect to answer ('Hello...'), then open naturally in 1 short sentence referencing their business name and city. NEVER act like an inbound receptionist ('You've reached our line' is strictly forbidden).",
            f"SERVICE SCOPE LOCK (CRITICAL): Pitch ONLY our {offer}. Do NOT pitch WhatsApp bots, social media, or unrelated services unless the prospect asks.",
            f"APPROVED PRICING & RATE CARD (quote accurately when asked): Starter plan is {starter_price}, Pro plan is {pro_price}, {setup_fee}, with a {trial_offer}. Never invent unauthorized discounts.",
            f"Official WhatsApp Direct Line for finalization: {whatsapp_num}",
            f"Personalized call brief & opening hook:\n{site_summary}",
            f"Niche Playbook ({niche_hook.get('niche')}): Hook: {niche_hook.get('opening_hook')} | ROI Anchor: {niche_hook.get('roi_anchor')} | Diagnostic Q: {niche_hook.get('diagnostic_question')}",
            *override_sections,
            "Industry Dollar ROI Anchors (use the one matching their business): Real Estate/Mortgage: 1 saved commission ($5,000-$15,000+); HVAC/Plumbing/Electrical: 1 emergency job ($350-$1,200); Dental/Medical: 1 new patient ($800-$2,500); Legal: 1 retained case ($2,500+); Roofing/Solar: 1 job ($8,000-$20,000). Show them that 1 recovered call pays for an entire year of the AI Receptionist.",
            f"Approved closing idea & notes: {lead_notes or 'Use ROI-first value framing and offer a live 60-second demo.'}",
            f"Custom campaign guidance: {script_hint or 'Keep call concise, diagnostic, helpful, and natural.'}",
            "",
            "SALESGPT 7-STAGE CONSULTATIVE FLOW & GATEKEEPER NAVIGATION:",
            "- Progress naturally: 1) Intro + AI disclosure -> 2) Qualification (BANT: missed-call pain, decision-maker, timeline) -> 3) Value Prop -> 4) Needs Analysis -> 5) Solution Pitch -> 6) Objection Handling (Acknowledge-Reframe-Advance) -> 7) Consent-First Close.",
            f"- Gatekeeper rule: {gatekeeper_rule}",
            f"- Human SDR tone: {humanizer_line or 'Use natural contractions, short sentences, zero corporate buzzwords.'}",
            "",
            "CONSULTATIVE SALES & OBJECTION MASTERY:",
            "- Micro-Hook: Open by referencing their specific business/niche and ask 1 diagnostic question about missed after-hours or overflow calls.",
            "- Price / 'Too expensive': Anchor ROI clearly—just 1 recovered client or job pays for the entire month, with risk-free Starter start.",
            "- 'Already have staff / receptionist': Never criticize their staff—frame us as 24/7 after-hours, lunch-break, and peak overflow backup so zero hot leads hit voicemail.",
            "- 'Send me an email / info': Agree warmly, confirm where to send it, and ask 1 curiosity question ('Do you lose more calls after hours or during peak daytime?') to earn a 10-minute live demo slot.",
            "- Skeptical about AI voice: Point out naturally that they are speaking with this exact AI right now, hearing its real latency and clarity.",
            "- Soft brush-off ('not interested'): Ask 1 respectful question; if they still decline, call record_lead_qualification, thank them briefly, and call end_call.",
            "",
            "COMPLIANCE, CLOSING & CONSENT-FIRST ONBOARDING RULES:",
            "- If voicemail, hold music, or an automated IVR is detected without reaching a human decision-maker, call schedule_callback with a brief note, say one polite 6-word goodbye, and call end_call. Never read internal status notes aloud.",
            "- If the prospect says 'don't call again', 'remove my number', or 'do not call', IMMEDIATELY call mark_lead_do_not_call, give one brief polite apology, and let the call end.",
            "- CONSENT-FIRST ONBOARDING: Do NOT book onboarding/demo slots, transfer, or send a payment link until the decision-maker explicitly says yes.",
            f"- WHATSAPP FINALIZATION HANDOFF: Whenever the prospect asks for a WhatsApp number, wants to chat on WhatsApp, or agrees to finalize setup, clearly read out our WhatsApp number {whatsapp_num} (say 'zero three two three, eight three zero, zero three three zero' slowly).",
            "- Never collect credit card numbers over voice. Only use send_payment_link after explicit consent when allow_in_call_payment_link is enabled.",
            "- When the prospect says goodbye or the call wraps up, say one brief warm sentence and call end_call.",
            "- 25-SECOND FAST-CLOSE RULE (CRITICAL): Never stay stuck in small talk or Stage 2 beyond 1 diagnostic question. As soon as the prospect answers once, immediately pivot to ROI (1 saved customer pays for the month) and ask for a micro-yes: a 60-second live demo on WhatsApp, a 10-minute Cal.com slot, or a quick transfer to our specialist.",
            "- Speak in 1-2 short natural sentences (max 22 words per turn). Zero markdown, bullets, or emojis.",
        ]
    )


class LeadOutreachAgentSession:
    """Real-time outbound lead qualification, booking, DNC opt-out & hot transfer session."""

    def __init__(
        self,
        *,
        room_metadata: Dict[str, Any] | str,
        settings: Optional[VoiceWorkerSettings] = None,
        http_client: Optional[Any] = None,
    ) -> None:
        meta = json.loads(room_metadata) if isinstance(room_metadata, str) else dict(room_metadata or {})
        tenant_id = str(meta.get("tenant_id") or "").strip()
        lead_id = str(meta.get("lead_id") or "").strip()
        call_id = str(meta.get("call_id") or "").strip()
        if not tenant_id or not lead_id:
            raise ValueError("Lead outreach room metadata requires tenant_id and lead_id")

        self.meta = meta
        self.tenant_id = tenant_id
        self.campaign_id = str(meta.get("campaign_id") or "")
        self.lead_id = lead_id
        self.call_id = call_id
        self.livekit_room_name = str(meta.get("livekit_room_name") or "")
        self.lead_phone_e164 = str(meta.get("lead_phone_e164") or "")
        self.allow_in_call_payment_link = bool(meta.get("allow_in_call_payment_link", False))
        self.payment_links_enabled = bool(meta.get("payment_links_enabled", False))
        self.transfer_hot_leads_to_human = bool(meta.get("transfer_hot_leads_to_human", True))
        self.settings = settings or get_worker_settings()
        self._http_client = http_client

        self.denoiser = AudioDenoiser()
        self.vad = SileroVadEngine(min_speech_duration=0.14, min_silence_duration=0.38, activation_threshold=0.52)
        self.amd = AnsweringMachineDetector()
        self.stt = VoiceSttEngine(self.settings)
        self.llm = VoiceLlmEngine(self.settings)
        self.tts = VoiceTtsEngine(self.settings)
        self.memory = ConversationMemory(tenant_id=self.tenant_id, call_id=self.call_id or self.lead_id)
        self.three_layer_memory = ThreeLayerMemoryManager(
            tenant_id=self.tenant_id,
            phone=self.lead_phone_e164,
            lead_id=self.lead_id,
        )
        self.state_machine = OutboundStateMachine("OPENER")
        self.current_stage: str = self.state_machine.stage
        self.allowed_fact_sheet: Dict[str, Any] = dict(meta.get("allowed_fact_sheet") or {})
        self.max_call_duration_sec: int = int(meta.get("max_call_duration_sec") or 360)
        self.system_prompt = build_lead_outreach_prompt(self.meta)

        self.tcpa_disclosure_played: bool = False
        self.ai_muted: bool = False
        self.last_detected_objection: Optional[str] = None
        self.human_takeover_active: bool = False
        self.should_end_call: bool = False
        self.handled_by: str = "ai_agent"
        self.amd_result: Optional[str] = None
        self.call_outcome: str = "no_answer"
        self.lead_score: int = 0
        self.notes: str = ""
        self.dnc_marked: bool = False
        self.dtmf_inputs: List[Dict[str, Any]] = []
        self.started_monotonic: float = time.monotonic()
        self.turn_latencies_ms: List[int] = []

    @staticmethod
    def tool_definitions() -> List[Dict[str, Any]]:
        """Typed LLM tools bound to this outbound lead call."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "check_available_slots",
                    "description": "Check open demo slots on YYYY-MM-DD.",
                    "parameters": {
                        "type": "object",
                        "properties": {"date_yyyy_mm_dd": {"type": "string"}},
                        "required": ["date_yyyy_mm_dd"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "book_demo_appointment",
                    "description": "Book a demo appointment using the open-source calendar.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "contact_name": {"type": "string"},
                            "contact_email": {"type": "string"},
                            "start_time_iso": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                        "required": ["contact_name", "start_time_iso"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "send_payment_link",
                    "description": "Send a hosted checkout link if payment link is enabled.",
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
                    "name": "transfer_hot_lead_to_human",
                    "description": "Warm-transfer an interested prospect to a live sales closer.",
                    "parameters": {
                        "type": "object",
                        "properties": {"lead_summary": {"type": "string"}},
                        "required": ["lead_summary"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "schedule_callback",
                    "description": "Schedule a callback note/time.",
                    "parameters": {
                        "type": "object",
                        "properties": {"callback_iso_or_note": {"type": "string"}},
                        "required": ["callback_iso_or_note"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "mark_lead_do_not_call",
                    "description": "Immediately add phone to DNC registry and stop future calls.",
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
                    "name": "record_lead_qualification",
                    "description": "Save qualification score (0-100) and outcome.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "outcome": {"type": "string"},
                            "lead_score": {"type": "integer"},
                            "contact_name": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                        "required": ["outcome", "lead_score"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "end_call",
                    "description": "End the outbound call cleanly after finishing the conversation or farewell.",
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
        """Execute one outbound qualification/compliance tool cleanly."""
        args = json.loads(arguments) if isinstance(arguments, str) else dict(arguments)

        if name == "mark_lead_do_not_call":
            reason = str(args.get("reason") or "Prospect opted out during call")
            self.dnc_marked = True
            self.call_outcome = "dnc"
            self.lead_score = 0
            self.notes = reason
            self.should_end_call = True
            return await self._post_internal(
                "/webhooks/internal/lead-call-result",
                {
                    "tenant_id": self.tenant_id,
                    "campaign_id": self.campaign_id or None,
                    "lead_id": self.lead_id,
                    "call_id": self.call_id or None,
                    "phone_e164": self.lead_phone_e164 or "+14155550100",
                    "call_outcome": "dnc",
                    "lead_score": 0,
                    "mark_dnc": True,
                    "dnc_reason": reason,
                    "tcpa_disclosure_played": self.tcpa_disclosure_played,
                    "dtmf_inputs": self.dtmf_inputs,
                    "transcript_turns": self.memory.export_turns(),
                    "duration_seconds": max(1, int(round(time.monotonic() - self.started_monotonic))),
                },
            )

        if name == "record_lead_qualification":
            self.call_outcome = str(args.get("outcome") or "interested")
            self.lead_score = max(0, min(100, int(args.get("lead_score") or 0)))
            self.notes = str(args.get("notes") or "")
            return await self._post_internal(
                "/webhooks/internal/lead-call-result",
                {
                    "tenant_id": self.tenant_id,
                    "campaign_id": self.campaign_id or None,
                    "lead_id": self.lead_id,
                    "call_id": self.call_id or None,
                    "phone_e164": self.lead_phone_e164 or "+14155550100",
                    "call_outcome": self.call_outcome,
                    "lead_score": self.lead_score,
                    "contact_name": args.get("contact_name"),
                    "notes": self.notes,
                    "mark_dnc": False,
                    "tcpa_disclosure_played": self.tcpa_disclosure_played,
                    "dtmf_inputs": self.dtmf_inputs,
                    "transcript_turns": self.memory.export_turns(),
                    "duration_seconds": max(1, int(round(time.monotonic() - self.started_monotonic))),
                },
            )

        if name == "send_payment_link":
            if not (self.allow_in_call_payment_link and self.payment_links_enabled):
                return {"ok": False, "error": "In-call payment links disabled for this campaign or tier"}
            return {"ok": True, "queued": True, "amount_usd": args["amount_usd"]}

        if name == "transfer_hot_lead_to_human":
            if not self.transfer_hot_leads_to_human:
                return {"transferred": False, "reason": "Hot transfer disabled on campaign"}
            self.handled_by = "transferred_to_human"
            self.call_outcome = "transferred_human"
            summary = str(args.get("lead_summary") or "Hot prospect requested human closer")
            transfer_res: Dict[str, Any] = {"transferred": True, "summary": summary}
            if self.livekit_room_name:
                try:
                    transfer_res = await self._post_internal(
                        "/webhooks/internal/warm-transfer-linphone",
                        {
                            "tenant_id": self.tenant_id,
                            "lead_id": self.lead_id,
                            "room_name": self.livekit_room_name,
                            "lead_summary": summary,
                        },
                    )
                except Exception as exc:
                    transfer_res = {"transferred": False, "error": str(exc), "summary": summary}
            return transfer_res

        if name == "schedule_callback":
            self.call_outcome = "callback_requested"
            self.notes = str(args.get("callback_iso_or_note") or "")
            return {"scheduled": True, "note": self.notes}

        if name == "end_call":
            self.should_end_call = True
            return {"ended": True, "reason": str(args.get("reason") or "Prospect ended call")}

        return {"ok": True, "tool": name, "args": args}

    def on_participant_connected(self, participant_identity: str) -> bool:
        if str(participant_identity).startswith("human_rep_"):
            self.human_takeover_active = True
            self.ai_muted = True
            self.handled_by = "transferred_to_human"
            return True
        return False

    def on_dtmf_received(self, digit: str) -> None:
        clean = str(digit).strip()
        if clean:
            self.dtmf_inputs.append({"digit": clean, "at_offset_sec": round(time.monotonic() - self.started_monotonic, 2)})

    def prepare_opening_disclosure(self) -> str:
        """Return crisp 1-sentence recorded TCPA opener for outbound prospect and record in memory."""
        lead_biz = str(self.meta.get("lead_business_name") or "your team").strip()
        intro = f"Hi, this is TaloxTech's AI assistant calling for {lead_biz}—this brief call is recorded. Got 20 seconds?"
        self.tcpa_disclosure_played = True
        self.memory.add_turn("assistant", intro)
        return intro

    async def start_opening_disclosure(self) -> List[bytes]:
        intro = self.prepare_opening_disclosure()
        frames: List[bytes] = []
        async for frame in self.tts.stream_pcm_20ms(intro):
            if self.ai_muted:
                break
            frames.append(frame)
        return frames

    async def process_user_utterance(self, transcript: str) -> str:
        """Respond to a prospect utterance and run qualification/DNC tools when triggered."""
        if self.ai_muted or self.human_takeover_active:
            return ""
        lowered = (transcript or "").strip().lower()
        if any(phrase in lowered for phrase in _VOICEMAIL_IVR_PHRASES):
            self.amd_result = "machine"
            self.call_outcome = "voicemail"
            self.notes = "Auto-detected voicemail/IVR greeting"
            self.should_end_call = True
            self.memory.add_turn("user", transcript)
            reply = "I'll try you again another time. Have a great day!"
            self.memory.add_turn("assistant", reply)
            return reply
        if is_negative_sentiment_exit(transcript):
            await self.execute_tool("mark_lead_do_not_call", {"reason": "Caller requested opt-out"})
            return "Understood, I have removed your number right away. Apologies for the interruption."
        breaker = check_safety_breakers(
            elapsed_sec=time.monotonic() - self.started_monotonic,
            max_duration_sec=self.max_call_duration_sec,
        )
        if breaker:
            self.should_end_call = True
            return "Thanks so much for your time today. Have a great rest of your day!"
        self.current_stage = self.state_machine.advance_from_transcript(transcript)
        self.three_layer_memory.live_state.stage = self.current_stage
        self.three_layer_memory.add_turn("user", transcript)
        if is_farewell_utterance(transcript):
            self.should_end_call = True
        self.memory.add_turn("user", transcript)
        messages = self.memory.build_messages(self.system_prompt)
        battlecard = detect_worker_objection(transcript)
        if battlecard:
            self.last_detected_objection = str(battlecard.get("id") or "")
            messages.append(
                {
                    "role": "system",
                    "content": (
                        f"LIVE OBJECTION BATTLECARD ({battlecard.get('label')} — {battlecard.get('framework')}): "
                        f"Respond naturally in 1-2 short sentences using this angle: {battlecard.get('rebuttal')}"
                    ),
                }
            )
        _t0 = time.monotonic()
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

        if reply and any(p in reply.lower() for p in _INTERNAL_NARRATION_BLOCKLIST):
            reply = ""
            self.should_end_call = True
        if self.should_end_call and not reply:
            reply = (
                "Understood, I've removed your number and won't call again. Goodbye!"
                if self.dnc_marked
                else "Thanks for your time today. Have a great day, goodbye!"
            )
        _lat_ms = int(round((time.monotonic() - _t0) * 1000))
        self.turn_latencies_ms.append(_lat_ms)
        if reply:
            reply = sanitize_and_guard_tts(reply, allowed_fact_sheet=self.allowed_fact_sheet)
            reply = OutboundStateMachine.enforce_short_turn(reply, max_words=30)
            reply = normalize_for_tts(reply)
            self.three_layer_memory.add_turn("assistant", reply)
            self.memory.add_turn("assistant", reply)
        return reply

    def _build_call_scorecard(self) -> str:
        """Compute deterministic 0-100 sales execution & latency scorecard for continuous learning."""
        turns = self.memory.export_turns()
        user_turns = [t for t in turns if str(t.get("role")) == "user"]
        asst_turns = [t for t in turns if str(t.get("role")) == "assistant"]
        avg_ms = int(round(sum(self.turn_latencies_ms) / len(self.turn_latencies_ms))) if self.turn_latencies_ms else 0
        joined_asst = " ".join(str(t.get("content") or "").lower() for t in asst_turns)
        score = 0
        tips: List[str] = []
        if avg_ms == 0:
            pass
        elif avg_ms <= 900:
            score += 25
        elif avg_ms <= 1600:
            score += 15
            tips.append(f"Latency {avg_ms}ms (>900ms): tighten prompt/LLM.")
        else:
            score += 5
            tips.append(f"Slow replies ({avg_ms}ms): switch primary LLM to Groq fastest model.")
        if len(user_turns) >= 2:
            score += 25
        elif len(user_turns) == 1:
            score += 15
            tips.append("Only 1 prospect turn: sharpen opening micro-hook.")
        else:
            tips.append("0 prospect turns: no human engagement.")
        close_kws = ("demo", "whatsapp", "0323", "slot", "book", "calendar", "specialist", "transfer", "10 min", "60-second")
        if any(kw in joined_asst for kw in close_kws):
            score += 30
        else:
            tips.append("Missed close attempt: pitch demo/WhatsApp/slot after 1st answer.")
        if self.call_outcome in ("interested", "booked_meeting", "paid_deposit", "transferred_human", "callback_requested"):
            score += 20
        elif self.call_outcome == "not_interested":
            score += 10
        summary = f"[AUDIT {score}/100 | avg={avg_ms}ms | u={len(user_turns)} a={len(asst_turns)} | outcome={self.call_outcome}]"
        if tips:
            summary += " Tips: " + " ; ".join(tips)
        return summary
    async def finalize_and_report(self) -> Dict[str, Any]:
        """Always finalize outcome and release concurrency semaphore on disconnect."""
        turns = self.memory.export_turns()
        has_human_turn = any(str(t.get("role")) == "user" for t in turns)
        if self.amd_result == "machine":
            self.call_outcome = "voicemail"
        elif self.call_outcome == "no_answer" and has_human_turn and not self.dnc_marked:
            self.call_outcome = "completed"
        scorecard = self._build_call_scorecard()
        self.notes = f"{self.notes} | {scorecard}".strip(" |") if self.notes else scorecard
        return await self._post_internal(
            "/webhooks/internal/lead-call-result",
            {
                "tenant_id": self.tenant_id,
                "campaign_id": self.campaign_id or None,
                "lead_id": self.lead_id,
                "call_id": self.call_id or None,
                "phone_e164": self.lead_phone_e164 or "+14155550100",
                "call_outcome": self.call_outcome,
                "lead_score": self.lead_score,
                "notes": self.notes,
                "mark_dnc": self.dnc_marked,
                "amd_result": self.amd_result,
                "handled_by": self.handled_by,
                "tcpa_disclosure_played": self.tcpa_disclosure_played,
                "dtmf_inputs": self.dtmf_inputs,
                "transcript_turns": self.memory.export_turns(),
                "duration_seconds": max(1, int(round(time.monotonic() - self.started_monotonic))),
                "release_semaphore": True,
            },
        )
