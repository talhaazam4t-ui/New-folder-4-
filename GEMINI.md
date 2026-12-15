# TaloxTech SaaS & Voice OS — Gemini CLI / AI Engineer Instructions

> Synced with `AGENTS.md`. Strictly follow every rule below when editing, building, or deploying this repository.

## 1. Repository & Production Deployment
- **Active Windows Git Repo:** `D:\workspace\teloxtech_saas_environment_setup` (do NOT edit code in `C:` worktree copies).
- **Primary Live Production:** Contabo VPS (`169.58.15.242`, `/opt/teloxtech`) behind Cloudflare DNS-only records and Caddy automatic HTTPS:
  - Main App & Admin: `https://teloxtech.stream` (`vos-teloxtech-web`, port `127.0.0.1:10000`)
  - LiveKit Voice Engine: `https://voice.teloxtech.stream` (`vos-livekit`, port `127.0.0.1:7880`)
  - Ops Docker Manager (Dockge): `https://ops.teloxtech.stream` (`vos-dockge`, port `127.0.0.1:5001`)
  - 24/7 Uptime Monitor (Uptime Kuma): `https://status.teloxtech.stream` (`vos-uptime-kuma`, port `127.0.0.1:3001`)
- **Auto-Deploy Flow:** Pushing to `origin/master` triggers `.github/workflows/deploy-vps.yml`, which pulls `origin/master` on the VPS and rebuilds only changed Docker services with zero downtime.

## 2. Architecture Stack
- **Frontend:** Next.js 14 App Router (static export `frontend/out` served by FastAPI), TypeScript strict mode, Tailwind CSS, TanStack Query.
- **Backend:** FastAPI (Python), async SQLAlchemy / Supabase REST, Pydantic v2.
- **Voice OS:** LiveKit + Asterisk SIP + SignalWire US DID + Kokoro-82M ONNX TTS + Groq Whisper STT + DeepSeek/Groq LLM + 655 Niche YAML Prompts (`configs/niches/`) + Outbound Closer Playbooks (`configs/outbound_playbooks/`) + `gosom/google-maps-scraper` (`vos-gmaps-scraper`, `127.0.0.1:8088`).
- **Database:** Supabase PostgreSQL (`project_ref = pmmduhflikdvddzpgwsi`, region `eu-west-1`) with strict Row Level Security (RLS).

## 3. Hard Guardrails (Never Violate)
- **Zero n8n, Zero Twilio, Zero GoHighLevel.**
- **Never expose secrets** (`SUPABASE_SERVICE_ROLE_KEY`, SIP passwords, API keys, SSH private keys) in `frontend/`, `NEXT_PUBLIC_*`, or git commits.
- **Single Super Admin:** Only `talhaazam4t@gmail.com` is Platform Super Admin. Never add legacy admin emails or hardcode admin emails in public client JS.
- **No Public Admin Button** on `frontend/app/page.tsx`.
- **Multi-Tenant Isolation:** Every tenant-scoped query must enforce RLS or explicit backend `tenant_id` filtering.
- **Human-in-the-Loop Approvals:** High-impact operations and outbound calls require explicit admin approval.

## 4. Windows Build & Commit Rules
In Windows PowerShell, always build & verify frontend before committing:
```powershell
cd D:\workspace\teloxtech_saas_environment_setup\frontend
$env:NODE_OPTIONS="--max-old-space-size=1024"
cmd /c "npx tsc --noEmit && npm run lint && npm run build"
cd ..
git checkout -- frontend/tsconfig.tsbuildinfo
```
Always keep `origin/master` and `origin/feat/voice-os` in sync:
```powershell
git push origin master
git push origin master:feat/voice-os
```

## 5. Communication Style
- Reply in concise, honest, beginner-friendly Roman Urdu mixed with clear English technical terms.
