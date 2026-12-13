# Jambonz API Layer Note (Optional SIP Application Bridge)

## Architecture Choice
Voice OS uses **FastAPI + LiveKit Server SDK (`livekit-api`) + Asterisk 20 PJSIP** as the core programmable voice API controller — replacing paid Twilio/Jambonz SaaS layers while preserving full multi-tenant SIP routing, DTMF capture, warm human transfers, and WebRTC browser takeover.

## Optional Jambonz Self-Hosted Integration
If an operator later wants Jambonz visual call-control webhooks alongside Asterisk/Kamailio:
1. Point Jambonz SIP Trunk outbound/inbound routing at **Kamailio (`infra/kamailio/kamailio.cfg`)** on port `5064`.
2. Configure Jambonz webhook callbacks to post call state events into `/api/v1/voice-os/webhooks/sip` (implemented in Phase 2).
3. Keep Telnyx SIP as the upstream STIR/SHAKEN carrier and VoIP.ms as fallback.
