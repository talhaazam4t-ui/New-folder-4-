#!/usr/bin/env python3
"""Check /var/spool/asterisk/monitor disk usage and send Telegram alert if >75% (respects DRY_RUN=true)."""

from __future__ import annotations

import json
import os
import shutil
import urllib.request
from pathlib import Path

from notify_recording import DEFAULT_ENV_FILE, load_env_file


def check_disk_pct(target_dir: str) -> float:
    path = Path(target_dir)
    if not path.exists():
        path = Path("/")
    usage = shutil.disk_usage(path)
    return (usage.used / usage.total) * 100.0 if usage.total > 0 else 0.0


def main() -> int:
    load_env_file(os.environ.get("TELOX_RECORDER_ENV", DEFAULT_ENV_FILE))
    monitor_dir = os.environ.get("RECORDING_BASE_DIR", "/var/spool/asterisk/monitor")
    threshold = float(os.environ.get("DISK_ALERT_THRESHOLD_PCT", "75"))
    dry_run = os.environ.get("DRY_RUN", "true").lower() in ("1", "true", "yes")

    used_pct = check_disk_pct(monitor_dir)
    if used_pct < threshold:
        return 0

    msg = f"[TeloxTech VPS Alert] Asterisk monitor spool disk usage is {used_pct:.1f}% (threshold {threshold:.0f}%) on {monitor_dir}."
    if dry_run:
        print(f"DRY_RUN=true: would send Telegram alert: {msg}")
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return 1

    payload = json.dumps({"chat_id": chat_id, "text": msg}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
