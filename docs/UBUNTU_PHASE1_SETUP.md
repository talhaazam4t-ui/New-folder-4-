# Ubuntu 22.04 / 24.04 VPS Setup Guide — Voice OS Phase 1

This guide deploys the self-hosted telecom & WebRTC stack (**Redis, LiveKit, LiveKit SIP, Asterisk 20, Caddy, Prometheus**) on a single $0–$20/mo Ubuntu VPS (2–4 GB RAM recommended), leaving the existing **Retell AI + Cal.com** deployment on Render untouched.

## 1. System Prerequisites & Firewall (UFW)
```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl gnupg ufw fail2ban
```

Open required HTTP/HTTPS, LiveKit WebRTC, SIP, and RTP ports (restrict SSH `22` to your IP if desired):
```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 7880/tcp
sudo ufw allow 7881/tcp
sudo ufw allow 5060/udp
sudo ufw allow 5060/tcp
sudo ufw allow 10000:10099/udp
sudo ufw allow 50000:50099/udp
sudo ufw enable
```

## 2. Install Docker Engine + Compose Plugin
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
newgrp docker
```

## 3. Configure DNS & Environment
1. Point an `A` record for `voice.teloxtech.stream` to your VPS public IPv4 address (DNS-only / gray cloud in Cloudflare so UDP WebRTC & Caddy TLS terminate directly).
2. Copy `.env.voice-os.example` to `.env.voice-os` and fill in strong secrets:
   ```bash
   cp .env.voice-os.example .env.voice-os
   chmod 600 .env.voice-os
   ```
   Generate strong secrets for `LIVEKIT_API_SECRET`, `REDIS_PASSWORD`, and `VOICE_OS_INTERNAL_WEBHOOK_SECRET`:
   ```bash
   openssl rand -hex 32
   ```

## 4. Launch the Core Voice OS Stack
```bash
chmod +x infra/asterisk/entrypoint.sh
docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os up -d
```

Verify running containers and healthchecks:
```bash
docker compose -f docker-compose.voice-vps.yml ps
docker logs --tail 50 vos-asterisk
docker logs --tail 50 vos-livekit
```

## 5. Optional Alternative / Scale Profiles
- **FreeSWITCH instead of Asterisk:**
  ```bash
  docker compose -f docker-compose.voice-vps.yml stop asterisk
  docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os --profile freeswitch up -d
  ```
- **Kamailio SIP Load Balancer (SBC on port 5064):**
  ```bash
  docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os --profile scale-sbc up -d
  ```
- **GPU Coqui XTTS-v2 Voice Server (port 8020):**
  ```bash
  docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os --profile xtts-gpu up -d
  ```

## 6. Telnyx SIP & STIR/SHAKEN Checklist
1. Create a SIP Connection (Credential auth) in Telnyx Portal -> set credentials in `.env.voice-os` (`TELNYX_SIP_USERNAME`, `TELNYX_SIP_PASSWORD`).
2. Add your US business profile / STIR/SHAKEN verification in Telnyx so outbound calls pass A-level attestation.
3. Point inbound DID routing to `sip:<DID>@voice.teloxtech.stream:5060`.
4. Optionally add VoIP.ms credentials (`VOIPMS_SIP_*`) for automatic dialplan failover.
