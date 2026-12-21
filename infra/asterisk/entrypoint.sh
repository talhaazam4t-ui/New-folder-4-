#!/bin/sh
set -eu

TEMPLATE="/etc/asterisk/templates/pjsip.conf.template"
TARGET="/etc/asterisk/pjsip.conf"

escape_sed() {
  printf '%s' "$1" | sed 's/[&/\]/\\&/g'
}

ACTIVE_SIP_HOST="${SIGNALWIRE_SIP_HOST:-${TELNYX_SIP_HOST:-sip.signalwire.com}}"
ACTIVE_SIP_USER="${SIGNALWIRE_SIP_USERNAME:-${TELNYX_SIP_USERNAME:-unused_sip_user}}"
ACTIVE_SIP_PASS="${SIGNALWIRE_SIP_PASSWORD:-${TELNYX_SIP_PASSWORD:-unused_sip_pass}}"
ACTIVE_DID="${SIGNALWIRE_OUTBOUND_CALLER_ID:-${TELNYX_OUTBOUND_CALLER_ID:-+12056099466}}"

VPS_IP_ESC=$(escape_sed "${VPS_PUBLIC_IP:-127.0.0.1}")
SIP_HOST_ESC=$(escape_sed "${ACTIVE_SIP_HOST}")
SIP_USER_ESC=$(escape_sed "${ACTIVE_SIP_USER}")
SIP_PASS_ESC=$(escape_sed "${ACTIVE_SIP_PASS}")
ACTIVE_DID_ESC=$(escape_sed "${ACTIVE_DID}")

sed \
  -e "s/__VPS_PUBLIC_IP__/${VPS_IP_ESC}/g" \
  -e "s/__SIP_HOST__/${SIP_HOST_ESC}/g" \
  -e "s/__SIP_USERNAME__/${SIP_USER_ESC}/g" \
  -e "s/__SIP_PASSWORD__/${SIP_PASS_ESC}/g" \
  -e "s/__ACTIVE_DID_E164__/${ACTIVE_DID_ESC}/g" \
  "${TEMPLATE}" > "${TARGET}"

# Optional VoIP.ms fallback trunk is appended ONLY when VOIPMS_SIP_USERNAME is explicitly configured
if [ -n "${VOIPMS_SIP_USERNAME:-}" ] && [ "${VOIPMS_SIP_USERNAME}" != "unused_voipms_user" ]; then
  VOIPMS_HOST_ESC=$(escape_sed "${VOIPMS_SIP_HOST:-atlanta1.voipms.com}")
  VOIPMS_USER_ESC=$(escape_sed "${VOIPMS_SIP_USERNAME}")
  VOIPMS_PASS_ESC=$(escape_sed "${VOIPMS_SIP_PASSWORD:-}")
  cat <<EOF >> "${TARGET}"

[voipms-reg]
type=registration
transport=transport-udp
outbound_auth=voipms-auth
server_uri=sip:${VOIPMS_HOST_ESC}
client_uri=sip:${VOIPMS_USER_ESC}@${VOIPMS_HOST_ESC}
retry_interval=60

[voipms-auth]
type=auth
auth_type=userpass
username=${VOIPMS_USER_ESC}
password=${VOIPMS_PASS_ESC}

[voipms-aor]
type=aor
contact=sip:${VOIPMS_HOST_ESC}:5060
qualify_frequency=30

[voipms-endpoint]
type=endpoint
transport=transport-udp
context=from-pstn-signalwire
disallow=all
allow=ulaw
allow=alaw
outbound_auth=voipms-auth
aors=voipms-aor
from_user=${VOIPMS_USER_ESC}
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
dtmf_mode=rfc4733

[voipms-identify]
type=identify
endpoint=voipms-endpoint
match=${VOIPMS_HOST_ESC}
EOF
fi

# Human Fallback & Hot-Lead Warm Transfer Softphone (Linphone Mobile App, Ext 1001)
# Appended ONLY when LINPHONE_SIP_PASSWORD is set in .env.voice-os (never uses a default password).
if [ -n "${LINPHONE_SIP_PASSWORD:-}" ]; then
  LINPHONE_USER_ESC=$(escape_sed "${LINPHONE_SIP_USER:-1001}")
  LINPHONE_PASS_ESC=$(escape_sed "${LINPHONE_SIP_PASSWORD}")
  cat <<EOF >> "${TARGET}"

; ------------------------------------------------------------------------------
; Linphone Mobile App (Human Fallback & Hot-Lead Warm Transfer)
; ------------------------------------------------------------------------------
[${LINPHONE_USER_ESC}]
type=endpoint
context=from-linphone
disallow=all
allow=opus
allow=ulaw
allow=alaw
auth=${LINPHONE_USER_ESC}-auth
aors=${LINPHONE_USER_ESC}
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
dtmf_mode=rfc4733

[${LINPHONE_USER_ESC}-auth]
type=auth
auth_type=userpass
username=${LINPHONE_USER_ESC}
password=${LINPHONE_PASS_ESC}

[${LINPHONE_USER_ESC}]
type=aor
max_contacts=2
remove_existing=yes
qualify_frequency=0
EOF
fi

# Enable Asterisk HTTP + ARI on 127.0.0.1:8089 (avoiding 8088 used by gmaps-scraper) when ASTERISK_ARI_PASS is set
if [ -n "${ASTERISK_ARI_PASS:-}" ]; then
  ARI_USER="${ASTERISK_ARI_USER:-telox_ari}"
  cat <<EOF > /etc/asterisk/http.conf
[general]
enabled=yes
bindaddr=127.0.0.1
bindport=8089
EOF
  cat <<EOF > /etc/asterisk/ari.conf
[general]
enabled=yes
pretty=yes

[${ARI_USER}]
type=user
read_only=no
password=${ASTERISK_ARI_PASS}
EOF
fi

exec asterisk -f -vvv
