# Phase 6 Verification Guide — Voice OS Frontend & Static Export

## 1. Environment Variables (`frontend/.env.local`)
Copy `frontend/.env.local.example` and populate **ONLY** the 4 public client-side keys:
- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `NEXT_PUBLIC_API_BASE_URL` (e.g. `https://teloxtech.stream` or `http://127.0.0.1:8000`)
- `NEXT_PUBLIC_LIVEKIT_URL` (e.g. `wss://voice.teloxtech.stream`)

Never place `SUPABASE_SERVICE_ROLE_KEY`, DeepSeek/Groq API keys, Telnyx SIP credentials, or webhook secrets inside `frontend/`.

## 2. Render Static Site / FastAPI Build Verification
From `frontend/`:
```powershell
$env:NODE_OPTIONS="--max-old-space-size=1024"
npx tsc --noEmit
npm run lint
npm run build
```
Render settings:
- **Build Command**: `npm install && npm run build`
- **Publish Directory**: `frontend/out`

## 3. Local Chrome End-to-End Verification Checklist (`http://localhost:3000`)
1. Confirm legacy `/receptionist`, `/onboarding`, and `/dashboard` pages render normally with zero regressions.
2. Open `/voice-os` as **Super Admin**:
   - Inspect `/voice-os/admin` health indicators (Supabase, Redis, LiveKit).
   - Provision/edit a tenant on `/voice-os/admin/tenants` (`stt_engine`, `tts_engine`, `enable_rnnoise`, `enable_silero_vad`).
   - Add a Telnyx SIP DID (verify `STIR/SHAKEN` badge) and assign it on `/voice-os/admin/numbers`.
   - Open `/voice-os/admin/handoff` and verify real-time SSE connection & `LiveCallConsole` controls.
3. Open `/voice-os` as **Starter** tenant:
   - Verify `/voice-os/client/analytics`, `/payments`, `/leads`, and `/campaigns` display `<TierLockedCard />`.
   - Test `/voice-os/onboarding` 3-mode wizard and `/voice-os/client` AI/Hybrid/Human toggle.
4. Open `/voice-os` as **Enterprise** tenant:
   - Queue an OSM Lead Discovery search on `/voice-os/client/leads`, bulk-approve a test lead, create/approve a campaign via the Compliance Modal (`confirm_compliance: true`), and test Start/Pause.
5. Inspect Chrome DevTools Network & Bundle search to confirm zero `service_role` or private provider keys appear in the compiled static assets.
