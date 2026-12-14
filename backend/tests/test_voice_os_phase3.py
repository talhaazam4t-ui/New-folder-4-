"""Automated tests for Voice OS Phase 3: Open-Source Booking Engine & Voice AI Worker."""

import array
import asyncio
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.voice_os.core import audit as vos_audit
from app.voice_os.core import security as vos_security
from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.routers import appointments as vos_appointments_router
from app.voice_os.services.booking_service import booking_service
from tests.test_voice_os_phase2 import FakeSupabaseRestClient, _mint_user_jwt
from voice_worker.agent.prompt_builder import build_receptionist_system_prompt
from voice_worker.agent.receptionist import ReceptionistSession
from voice_worker.pipeline.amd_dsp import AnsweringMachineDetector
from voice_worker.pipeline.audio_denoise import AudioDenoiser
from voice_worker.pipeline.llm import is_farewell_utterance
from voice_worker.pipeline.stt import VoiceSttEngine, pcm16_to_wav_bytes, resample_pcm16
from voice_worker.pipeline.tts import VoiceTtsEngine, chunk_pcm_20ms
from voice_worker.pipeline.vad import SileroVadEngine


class GistConflictFakeDb(FakeSupabaseRestClient):
    """Fake DB enforcing overlapping slot rejection equivalent to PostgreSQL 23P01 GIST."""

    async def insert(self, table: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if table == "vos_appointments":
            start = datetime.fromisoformat(str(payload["start_time"]).replace("Z", "+00:00"))
            end = datetime.fromisoformat(str(payload["end_time"]).replace("Z", "+00:00"))
            for row in self.tables.get("vos_appointments", []):
                if row["tenant_id"] == payload["tenant_id"] and row.get("status") in ("confirmed", "rescheduled"):
                    r_start = datetime.fromisoformat(str(row["start_time"]).replace("Z", "+00:00"))
                    r_end = datetime.fromisoformat(str(row["end_time"]).replace("Z", "+00:00"))
                    if start < r_end and end > r_start:
                        raise HTTPException(
                            status_code=409,
                            detail="23P01: conflicting key value violates exclusion constraint no_overlapping_vos_tenant_appointments",
                        )
        return await super().insert(table, payload)


@pytest.fixture()
def booking_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-voice-os-jwt-secret")
    monkeypatch.setenv("VOICE_OS_INTERNAL_WEBHOOK_SECRET", "internal-secret-123")
    get_voice_os_settings.cache_clear()

    tables: Dict[str, List[Dict[str, Any]]] = {
        "vos_tenant_configs": [
            {
                "id": "cfg-1",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "business_name": "Beacon Dental",
                "slug": "beacon-dental",
                "plan_tier": "growth",
                "status": "active",
                "monthly_minute_limit": 1000,
                "minutes_used": 10.0,
                "timezone": "America/New_York",
                "booking_provider": "native_open_source",
                "booking_enabled": True,
                "booking_slot_duration_minutes": 30,
                "booking_buffer_minutes": 10,
                "caldav_enabled": False,
                "business_hours": {
                    "tuesday": {"open": "09:00", "close": "13:00", "closed": False},
                },
                "services": [{"name": "Cleaning", "price": "$120", "description": "Standard exam"}],
                "faqs": [{"question": "Do you take walk-ins?", "answer": "Appointments preferred."}],
            }
        ],
        "vos_appointments": [],
        "vos_calls": [
            {
                "id": "call-art-1",
                "tenant_id": "11111111-1111-1111-1111-111111111111",
                "livekit_room_name": "vos-11111111-abc",
                "status": "in_progress",
                "dtmf_inputs": [],
            }
        ],
        "vos_audit_logs": [],
    }
    fake_db = GistConflictFakeDb(tables)
    monkeypatch.setattr(vos_security, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_security, "get_service_supabase_client", lambda: fake_db)
    monkeypatch.setattr(vos_appointments_router, "get_user_supabase_client", lambda _jwt: fake_db)
    monkeypatch.setattr(vos_audit, "get_service_supabase_client", lambda: fake_db)
    app.dependency_overrides[vos_security.get_service_db] = lambda: fake_db

    yield fake_db
    app.dependency_overrides.clear()
    get_voice_os_settings.cache_clear()


def _make_sine_pcm(freq_hz: float, duration_sec: float = 0.2, sample_rate: int = 16000, amp: int = 4000) -> bytes:
    n = int(sample_rate * duration_sec)
    samples = array.array(
        "h",
        (int(amp * math.sin(2.0 * math.pi * freq_hz * (i / float(sample_rate)))) for i in range(n)),
    )
    return samples.tobytes()


def test_native_slots_double_booking_and_ics_download(booking_env) -> None:
    client = TestClient(app)
    token = _mint_user_jwt(
        sub="user-1",
        email="owner@beacondental.com",
        tenant_id="11111111-1111-1111-1111-111111111111",
    )

    slots_resp = client.get(
        "/api/v1/voice-os/appointments/slots",
        params={"date": "2027-01-12"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert slots_resp.status_code == 200
    body = slots_resp.json()
    assert body["booking_provider"] == "native_open_source"
    assert len(body["slots"]) == 8

    # First concurrent booking succeeds and generates valid .ics
    first_start = "2027-01-12T09:00:00-05:00"
    create_resp = client.post(
        "/api/v1/voice-os/appointments/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "customer_name": "Alice Smith",
            "customer_phone_e164": "+14155550111",
            "customer_email": "alice@example.com",
            "service_name": "Cleaning",
            "start_time_iso": first_start,
            "created_by": "ai_agent",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["status"] == "confirmed"
    assert "BEGIN:VCALENDAR" in created["ics_invite"]
    appt_id = created["appointment"]["id"]

    # Second overlapping booking is rejected (409 SLOT_ALREADY_TAKEN) with 3 alternatives
    conflict_resp = client.post(
        "/api/v1/voice-os/appointments/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "customer_name": "Bob Jones",
            "customer_phone_e164": "+14155550222",
            "service_name": "Cleaning",
            "start_time_iso": first_start,
        },
    )
    assert conflict_resp.status_code == 409
    err_details = conflict_resp.json()["error"]["details"]
    assert len(err_details["alternative_slots"]) == 3
    assert err_details["alternative_slots"][0]["display_local"] == "10:00 AM"

    # Also verify direct service GIST conflict handling even under race condition
    race_result = asyncio.run(
        booking_service.create_appointment(
            tenant_id="11111111-1111-1111-1111-111111111111",
            customer_name="Race User",
            customer_phone_e164="+14155550333",
            service_name="Cleaning",
            start_time_iso=first_start,
            db=booking_env,
            now_utc=datetime(2027, 1, 11, 12, 0, tzinfo=timezone.utc),
        )
    )
    assert race_result["status"] == "slot_already_taken"
    assert len(race_result["alternative_slots"]) == 3

    ics_resp = client.get(
        f"/api/v1/voice-os/appointments/{appt_id}/invite.ics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ics_resp.status_code == 200
    assert "text/calendar" in ics_resp.headers["content-type"]
    assert "BEGIN:VEVENT" in ics_resp.text


def test_voice_pipeline_denoise_vad_amd_stt_and_tts() -> None:
    denoiser = AudioDenoiser()
    speech_pcm = _make_sine_pcm(320.0, duration_sec=0.2, sample_rate=16000, amp=5000)
    assert denoiser.process_frame(speech_pcm, enabled=False) == speech_pcm
    denoised = denoiser.process_frame(speech_pcm, enabled=True)
    assert len(denoised) == len(speech_pcm)

    vad = SileroVadEngine(min_speech_duration=0.1, min_silence_duration=0.3, activation_threshold=0.5)
    silence_pcm = b"\x00" * 3200
    silent_dec = vad.process_frame(silence_pcm, ai_currently_speaking=True)
    assert silent_dec.is_speech is False
    assert silent_dec.barge_in_triggered is False

    speech_dec = vad.process_frame(speech_pcm, ai_currently_speaking=True)
    assert speech_dec.is_speech is True
    assert speech_dec.barge_in_triggered is True

    amd = AnsweringMachineDetector(sample_rate=16000)
    voicemail_beep = _make_sine_pcm(1200.0, duration_sec=0.3, sample_rate=16000, amp=6000)
    assert amd.analyze_pcm(voicemail_beep) == "machine"
    assert amd.analyze_pcm(speech_pcm, continuous_speech_seconds=0.8) == "human"

    # Resampling 8kHz -> 16kHz doubles sample count cleanly
    pcm_8k = _make_sine_pcm(300.0, duration_sec=0.1, sample_rate=8000, amp=4000)
    pcm_16k = resample_pcm16(pcm_8k, src_rate=8000, dst_rate=16000)
    assert len(pcm_16k) == 3200
    wav_bytes = pcm16_to_wav_bytes(pcm_16k, sample_rate=16000)
    assert wav_bytes[:4] == b"RIFF"

    stt = VoiceSttEngine()
    stt._transcribe_wav_sync = lambda _wav, _lang: "hello i want to book tomorrow"  # type: ignore[method-assign]
    transcript = asyncio.run(stt.transcribe_pcm(pcm_8k, sample_rate=8000, provider_override="faster_whisper"))
    assert "book tomorrow" in transcript

    tts = VoiceTtsEngine()
    assert tts.select_engine(requested_engine="piper", language="en") == "piper"
    assert tts.select_engine(requested_engine="kokoro", language="en") == "kokoro"
    assert tts.select_engine(requested_engine="kokoro", language="ur") == "edge_tts"
    assert tts.select_engine(requested_engine="piper", language="en", text="سلام") == "edge_tts"
    pcm_out = asyncio.run(tts.synthesize_pcm("Appointment confirmed for Tuesday.", language="en", tts_engine="piper"))
    assert len(pcm_out) > 0
    frames = chunk_pcm_20ms(pcm_out, sample_rate=24000)
    assert all(len(f) == 960 for f in frames)
    assert is_farewell_utterance("Okay, bye!") is True
    assert is_farewell_utterance("Allah hafiz") is True
    assert is_farewell_utterance("I want to book an appointment for tomorrow at 3pm") is False


def test_prompt_isolation_receptionist_session_and_call_artifact(booking_env) -> None:
    tenant_cfg = booking_env.tables["vos_tenant_configs"][0]
    prompt = build_receptionist_system_prompt(tenant_cfg)
    assert "Beacon Dental" in prompt
    assert "Cleaning" in prompt
    assert "recording" in prompt.lower()
    assert "NEVER collect credit card numbers" in prompt
    assert "Other Clinic" not in prompt

    with pytest.raises(ValueError, match="tenant_id"):
        ReceptionistSession(room_metadata={"call_id": "c1"})

    session = ReceptionistSession(
        room_metadata={
            "tenant_id": "11111111-1111-1111-1111-111111111111",
            "call_id": "call-art-1",
            "livekit_room_name": "vos-11111111-abc",
        },
        tenant_config=tenant_cfg,
    )
    asyncio.run(session.start_opening_disclosure())
    assert session.tcpa_disclosure_played is True
    assert len(session.prepare_opening_disclosure().split()) <= 26

    end_res = asyncio.run(session.toolkit.execute_tool("end_call", {"reason": "Caller said goodbye"}))
    assert end_res["ended"] is True

    session.on_dtmf_received("1")
    assert session.dtmf_inputs[0]["digit"] == "1"

    event_notice = session.on_redis_event({"event": "payment_confirmed", "amount_cents": 12000, "currency": "USD"})
    assert event_notice and "120.00 USD" in event_notice

    assert session.check_idle_state(13.0) == "check_in"
    assert session.check_idle_state(26.0) == "hangup"

    took_over = session.on_participant_connected("human_rep_user99")
    assert took_over is True
    assert session.ai_muted is True
    assert session.handled_by == "transferred_to_human"

    client = TestClient(app)
    artifact_res = client.post(
        "/api/v1/voice-os/webhooks/internal/call-artifact",
        headers={"X-Voice-OS-Secret": "internal-secret-123"},
        json={
            "call_id": "call-art-1",
            "tenant_id": "11111111-1111-1111-1111-111111111111",
            "ai_summary": "Caller booked teeth cleaning and pressed 1 to confirm.",
            "caller_intent": "book_appointment",
            "sentiment": "positive",
            "appointment_booked": True,
            "transcript_turns": session.memory.export_turns(),
            "dtmf_inputs": session.dtmf_inputs,
            "tcpa_disclosure_played": session.tcpa_disclosure_played,
            "amd_result": "human",
            "duration_seconds": 120,
            "handled_by": session.handled_by,
        },
    )
    assert artifact_res.status_code == 200
    assert artifact_res.json()["saved"] is True
    assert artifact_res.json()["minutes_billed"] == 2.0
    assert booking_env.tables["vos_tenant_configs"][0]["minutes_used"] == 12.0


def test_niche_yaml_library_and_compiler() -> None:
    from app.voice_os.services.prompt_templates import (
        compile_industry_prompt,
        get_niche_yaml_template,
        load_niche_index,
    )

    items = load_niche_index()
    assert len(items) >= 500
    first_slug = items[0]["slug"]
    tpl = get_niche_yaml_template(first_slug)
    assert tpl is not None
    for ph in ("{{business_name}}", "{{business_hours}}", "{{services_list}}", "{{booking_link}}"):
        assert ph in tpl["template_body"]
    compiled = compile_industry_prompt(
        tpl["template_body"],
        {
            "business_name": "Apex Clinic",
            "business_hours": "9 AM - 5 PM",
            "services_offered": "Consultations and Care",
            "booking_link": "https://cal.example.com",
        },
    )
    assert "Apex Clinic" in compiled
    assert "Consultations and Care" in compiled
    assert "{{" not in compiled
