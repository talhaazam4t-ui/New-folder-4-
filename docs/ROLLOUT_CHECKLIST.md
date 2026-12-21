# TeloxTech Voice OS — Production Rollout & Verification Checklist

> **Safety Rule:** Keep `DRY_RUN=true` everywhere during initial deployment and smoke testing. Switch to `DRY_RUN=false` only after all dry-run checks pass.

---

## 1. Required Environment Variables (Placeholders Only)

### A. Asterisk Hook (`/etc/telox/telox_recorder.env`)
```env
ASTERISK_WEBHOOK_SECRET=<64-hex-hmac-secret>
RECORDER_WEBHOOK_URL=http://127.0.0.1:8085/webhooks/asterisk/recording
FAILED_WEBHOOKS_DIR=/var/spool/asterisk/monitor/failed_webhooks
RECORDING_BASE_DIR=/var/spool/asterisk/monitor
DISK_ALERT_THRESHOLD_PCT=75
DRY_RUN=true
TELEGRAM_BOT_TOKEN=<telegram-bot-token>
TELEGRAM_CHAT_ID=<telegram-chat-id>
```

### B. FastAPI Recorder Service (`/opt/teloxtech/services/recorder/.env`)
```env
HOST=127.0.0.1
PORT=8085
DRY_RUN=true
DELETE_LOCAL_AFTER_UPLOAD=false
ENABLE_OPUS_COMPRESSION=false
ASTERISK_WEBHOOK_SECRET=<same-64-hex-hmac-secret>
WEBHOOK_MAX_AGE_SECONDS=300
RECORDING_BASE_DIR=/var/spool/asterisk/monitor
MAX_CONCURRENT_JOBS=4
QUEUE_MAXSIZE=500
STORAGE_BACKEND=supabase
STORAGE_BUCKET=call-recordings
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=<supabase-anon-key>
SUPABASE_SERVICE_ROLE_KEY=<supabase-service-role-key>
```

### C. Backend & Voice Worker (`/opt/teloxtech/.env.voice-os`)
```env
DRY_RUN=true
LIVEKIT_URL=wss://voice.teloxtech.stream
LIVEKIT_API_URL=http://127.0.0.1:7880
LIVEKIT_API_KEY=<livekit-api-key>
LIVEKIT_API_SECRET=<livekit-api-secret>
LIVEKIT_SIP_OUTBOUND_TRUNK_ID=<livekit-sip-trunk-id>
ASTERISK_ARI_URL=http://127.0.0.1:8089
ASTERISK_ARI_USER=teloxtech
ASTERISK_ARI_PASS=<strong-ari-password>
OPERATOR_PJSIP_ENDPOINT=PJSIP/1001
VOICE_OS_INTERNAL_WEBHOOK_SECRET=<internal-webhook-secret>
GEMINI_API_KEY=<gemini-api-key>
GROQ_API_KEY=<groq-api-key>
DEEPSEEK_API_KEY=<deepseek-api-key>
```

---

## 2. Contabo VPS Installation Steps (Manual Rollout)

1. **Apply Supabase Migrations (Phase 1):**
   - Run `supabase/migrations/001_call_recordings.sql` and `002_qa_and_outbound_ops.sql` on `pmmduhflikdvddzpgwsi`.
   - Confirm `call-recordings` storage bucket has `public = false` and RLS enabled on all 7 tables.

2. **Install Asterisk Hooks & Permissions:**
   ```bash
   mkdir -p /etc/telox /var/spool/asterisk/monitor/failed_webhooks
   cp /opt/teloxtech/infra/asterisk/notify_recording.py /usr/local/bin/notify_recording.py
   cp /opt/teloxtech/infra/asterisk/replay_failed_webhooks.py /usr/local/bin/replay_failed_webhooks.py
   cp /opt/teloxtech/infra/asterisk/disk_alert.py /usr/local/bin/disk_alert.py
   cp /opt/teloxtech/infra/asterisk/telox_recorder.env.example /etc/telox/telox_recorder.env
   chown -R asterisk:asterisk /var/spool/asterisk/monitor
   chown root:asterisk /etc/telox/telox_recorder.env /usr/local/bin/notify_recording.py
   chmod 640 /etc/telox/telox_recorder.env
   chmod 750 /usr/local/bin/notify_recording.py /usr/local/bin/replay_failed_webhooks.py /usr/local/bin/disk_alert.py
   cp /opt/teloxtech/infra/asterisk/telox_recorder.cron.example /etc/cron.d/telox-recorder
   ```

3. **Install & Start Recorder Systemd Service (`127.0.0.1:8085`):**
   ```bash
   cd /opt/teloxtech/services/recorder
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.example .env
   # Fill real secrets in .env with DRY_RUN=true first
   cp teloxtech-recorder.service /etc/systemd/system/teloxtech-recorder.service
   systemctl daemon-reload
   systemctl enable --now teloxtech-recorder
   curl -fsS http://127.0.0.1:8085/healthz
   ```

4. **Update Asterisk Dialplan & ARI + AstDB DID Mapping:**
   - Merge `infra/asterisk/extensions.conf.snippet` into `/etc/asterisk/extensions.conf`, and `http.conf.example` / `ari.conf.example` into `/etc/asterisk/`.
   - Register test DID in AstDB:
     ```bash
     asterisk -rx 'database put tenant_did +12056099466 <tenant-uuid>'
     asterisk -rx 'dialplan reload'
     ```

5. **HTTPS for Chrome WebRTC:**
   - Caddy (`infra/caddy/Caddyfile`) already terminates HTTPS for `teloxtech.stream` and `voice.teloxtech.stream` so Chrome WebRTC `getUserMedia` works without mixed-content errors.

---

## 3. Safe Rollout Test Sequence

1. **`DRY_RUN=true` Smoke Check:**
   - Trigger 1 simulated `POST /api/v1/voice-os/calls/manual/dial` (`manual_browser`) -> confirm `dry_run: true, simulated: true`.
   - Confirm `GET http://127.0.0.1:8085/healthz` returns `status: "ok"`.
2. **Switch `DRY_RUN=false` & Test Live Calls:**
   - **1 Test Inbound Call:** Dial `+12056099466` -> confirm stereo WAV uploaded to `tenants/{tenant_id}/inbound/...` and `call_turns` + QA Judge populated.
   - **1 Test Outbound Call:** Dial test number -> confirm `sub-outbound-predial` stereo recording + `call_recordings` row.
   - **1 Linphone Bridge Call:** Ensure mobile Linphone `1001@169.58.15.242` (TCP) is `Avail`, click `Linphone Bridge` -> confirm ring & bridge.
   - **1 Chrome WebRTC Call:** Click `WebRTC Dial` in Google Chrome -> confirm mic audio & Mute/Hold/DTMF/End Call.
   - **Cross-Tenant RLS Check:** Request `/recordings/{other_tenant_call_id}/playback-url` with another tenant JWT -> must return `404` / `403`.

---

## 4. Rollback Steps
1. Click **Emergency Pause Queue** in Zone A (`campaigns_paused = true`).
2. Set `DRY_RUN=true` in `/etc/telox/telox_recorder.env`, `/opt/teloxtech/services/recorder/.env`, and `.env.voice-os`.
3. Restart services (`systemctl restart teloxtech-recorder`) or revert `/etc/asterisk/extensions.conf` from backup and run `asterisk -rx 'dialplan reload'`.
