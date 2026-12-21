#!/usr/bin/env python3
"""Replay spooled Asterisk recording webhooks from /var/spool/asterisk/monitor/failed_webhooks."""

from __future__ import annotations

import os
import urllib.error
import urllib.request
from pathlib import Path

from notify_recording import (
    DEFAULT_ENV_FILE,
    DEFAULT_FAILED_DIR,
    DEFAULT_RECORDER_URL,
    build_hmac_headers,
    load_env_file,
)


def main() -> int:
    load_env_file(os.environ.get("TELOX_RECORDER_ENV", DEFAULT_ENV_FILE))
    secret = os.environ.get("ASTERISK_WEBHOOK_SECRET", "")
    url = os.environ.get("RECORDER_WEBHOOK_URL", DEFAULT_RECORDER_URL)
    failed_dir = Path(os.environ.get("FAILED_WEBHOOKS_DIR", DEFAULT_FAILED_DIR))

    if not secret or not failed_dir.is_dir():
        return 0

    for item in sorted(failed_dir.glob("*.json")):
        raw_body = item.read_bytes()
        headers = build_hmac_headers(secret, raw_body)
        req = urllib.request.Request(url, data=raw_body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    item.unlink()
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
