# Phase 5 Verification Guide — Enterprise OSM Lead Discovery & Approved Outbound Calling

## 1. Local Automated Tests
```bash
pytest -q backend/tests/test_voice_os_phase5.py backend/tests/test_voice_os_phase4.py backend/tests/test_voice_os_phase3.py backend/tests/test_voice_os_phase2.py backend/tests/test_health.py backend/tests/test_office_receptionist.py
```

## 2. Ubuntu VPS Deployment: Start `lead-worker`
Ensure `.env.voice-os` configures `OSM_USER_AGENT`, `LEAD_OUTREACH_DID`, `MAX_CONCURRENT_OUTBOUND_CALLS=2`, and `SCRAPER_TIMEOUT_SECONDS=5`, then run:
```bash
docker compose -f docker-compose.voice-vps.yml --env-file .env.voice-os up -d --build lead-worker
docker logs -f --tail 60 vos-lead-worker
```

## 3. End-to-End Enterprise Lead Discovery -> Human Approval -> Test Call
1. **Run a free OpenStreetMap Overpass lead search** (Enterprise JWT required; returns `403` for `starter` and `growth`):
   ```bash
   curl -X POST https://teloxtech.stream/api/v1/voice-os/leads/discover \
     -H "Authorization: Bearer <ENTERPRISE_JWT>" \
     -H "Content-Type: application/json" \
     -d '{"niche_keyword":"hvac","location_query":"Austin, TX","radius_meters":5000,"max_results":20,"enrich_websites":true}'
   ```
2. **Inspect discovered leads in Supabase (`pmmduhflikdvddzpgwsi`)** (all new leads start with `status = 'new'`):
   ```sql
   SELECT id, business_name, phone_e164, email, status, dnc_flag
   FROM public.vos_leads
   ORDER BY created_at DESC
   LIMIT 20;
   ```
3. **Create a campaign (starts in `draft`), add your own test phone number manually, explicitly approve that lead, approve the campaign (`confirm_compliance: true`), and start**:
   ```bash
   curl -X POST https://teloxtech.stream/api/v1/voice-os/leads/manual ...
   curl -X POST https://teloxtech.stream/api/v1/voice-os/leads/bulk-approve ...
   curl -X POST https://teloxtech.stream/api/v1/voice-os/campaigns/<CAMPAIGN_ID>/approve \
     -d '{"confirm_compliance":true,"notes":"Verified test number"}'
   curl -X POST https://teloxtech.stream/api/v1/voice-os/campaigns/<CAMPAIGN_ID>/start
   ```
4. **Test Demo Booking & Instant DNC Opt-Out Live**:
   - Answer the Telnyx SIP call on your test phone, verify TCPA disclosure plays, test booking a demo or say *"Put me on your do not call list"* and confirm `vos_dnc_registry` and `vos_leads.dnc_flag = true` update immediately:
   ```sql
   SELECT phone_e164, source, reason, created_at FROM public.vos_dnc_registry ORDER BY created_at DESC LIMIT 10;
   ```
