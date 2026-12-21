#!/usr/bin/env python3
"""Asterisk MixMonitor completion hook: signs & POSTs recording metadata to local FastAPI recorder.

Permissions on VPS:
  chown root:asterisk /usr/local/bin/notify_recording.py /etc/telox/telox_recorder.env
  chmod 750 /usr/local/bin/notify_recording.py
  chmod 640 /etc/telox/telox_recorder.env
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict

DEFAULT_ENV_FILE = "/etc/telox/telox_recorder.env"
DEFAULT_RECORDER_URL = "http://127.0.0.1:8085/webhooks/asterisk/recording"
DEFAULT_FAILED_DIR = "/var/spool/asterisk/monitor/failed_webhooks"
MIN_WAV_BYTES = 45  # <=44 bytes is an empty WAV RIFF header only


def load_env_file(path: str = DEFAULT_ENV_FILE) -> None:
    env_path = Path(path)
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def safe_unlink(path_str: str) -> None:
    if not path_str:
        return
    try:
        p = Path(path_str)
        if p.is_file():
            p.unlink()
    except OSError:
        pass


def has_audio_content(*paths: str) -> bool:
    for p_str in paths:
        if p_str and Path(p_str).is_file() and Path(p_str).stat().st_size >= MIN_WAV_BYTES:
            return True
    return False


def build_hmac_headers(secret: str, raw_body: bytes, unix_ts: int | None = None) -> Dict[str, str]:
    ts = str(int(time.time()) if unix_ts is None else int(unix_ts))
    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    sig = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return {
        "Content-Type": "application/json",
        "X-Webhook-Timestamp": ts,
        "X-Webhook-Signature": sig,
    }


def spool_failed_webhook(call_id: str, raw_body: bytes, failed_dir: str = DEFAULT_FAILED_DIR) -> Path:
    out_dir = Path(failed_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(ch for ch in call_id if ch.isalnum() or ch in ("-", "_")) or str(int(time.time()))
    out_path = out_dir / f"{safe_id}.json"
    out_path.write_bytes(raw_body)
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Notify TeloxTech recorder service of completed MixMonitor.")
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--call-id", required=True)
    parser.add_argument("--direction", required=True, choices=["inbound", "outbound"])
    parser.add_argument("--source-mode", default="ai_agent")
    parser.add_argument("--remote-number", default="")
    parser.add_argument("--local-number", default="")
    parser.add_argument("--rx-path", required=True)
    parser.add_argument("--tx-path", required=True)
    parser.add_argument("--mix-path", default="")
    args = parser.parse_args()

    load_env_file(os.environ.get("TELOX_RECORDER_ENV", DEFAULT_ENV_FILE))

    # Skip empty/unanswered calls (<=44-byte WAV header) and remove empty artifacts.
    if not has_audio_content(args.rx_path, args.tx_path):
        safe_unlink(args.rx_path)
        safe_unlink(args.tx_path)
        safe_unlink(args.mix_path)
        return 0

    secret = os.environ.get("ASTERISK_WEBHOOK_SECRET", "")
    url = os.environ.get("RECORDER_WEBHOOK_URL", DEFAULT_RECORDER_URL)
    failed_dir = os.environ.get("FAILED_WEBHOOKS_DIR", DEFAULT_FAILED_DIR)

    payload = {
        "tenant_id": args.tenant,
        "call_id": args.call_id,
        "direction": args.direction,
        "source_mode": args.source_mode,
        "remote_number": args.remote_number,
        "local_number": args.local_number,
        "rx_path": args.rx_path,
        "tx_path": args.tx_path,
        "mix_path": args.mix_path,
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    raw_body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")

    if not secret:
        spool_failed_webhook(args.call_id, raw_body, failed_dir)
        sys.stderr.write("ASTERISK_WEBHOOK_SECRET missing; spooled webhook.\n")
        return 1

    headers = build_hmac_headers(secret, raw_body)
    req = urllib.request.Request(url, data=raw_body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if 200 <= resp.status < 300:
                return 0
            spool_failed_webhook(args.call_id, raw_body, failed_dir)
            return 1
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        spool_failed_webhook(args.call_id, raw_body, failed_dir)
        sys.stderr.write(f"Webhook delivery failed ({exc}); spooled.\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
