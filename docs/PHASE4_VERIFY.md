# Phase 4 Verification Guide — AI Auto-Onboarding & Human Representative Handoff

## 1. Local Automated Tests
```bash
pytest -q backend/tests/test_voice_os_phase4.py backend/tests/test_voice_os_phase3.py backend/tests/test_voice_os_phase2.py backend/tests/test_health.py backend/tests/test_office_receptionist.py
```

## 2. Ubuntu VPS Deployment: Start `onboarding-dispatcher`
Ensure `.env.voice-os` defines `ONBOARDING_OUTBOUND_DID`, `ADMIN_HUMAN_REP_PHONE_E164`, and `ONBOARDING_RETRY_DELAY_SECONDS=900`, then run:
```bash
docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os up -d --build onboarding-dispatcher voice-worker
docker logs -f --tail 50 vos-onboarding-dispatcher
```

## 3. Triggering AI Onboarding (`ai_call`) vs Human Onboarding (`human_call`)
1. Start an AI onboarding call (requires explicit consent flag):
   ```bash
   curl -X POST https://teloxtech.stream/api/v1/voice-os/onboarding/start \
     -H "Authorization: Bearer <TENANT_JWT>" \
     -H "Content-Type: application/json" \
     -d '{"requested_mode":"ai_call","target_phone_e164":"+14155550199","auto_apply_to_profile":true,"consent_confirmed":true}'
   ```
   Inspect Redis `queue:onboarding_calls`, Asterisk PJSIP outbound dialplan logs (`docker logs -f vos-asterisk`), and LiveKit room `onboarding-*` inside `vos-voice-worker`.
2. Start a Human Representative onboarding request:
   ```bash
   curl -X POST https://teloxtech.stream/api/v1/voice-os/onboarding/start \
     -H "Authorization: Bearer <TENANT_JWT>" \
     -H "Content-Type: application/json" \
     -d '{"requested_mode":"human_call","target_phone_e164":"+14155550199","consent_confirmed":true}'
   ```
3. Watch real-time SSE alerts & claim/dial from the Admin/Human Rep queue:
   - `GET /api/v1/voice-os/handoff/stream`
   - `GET /api/v1/voice-os/handoff/queue`
   - `POST /api/v1/voice-os/handoff/queue/{item_id}/claim`
   - `POST /api/v1/voice-os/handoff/queue/{item_id}/dial-client`
   - `POST /api/v1/voice-os/handoff/queue/{item_id}/resolve`

## 4. Verify Applied Tenant Config & Audit Trail in Supabase (`pmmduhflikdvddzpgwsi`)
```sql
SELECT tenant_id, business_name, onboarding_status, booking_provider, booking_enabled, retell_agent_id, calcom_event_type_id
FROM public.vos_tenant_configs
ORDER BY updated_at DESC
LIMIT 5;

SELECT id, request_type, priority, status, assigned_rep_id, created_at
FROM public.vos_human_handoff_queue
ORDER BY created_at DESC
LIMIT 5;

SELECT action, target_table, target_id, created_at
FROM public.vos_audit_logs
WHERE action LIKE 'vos_onboarding%' OR action LIKE 'vos_handoff%'
ORDER BY created_at DESC
LIMIT 10;
```
