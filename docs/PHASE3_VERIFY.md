# Phase 3 Verification Guide — Open-Source Booking Engine & Voice AI Worker

## 1. Local Automated Tests (No Live Paid Keys Required)
```bash
pytest -q backend/tests/test_voice_os_phase3.py backend/tests/test_voice_os_phase2.py backend/tests/test_health.py backend/tests/test_office_receptionist.py
```

## 2. Ubuntu VPS Deployment: Build & Start `voice-worker` + Optional Radicale CalDAV
1. Ensure `.env.voice-os` includes Phase 3 settings (`STT_PROVIDER`, `WHISPER_MODEL_SIZE`, `LLM_PROVIDER`, `TTS_PROVIDER`, `MODEL_CACHE_DIR`, `MAX_WORKER_CONCURRENT_JOBS`, optional `RADICALE_URL` / `RADICALE_PASSWORD`).
2. Validate Compose file:
   ```bash
   docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os config
   ```
3. Build and start the Voice Worker:
   ```bash
   docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os up -d --build voice-worker
   docker logs -f --tail 80 vos-voice-worker
   ```
   Confirm `Downloading Kokoro-82M ONNX weights to /models...` completes on first boot and caches `kokoro-v1.0.onnx` + `voices-v1.0.bin` inside the persistent `vos_models_cache` Docker volume.
4. Optional self-hosted Radicale CalDAV server (~30–96 MB RAM):
   ```bash
   docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os --profile calendar up -d radicale
   ```

## 3. End-to-End Inbound SIP Call & Supabase Verification
1. Place a test call to your Telnyx DID pointing to `sip:<DID>@voice.teloxtech.stream:5060`.
2. Watch Asterisk -> LiveKit SIP -> `vos-voice-worker` logs:
   ```bash
   docker logs -f --tail 50 vos-asterisk
   docker logs -f --tail 50 vos-voice-worker
   ```
3. Verify the brief TCPA disclosure plays, test barge-in while AI speaks, and ask to book an appointment slot.
4. Confirm both the call artifact and GIST-protected booking row in Supabase (`pmmduhflikdvddzpgwsi`):
   ```sql
   SELECT id, caller_e164, status, tcpa_disclosure_played, dtmf_inputs, duration_seconds, summary
   FROM public.vos_calls
   ORDER BY started_at DESC
   LIMIT 5;

   SELECT id, customer_name, service_name, start_time, end_time, status, ics_uid
   FROM public.vos_appointments
   ORDER BY created_at DESC
   LIMIT 5;
   ```
5. Download the generated calendar invite from Render:
   ```bash
   curl -H "Authorization: Bearer <TENANT_JWT>" \
     https://teloxtech.stream/api/v1/voice-os/appointments/<APPOINTMENT_ID>/invite.ics
   ```
