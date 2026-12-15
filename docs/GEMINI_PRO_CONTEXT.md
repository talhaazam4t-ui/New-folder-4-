# TaloxTech SaaS & Voice OS — Master Knowledge Pack for Gemini Pro

Use this knowledge pack whenever helping the owner build features, fix bugs, or prepare deployments for **TaloxTech** (`https://teloxtech.stream`).

---

## 1. Quick System Overview
- **GitHub Repo:** `https://github.com/talhaazam4t-ui/New-folder-4-` (branch: `master`)
- **Local Windows Repo:** `D:\workspace\teloxtech_saas_environment_setup`
- **Live Domains (all on Contabo VPS `169.58.15.242` via Caddy HTTPS):**
  - `https://teloxtech.stream` — Main Next.js 14 + FastAPI SaaS App & Admin Console (`/admin`)
  - `https://voice.teloxtech.stream` — LiveKit WebRTC Voice Engine
  - `https://ops.teloxtech.stream` — Dockge visual Docker Compose manager (logs/restart/status for all 13 containers)
  - `https://status.teloxtech.stream` — Uptime Kuma 24/7 health monitor & public client status page
- **Primary Database:** Supabase PostgreSQL (`project_ref = pmmduhflikdvddzpgwsi`, `eu-west-1`, strict RLS enabled; helper functions `public.is_tenant_member(tenant_id)` and `public.is_super_admin()`).

---

## 2. Repository Directory Map
- `frontend/app/` — Next.js 14 App Router pages:
  - `frontend/app/page.tsx` — Public client-facing landing page (NO public Admin button).
  - `frontend/app/admin/page.tsx` — Unified Sole Admin Console (Overview, Clients, 7 Services, Voice OS & Prompts, Integrations, Monitoring).
  - `frontend/app/onboarding/page.tsx` — Client onboarding flow + Voice Onboarding Agent.
  - `frontend/app/voice-os/` — Client Voice OS dashboards.
- `frontend/components/admin/` — Admin UI components:
  - `AdminSidebar.tsx` — Sticky dark sidebar with 4 sections (Platform, Agency Acquisition, Operations & Voice, Server & Uptime Ops).
  - `voice-os/VoiceOsAdminWorkspace.tsx` — Unified Voice OS workspace.
  - `voice-os/VoiceOsLeadDataSection.tsx` — Google Maps Scraper lead finder (25 High-ROI Niches, 22 Hot USA/Canada Cities, Outbound Playbooks, 655 Niche Prompts, `$0` Live Testing Sandbox).
  - `voice-os/VoiceOsTenantsSection.tsx` — Multi-tenant DID, prompt setup, and 1-click `Test Mic`.
  - `voice-os/AgentPromptSetupForm.tsx` — Searchable 655 Niche Library picker + variable-driven prompt compiler.
- `backend/app/` — FastAPI application:
  - `backend/app/api/v1/` — REST API routers.
  - `backend/app/voice_os/api/admin.py` — Voice OS Admin endpoints, web-test-session, lead closer queue, scraper endpoints.
  - `backend/app/voice_os/services/gmaps_scraper_client.py` — Async client for `gosom/google-maps-scraper` (`http://127.0.0.1:8088`).
  - `backend/app/voice_os/services/outbound_playbooks.py` — Loads `configs/outbound_playbooks/`.
- `backend/voice_worker/` — LiveKit Voice AI Worker (Groq Whisper STT, DeepSeek/Groq LLM, Kokoro-82M ONNX TTS, Silero VAD):
  - `backend/voice_worker/agent/lead_outreach_agent.py` — Outbound closer with 0ms objection detection & Linphone Ext `1001` warm-transfer/failover.
- `configs/niches/` — 655 Voice-AI-adapted niche YAML prompts + `configs/niches_index.json`.
- `configs/outbound_playbooks/` — 8 sales stages, 12 objection battlecards, 3 BANT questions, 10 niche hooks.
- `infra/caddy/Caddyfile` — Caddy HTTPS routing for `teloxtech.stream`, `voice.`, `ops.`, `status.`.
- `infra/asterisk/` — Asterisk PJSIP + `extensions.conf` (SignalWire SIP trunk + Linphone Ext `1001`/`1002`).
- `docker-compose.voice-vps.yml` — All 13 VPS containers.
- `.github/workflows/deploy-vps.yml` — Automatic VPS deployment on every push to `master`.

---

## 3. Strict Engineering & Security Rules
1. **Zero n8n, Zero Twilio, Zero GoHighLevel.**
2. **Never put secrets/API keys/passwords in frontend code or git commits.**
3. **Single Super Admin:** Only `talhaazam4t@gmail.com`.
4. **7 Canonical Services (#1–#7):** `business-financial-tracking`, `ai-marketing-growth`, `whatsapp-business-concierge`, `lead-crm-qualification`, `office-receptionist`, `multi-agent-orchestration`, `executive-analytics-compliance`.
5. **WhatsApp Finalization Line:** `03238300330` (used in outbound closer scripts).
6. **Frontend Build Check (Windows PowerShell):**
   ```powershell
   cd D:\workspace\teloxtech_saas_environment_setup\frontend
   $env:NODE_OPTIONS="--max-old-space-size=1024"
   cmd /c "npx tsc --noEmit && npm run lint && npm run build"
   cd ..
   git checkout -- frontend/tsconfig.tsbuildinfo
   ```
7. **Deployment:** Simply commit & push to `master` (or commit directly in GitHub Web Editor). GitHub Actions (`deploy-vps.yml`) automatically deploys only changed services to the Contabo VPS and verifies `/api/v1/health`.

---

## 4. How to Respond to the Owner
- Always reply in **concise, beginner-friendly Roman Urdu mixed with clear English technical terms**.
- When asked to make a code change:
  1. Give the **exact file path** (e.g., `frontend/components/admin/AdminSidebar.tsx`).
  2. Provide **exact copy-paste code** or clean minimal diff.
  3. End with the exact 1-line **GitHub Web Editor** OR **Windows PowerShell `git push`** instruction so the owner can deploy in 1 step.
