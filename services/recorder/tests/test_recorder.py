"""Unit tests for Phase 2 stereo WAV merger, HMAC verification, and path-traversal guard."""

from __future__ import annotations

import array
import hashlib
import hmac
import json
import sys
import time
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

RECORDER_DIR = Path(__file__).resolve().parents[1]
if str(RECORDER_DIR) not in sys.path:
    sys.path.insert(0, str(RECORDER_DIR))

import main as recorder_main  # noqa: E402


def _write_mono_wav(path: Path, samples: list[int], rate: int = 8000) -> None:
    arr = array.array("h", samples)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(arr.tobytes())


def test_stereo_wav_merge_sync_and_zeropad(tmp_path: Path) -> None:
    rx = tmp_path / "c1_rx.wav"
    tx = tmp_path / "c1_tx.wav"
    out = tmp_path / "c1_stereo.wav"
    _write_mono_wav(rx, [100, 200, 300, 400], rate=8000)
    _write_mono_wav(tx, [-100, -200], rate=8000)

    meta = recorder_main.merge_stereo_wav(rx, tx, out)
    assert meta is not None
    assert meta["sample_rate_hz"] == 8000
    assert meta["sha256_hex"] == hashlib.sha256(out.read_bytes()).hexdigest()

    with wave.open(str(out), "rb") as wf:
        assert wf.getnchannels() == 2
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 8000
        frames = array.array("h")
        frames.frombytes(wf.readframes(wf.getnframes()))
    # Interleaved L, R with trailing zero-pad on R
    assert list(frames) == [100, -100, 200, -200, 300, 0, 400, 0]


def test_stereo_wav_merge_sample_rate_mismatch_rejected(tmp_path: Path) -> None:
    rx = tmp_path / "c2_rx.wav"
    tx = tmp_path / "c2_tx.wav"
    out = tmp_path / "c2_stereo.wav"
    _write_mono_wav(rx, [10, 20], rate=8000)
    _write_mono_wav(tx, [30, 40], rate=16000)

    with pytest.raises(ValueError, match="Sample rate mismatch"):
        recorder_main.merge_stereo_wav(rx, tx, out)


def test_stereo_wav_merge_empty_skipped(tmp_path: Path) -> None:
    rx = tmp_path / "empty_rx.wav"
    tx = tmp_path / "empty_tx.wav"
    out = tmp_path / "empty_stereo.wav"
    _write_mono_wav(rx, [], rate=8000)  # 44-byte WAV header only
    _write_mono_wav(tx, [], rate=8000)

    assert recorder_main.merge_stereo_wav(rx, tx, out) is None
    assert not out.exists()


def _sign(secret: str, body: bytes, ts: int) -> tuple[str, str]:
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return str(ts), sig


def test_webhook_hmac_valid_invalid_expired_and_path_traversal(tmp_path: Path) -> None:
    secret = "test_secret_hex_12345"
    cfg = recorder_main.RecorderSettings(
        dry_run=True,
        webhook_secret=secret,
        recording_base_dir=str(tmp_path),
        webhook_max_age_seconds=300,
    )
    client = TestClient(recorder_main.create_app(cfg))
    rx = tmp_path / "t1" / "inbound" / "call1_rx.wav"
    tx = tmp_path / "t1" / "inbound" / "call1_tx.wav"
    rx.parent.mkdir(parents=True, exist_ok=True)
    _write_mono_wav(rx, [10, 20])
    _write_mono_wav(tx, [30, 40])

    valid_body = json.dumps({
        "tenant_id": "t1",
        "call_id": "call1",
        "direction": "inbound",
        "rx_path": str(rx),
        "tx_path": str(tx),
    }).encode()
    now_ts = int(time.time())
    ts_str, sig = _sign(secret, valid_body, now_ts)

    # Valid
    resp = client.post(
        "/webhooks/asterisk/recording",
        content=valid_body,
        headers={"X-Webhook-Timestamp": ts_str, "X-Webhook-Signature": sig},
    )
    assert resp.status_code == 202
    assert resp.json()["accepted"] is True

    # Invalid signature
    resp_bad = client.post(
        "/webhooks/asterisk/recording",
        content=valid_body,
        headers={"X-Webhook-Timestamp": ts_str, "X-Webhook-Signature": "deadbeef"},
    )
    assert resp_bad.status_code == 401

    # Expired timestamp
    old_ts = now_ts - 600
    old_ts_str, old_sig = _sign(secret, valid_body, old_ts)
    resp_exp = client.post(
        "/webhooks/asterisk/recording",
        content=valid_body,
        headers={"X-Webhook-Timestamp": old_ts_str, "X-Webhook-Signature": old_sig},
    )
    assert resp_exp.status_code == 401

    # Path traversal outside recording_base_dir
    traversal_body = json.dumps({
        "tenant_id": "t1",
        "call_id": "call2",
        "direction": "inbound",
        "rx_path": str(tmp_path.parent / "etc_passwd.wav"),
        "tx_path": str(tx),
    }).encode()
    t_ts, t_sig = _sign(secret, traversal_body, now_ts)
    resp_trav = client.post(
        "/webhooks/asterisk/recording",
        content=traversal_body,
        headers={"X-Webhook-Timestamp": t_ts, "X-Webhook-Signature": t_sig},
    )
    assert resp_trav.status_code == 400
