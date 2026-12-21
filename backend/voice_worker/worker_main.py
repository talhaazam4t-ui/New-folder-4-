"""LiveKit Agents CLI entrypoint routing inbound, onboarding, and outbound calls."""

import asyncio
from collections import deque
import json
import logging
import os
import re
import signal
import sys
import time
from typing import Any, Deque, Dict, Iterable, Optional

import httpx

from voice_worker.agent.lead_outreach_agent import LeadOutreachAgentSession
from voice_worker.agent.onboarding_agent import OnboardingAgentSession
from voice_worker.agent.receptionist import ReceptionistSession
from voice_worker.call_turn_logger import CallTurnLogger, estimate_spoken_prefix
from voice_worker.config import VoiceWorkerSettings, get_worker_settings
from voice_worker.pipeline.tts import prewarm_kokoro, prewarm_piper
from voice_worker.pipeline.vad import SileroVadEngine

logger = logging.getLogger("voice_worker.main")

try:
    from livekit import agents, rtc  # type: ignore[import-untyped]
except Exception:
    agents = None
    rtc = None

try:
    import redis.asyncio as aioredis  # type: ignore[import-untyped]
except Exception:
    aioredis = None

_E164_RE = re.compile(r"\+?[1-9]\d{9,14}")


def is_manual_dial_room(room_metadata: Dict[str, Any] | str, room_name: str = "") -> bool:
    """Return True when a room is a human-only manual dial (browser or Linphone bridge)."""
    meta = json.loads(room_metadata) if isinstance(room_metadata, str) else dict(room_metadata or {})
    source_mode = str(meta.get("source_mode") or "").strip().lower()
    call_type = str(meta.get("call_type") or "").strip().lower()
    rname = str(room_name or meta.get("livekit_room_name") or "").strip().lower()
    return (
        source_mode in ("manual_browser", "manual_bridge")
        or call_type == "manual"
        or rname.startswith("manual-")
    )


def create_session_for_room(room_metadata: Dict[str, Any] | str) -> Any:
    """Instantiate the correct Voice OS agent session based on room_metadata['call_type']."""
    meta = json.loads(room_metadata) if isinstance(room_metadata, str) else dict(room_metadata or {})
    call_type = str(meta.get("call_type") or "inbound").strip().lower()
    direction = str(meta.get("direction") or "").strip().lower()
    source_mode = str(meta.get("source_mode") or "").strip().lower()

    if call_type == "outbound_onboarding":
        return OnboardingAgentSession(room_metadata=meta)
    if call_type == "outbound_lead" or direction == "outbound" or source_mode == "ai_agent":
        if not meta.get("lead_id"):
            meta["lead_id"] = str(meta.get("call_id") or "outbound_lead")
        return LeadOutreachAgentSession(room_metadata=meta)
    return ReceptionistSession(room_metadata=meta)


async def _resolve_room_metadata(ctx: Any, cfg: VoiceWorkerSettings) -> Dict[str, Any]:
    """Parse room metadata, querying backend DID routing when inbound SIP rooms omit metadata."""
    raw_meta = getattr(ctx.room, "metadata", "") or ""
    parsed: Dict[str, Any] = {}
    if isinstance(raw_meta, dict):
        parsed = dict(raw_meta)
    elif isinstance(raw_meta, str) and raw_meta.strip():
        try:
            obj = json.loads(raw_meta)
            if isinstance(obj, dict):
                parsed = obj
        except Exception:
            parsed = {}

    room_name = str(getattr(ctx.room, "name", "") or "vos-inbound-room")
    if parsed.get("tenant_id"):
        parsed.setdefault("livekit_room_name", room_name)
        return parsed

    # Extract dialed DID / caller E.164 from SIP participant attributes or LiveKit SIP room name
    callee_e164 = "+12056099466"
    caller_e164 = "+10000000000"
    remote_map = getattr(ctx.room, "remote_participants", None) or {}
    participants = remote_map.values() if isinstance(remote_map, dict) else []
    for p in participants:
        attrs = getattr(p, "attributes", None) or {}
        trunk_num = attrs.get("sip.trunkPhoneNumber") or attrs.get("sip.calledNumber")
        phone_num = attrs.get("sip.phoneNumber")
        if trunk_num:
            callee_e164 = str(trunk_num)
        if phone_num:
            caller_e164 = str(phone_num)

    match = _E164_RE.search(room_name)
    if match and callee_e164 == "+12056099466":
        candidate = match.group(0)
        callee_e164 = candidate if candidate.startswith("+") else f"+{candidate}"

    try:
        url = f"{cfg.backend_api_url.rstrip('/')}/webhooks/asterisk-route"
        headers = {
            "X-Voice-OS-Secret": cfg.internal_webhook_secret,
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(
                url,
                headers=headers,
                json={
                    "callee_e164": callee_e164,
                    "caller_e164": caller_e164,
                    "sip_call_id": room_name,
                },
            )
        if resp.status_code == 200:
            route_body = resp.json() or {}
            resolved = dict(route_body.get("room_metadata") or {})
            if resolved.get("tenant_id"):
                resolved["livekit_room_name"] = room_name
                resolved.setdefault("call_id", route_body.get("call_id") or room_name)
                return resolved
    except Exception as exc:
        logger.warning("Inbound DID metadata lookup fallback triggered for room %s: %s", room_name, exc)

    return {
        "tenant_id": "39ee09ac-9d82-4761-8738-ba2fd62f28a3",
        "call_id": room_name,
        "livekit_room_name": room_name,
        "business_name": "TeloxTech",
        "call_type": "inbound",
        "stt_engine": cfg.stt_provider,
        "tts_engine": cfg.tts_provider,
        "voice_id": cfg.kokoro_default_voice,
        "language": "en",
        "enable_rnnoise": True,
        "enable_silero_vad": True,
    }


def _session_audio_prefs(session: Any, cfg: VoiceWorkerSettings) -> Dict[str, Any]:
    tcfg = getattr(session, "tenant_config", None) or getattr(session, "meta", None) or {}
    requested_tts = str(tcfg.get("tts_engine") or "").strip().lower()
    if cfg.force_fast_tts and cfg.tts_provider == "piper" and requested_tts in ("", "kokoro"):
        effective_tts = "piper"
    else:
        effective_tts = requested_tts or cfg.tts_provider
    return {
        "language": str(tcfg.get("language") or "en"),
        "voice_id": tcfg.get("voice_id") or cfg.kokoro_default_voice,
        "stt_engine": tcfg.get("stt_engine") or cfg.stt_provider,
        "tts_engine": effective_tts,
        "enable_rnnoise": bool(tcfg.get("enable_rnnoise", True)),
    }


async def entrypoint(ctx: Any) -> None:
    """LiveKit Agent job entrypoint invoked per inbound/outbound SIP room."""
    cfg = get_worker_settings()
    await ctx.connect()
    room_meta = await _resolve_room_metadata(ctx, cfg)
    room_name = str(getattr(ctx.room, "name", "") or "")
    if is_manual_dial_room(room_meta, room_name):
        logger.info("Manual dial room %s — AI worker standing down", room_name)
        return
    session = create_session_for_room(room_meta)

    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, session.vad.try_load_livekit_vad)

    local_participant = getattr(ctx.room, "local_participant", None)
    if rtc is None or local_participant is None:
        # Lightweight non-WebRTC / unit-test execution path
        try:
            await session.start_opening_disclosure()
        finally:
            if isinstance(session, OnboardingAgentSession):
                await session.finalize_on_disconnect()
            elif isinstance(session, LeadOutreachAgentSession):
                await session.finalize_and_report()
            else:
                await session.finalize_and_report_call()
        return

    audio_source = rtc.AudioSource(24000, 1, queue_size_ms=1500)
    local_track = rtc.LocalAudioTrack.create_audio_track("vos-ai-voice", audio_source)
    await local_participant.publish_track(
        local_track,
        rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE),
    )

    prefs = _session_audio_prefs(session, cfg)
    turn_logger = CallTurnLogger(
        tenant_id=str(getattr(session, "tenant_id", "") or "unknown"),
        call_id=str(getattr(session, "call_id", "") or getattr(ctx.room, "name", "") or "unknown"),
    )
    speak_lock = asyncio.Lock()
    barge_in_event = asyncio.Event()
    disconnect_event = asyncio.Event()
    ai_speaking = False
    background_tasks: set[asyncio.Task[Any]] = set()

    def _spawn(coro: Any) -> None:
        task = asyncio.create_task(coro)
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)

    async def _play_24k_frames(frames: Iterable[bytes]) -> None:
        nonlocal ai_speaking
        async with speak_lock:
            barge_in_event.clear()
            ai_speaking = True
            try:
                for frame in frames:
                    if session.ai_muted or barge_in_event.is_set() or disconnect_event.is_set():
                        audio_source.clear_queue()
                        break
                    samples = len(frame) // 2
                    if samples <= 0:
                        continue
                    await audio_source.capture_frame(rtc.AudioFrame(frame, 24000, 1, samples))
            finally:
                ai_speaking = False

    async def _speak_text(text: str) -> tuple[str, bool, Optional[int]]:
        nonlocal ai_speaking
        if not text.strip() or session.ai_muted or disconnect_event.is_set():
            return "", False, None
        spoken_frames = 0
        expected_frames = 0
        interrupted = False
        first_frame_ns: Optional[int] = None
        async with speak_lock:
            barge_in_event.clear()
            ai_speaking = True
            try:
                async for frame in session.tts.stream_pcm_20ms(
                    text,
                    voice_id=prefs["voice_id"],
                    language=prefs["language"],
                    tts_engine=prefs["tts_engine"],
                    sample_rate=24000,
                ):
                    expected_frames += 1
                    if session.ai_muted or barge_in_event.is_set() or disconnect_event.is_set():
                        interrupted = barge_in_event.is_set()
                        audio_source.clear_queue()
                        break
                    samples = len(frame) // 2
                    if samples > 0:
                        if first_frame_ns is None:
                            first_frame_ns = time.monotonic_ns()
                        await audio_source.capture_frame(rtc.AudioFrame(frame, 24000, 1, samples))
                        spoken_frames += 1
            finally:
                ai_speaking = False
        if interrupted:
            spoken_txt = estimate_spoken_prefix(text, spoken_frames, max(expected_frames, spoken_frames + 1))
            if hasattr(session, "memory") and getattr(session.memory, "turns", None):
                last_turn = session.memory.turns[-1]
                if getattr(last_turn, "role", None) == "assistant":
                    last_turn.content = spoken_txt
            return spoken_txt, True, first_frame_ns
        return text, False, first_frame_ns

    async def _handle_utterance(pcm_16k: bytes) -> None:
        if session.ai_muted or disconnect_event.is_set():
            return
        try:
            eou_ns = time.monotonic_ns()
            transcript = await session.stt.transcribe_pcm(
                pcm_16k,
                sample_rate=16000,
                language=prefs["language"],
                provider_override=prefs["stt_engine"],
            )
            stt_done_ns = time.monotonic_ns()
            cleaned = transcript.strip()
            if not cleaned or len(cleaned) < 2:
                return
            logger.info("Caller STT [%s]: %s", session.tenant_id, cleaned)
            reply = await session.process_user_utterance(cleaned)
            llm_done_ns = time.monotonic_ns()
            spoken_text = ""
            was_interrupted = False
            first_frame_ns: Optional[int] = None
            if reply and not session.ai_muted:
                logger.info("Agent Reply [%s]: %s", session.tenant_id, reply)
                spoken_text, was_interrupted, first_frame_ns = await _speak_text(reply)
            turn_logger.record_turn(
                user_transcript=cleaned,
                agent_generated_text=reply or "",
                agent_spoken_text=spoken_text,
                was_interrupted=was_interrupted,
                eou_ns=eou_ns,
                stt_done_ns=stt_done_ns,
                llm_first_token_ns=llm_done_ns,
                tts_first_frame_ns=first_frame_ns,
                llm_provider_model=prefs.get("llm_model"),
                conversation_stage=getattr(session, "current_stage", None),
                context_message_count=len(getattr(getattr(session, "memory", None), "turns", []) or []),
            )
            if getattr(session, "should_end_call", False):
                logger.info("Auto-ending call for tenant %s after farewell.", session.tenant_id)
                await asyncio.sleep(0.45)
                disconnect_event.set()
                try:
                    if hasattr(ctx.room, "disconnect"):
                        await ctx.room.disconnect()
                except Exception as exc:
                    logger.debug("Room disconnect cleanup note: %s", exc)
        except Exception as exc:
            logger.error("Voice utterance pipeline error for tenant %s: %s", session.tenant_id, exc)

    async def _consume_remote_audio(track: Any, participant_identity: str) -> None:
        if participant_identity.startswith("human_rep_"):
            session.on_participant_connected(participant_identity)
            audio_source.clear_queue()
            return

        stream = rtc.AudioStream(track, sample_rate=16000, num_channels=1, frame_size_ms=20)
        pre_roll: Deque[bytes] = deque(maxlen=5)
        speech_buf = bytearray()
        capturing = False
        try:
            async for event in stream:
                if disconnect_event.is_set():
                    break
                if session.ai_muted:
                    speech_buf.clear()
                    capturing = False
                    continue

                raw_pcm = bytes(event.frame.data)
                denoised = await asyncio.to_thread(
                    session.denoiser.process_frame, raw_pcm, enabled=prefs["enable_rnnoise"]
                )
                vad_dec = await asyncio.to_thread(
                    session.vad.process_frame, denoised, ai_currently_speaking=ai_speaking
                )

                if vad_dec.barge_in_triggered and ai_speaking:
                    barge_in_event.set()
                    audio_source.clear_queue()

                if vad_dec.is_speech:
                    if not capturing:
                        capturing = True
                        for pre_frame in pre_roll:
                            speech_buf.extend(pre_frame)
                    speech_buf.extend(denoised)
                elif capturing:
                    speech_buf.extend(denoised)
                    if vad_dec.endpoint_silence_reached:
                        utterance_bytes = bytes(speech_buf)
                        speech_buf.clear()
                        capturing = False
                        if len(utterance_bytes) >= 4800:  # >= 150ms @ 16kHz 16-bit mono
                            _spawn(_handle_utterance(utterance_bytes))
                else:
                    pre_roll.append(denoised)
        except Exception as exc:
            logger.info("Audio stream closed for %s: %s", participant_identity, exc)

    async def _watch_redis_call_events() -> None:
        call_id = getattr(session, "call_id", "")
        if aioredis is None or not cfg.redis_url or not call_id or not hasattr(session, "on_redis_event"):
            return
        client = aioredis.from_url(cfg.redis_url, decode_responses=True)
        pubsub = client.pubsub()
        try:
            await pubsub.subscribe(f"call_events:{call_id}")
            while not disconnect_event.is_set():
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("data"):
                    payload = json.loads(str(msg["data"]))
                    notice = session.on_redis_event(payload)
                    if notice and not session.ai_muted:
                        reply = await session.process_user_utterance("Please confirm if you received my payment.")
                        if reply:
                            await _speak_text(reply)
        except Exception as exc:
            logger.debug("Redis call_events listener closed: %s", exc)
        finally:
            try:
                await pubsub.close()
                await client.aclose()
            except Exception:
                pass

    def _on_participant_connected(participant: Any) -> None:
        identity = str(getattr(participant, "identity", "") or "")
        if session.on_participant_connected(identity):
            barge_in_event.set()
            audio_source.clear_queue()

    def _on_participant_disconnected(_participant: Any) -> None:
        remote_map = getattr(ctx.room, "remote_participants", None) or {}
        remaining = [
            p
            for p in (remote_map.values() if isinstance(remote_map, dict) else [])
            if not str(getattr(p, "identity", "")).startswith("agent-")
        ]
        if not remaining:
            disconnect_event.set()

    def _on_track_subscribed(track: Any, _publication: Any, participant: Any) -> None:
        if getattr(track, "kind", None) == rtc.TrackKind.KIND_AUDIO:
            identity = str(getattr(participant, "identity", "") or "")
            _spawn(_consume_remote_audio(track, identity))

    def _on_dtmf(sip_dtmf: Any) -> None:
        digit = getattr(sip_dtmf, "digit", "")
        session.on_dtmf_received(str(digit))

    def _on_room_disconnected(*_args: Any) -> None:
        disconnect_event.set()

    if hasattr(ctx.room, "on"):
        ctx.room.on("participant_connected", _on_participant_connected)
        ctx.room.on("participant_disconnected", _on_participant_disconnected)
        ctx.room.on("track_subscribed", _on_track_subscribed)
        ctx.room.on("sip_dtmf_received", _on_dtmf)
        ctx.room.on("disconnected", _on_room_disconnected)

    # Subscribe to any already-present remote participant audio tracks
    remote_map = getattr(ctx.room, "remote_participants", None) or {}
    for remote_p in (remote_map.values() if isinstance(remote_map, dict) else []):
        p_id = str(getattr(remote_p, "identity", "") or "")
        _on_participant_connected(remote_p)
        pubs = getattr(remote_p, "track_publications", None) or {}
        for pub in (pubs.values() if isinstance(pubs, dict) else []):
            trk = getattr(pub, "track", None)
            if trk is not None and getattr(trk, "kind", None) == rtc.TrackKind.KIND_AUDIO:
                _spawn(_consume_remote_audio(trk, p_id))

    _spawn(_watch_redis_call_events())

    try:
        if hasattr(session, "prepare_opening_disclosure"):
            opening_text = session.prepare_opening_disclosure()
            await _speak_text(opening_text)
        else:
            opening_frames = await session.start_opening_disclosure()
            await _play_24k_frames(opening_frames)
        await disconnect_event.wait()
    finally:
        disconnect_event.set()
        for task in list(background_tasks):
            task.cancel()
        if background_tasks:
            await asyncio.gather(*background_tasks, return_exceptions=True)

        if isinstance(session, OnboardingAgentSession):
            await session.finalize_on_disconnect()
        elif isinstance(session, LeadOutreachAgentSession):
            await session.finalize_and_report()
        else:
            await session.finalize_and_report_call()

        await turn_logger.flush_at_call_end(
            supabase_url=getattr(cfg, "supabase_url", "") or os.getenv("SUPABASE_URL", ""),
            service_role_key=getattr(cfg, "supabase_service_role_key", "") or os.getenv("SUPABASE_SERVICE_ROLE_KEY", ""),
            qa_base_url=cfg.backend_api_url,
            internal_secret=cfg.internal_webhook_secret,
        )


def _install_sigterm_handler() -> None:
    def _graceful_exit(_signum: int, _frame: Any) -> None:
        logger.info("Voice Worker received shutdown signal; exiting cleanly.")
        sys.exit(0)

    signal.signal(signal.SIGTERM, _graceful_exit)
    signal.signal(signal.SIGINT, _graceful_exit)


def prewarm(proc: Any) -> None:
    """Preload Silero VAD, fast Piper ONNX (and Kokoro when needed) once per idle worker process."""
    cfg = get_worker_settings()
    try:
        vad_ok = SileroVadEngine().try_load_livekit_vad() is not None
    except Exception as exc:
        logger.warning("Silero VAD prewarm failed: %s", exc)
        vad_ok = False
    try:
        piper_ok = prewarm_piper(cfg.model_cache_dir, cfg.piper_model_name)
    except Exception as exc:
        logger.warning("Piper TTS prewarm failed: %s", exc)
        piper_ok = False
    kokoro_ok = False
    if cfg.tts_provider == "kokoro" or not piper_ok:
        try:
            kokoro_ok = prewarm_kokoro(cfg.model_cache_dir, cfg.kokoro_default_voice)
        except Exception as exc:
            logger.warning("Kokoro TTS prewarm failed: %s", exc)
            kokoro_ok = False
    if hasattr(proc, "userdata") and isinstance(proc.userdata, dict):
        proc.userdata["vad_prewarmed"] = vad_ok
        proc.userdata["piper_prewarmed"] = piper_ok
        proc.userdata["kokoro_prewarmed"] = kokoro_ok
    logger.info("Worker process prewarm complete (vad=%s, piper=%s, kokoro=%s)", vad_ok, piper_ok, kokoro_ok)


def main() -> None:
    """Start the LiveKit Worker process with pre-warmed Kokoro TTS & Silero VAD."""
    logging.basicConfig(level=logging.INFO)
    _install_sigterm_handler()
    cfg = get_worker_settings()
    if agents is None:
        raise RuntimeError("livekit-agents package is required to start the LiveKit worker runtime")
    opts = agents.WorkerOptions(
        entrypoint_fnc=entrypoint,
        prewarm_fnc=prewarm,
        initialize_process_timeout=45.0,
        load_threshold=0.85,
        num_idle_processes=1,
        max_retry=3,
        ws_url=cfg.livekit_url,
        api_key=cfg.livekit_api_key,
        api_secret=cfg.livekit_api_secret,
    )
    agents.cli.run_app(opts)


if __name__ == "__main__":
    main()
