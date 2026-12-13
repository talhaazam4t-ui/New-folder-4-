#!/bin/sh
set -eu

TEMPLATE="/etc/asterisk/templates/pjsip.conf.template"
TARGET="/etc/asterisk/pjsip.conf"

escape_sed() {
  printf '%s' "$1" | sed 's/[&/\]/\\&/g'
}

VPS_IP_ESC=$(escape_sed "${VPS_PUBLIC_IP:-127.0.0.1}")
TELNYX_HOST_ESC=$(escape_sed "${TELNYX_SIP_HOST:-sip.telnyx.com}")
TELNYX_USER_ESC=$(escape_sed "${TELNYX_SIP_USERNAME:-unused_telnyx_user}")
TELNYX_PASS_ESC=$(escape_sed "${TELNYX_SIP_PASSWORD:-unused_telnyx_pass}")
VOIPMS_HOST_ESC=$(escape_sed "${VOIPMS_SIP_HOST:-atlanta1.voip.ms}")
VOIPMS_USER_ESC=$(escape_sed "${VOIPMS_SIP_USERNAME:-unused_voipms_user}")
VOIPMS_PASS_ESC=$(escape_sed "${VOIPMS_SIP_PASSWORD:-unused_voipms_pass}")

sed \
  -e "s/__VPS_PUBLIC_IP__/${VPS_IP_ESC}/g" \
  -e "s/__TELNYX_SIP_HOST__/${TELNYX_HOST_ESC}/g" \
  -e "s/__TELNYX_SIP_USERNAME__/${TELNYX_USER_ESC}/g" \
  -e "s/__TELNYX_SIP_PASSWORD__/${TELNYX_PASS_ESC}/g" \
  -e "s/__VOIPMS_SIP_HOST__/${VOIPMS_HOST_ESC}/g" \
  -e "s/__VOIPMS_SIP_USERNAME__/${VOIPMS_USER_ESC}/g" \
  -e "s/__VOIPMS_SIP_PASSWORD__/${VOIPMS_PASS_ESC}/g" \
  "${TEMPLATE}" > "${TARGET}"

exec asterisk -f -vvv
