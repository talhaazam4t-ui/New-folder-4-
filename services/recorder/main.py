"""TeloxTech FastAPI Stereo Call Recorder & Storage Uploader (bound to 127.0.0.1:8085, --workers 1)."""

from __future__ import annotations

import array
import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import time
import wave
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Literal, Optional
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger("teloxtech.recorder")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
MIN_WAV_BYTES = 45  # <=44-byte RIFF header only -> empty recording


@dataclass
class RecorderSettings:
    dry_run: bool = os.getenv("DRY_RUN", "true").lower() in ("1", "true", "yes")
    delete_local_after_upload: bool = os.getenv("DELETE_LOCAL_AFTER_UPLOAD", "false").lower() in ("1", "true", "yes")
    enable_opus_compression: bool = os.getenv("ENABLE_OPUS_COMPRESSION", "false").lower() in ("1", "true", "yes")
    webhook_secret: str = os.getenv("ASTERISK_WEBHOOK_SECRET", "")
    webhook_max_age_seconds: int = int(os.getenv("WEBHOOK_MAX_AGE_SECONDS", "300"))
    recording_base_dir: str = os.getenv("RECORDING_BASE_DIR", "/var/spool/asterisk/monitor")
    max_concurrent_jobs: int = max(1, int(os.getenv("MAX_CONCURRENT_JOBS", "4")))
    queue_maxsize: int = max(10, int(os.getenv("QUEUE_MAXSIZE", "500")))
    storage_backend: str = os.getenv("STORAGE_BACKEND", "supabase").lower()
    storage_bucket: str = os.getenv("STORAGE_BUCKET", "call-recordings")
    supabase_url: str = os.getenv("SUPABASE_URL", "").rstrip("/")
    supabase_anon_key: str = os.getenv("SUPABASE_ANON_KEY", "")
    supabase_service_role_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    s3_bucket: str = os.getenv("S3_BUCKET", "")
    s3_region: str = os.getenv("S3_REGION", "auto")
    s3_endpoint_url: str = os.getenv("S3_ENDPOINT_URL", "")
    s3_sse: str = os.getenv("S3_SSE", "AES256")


class RecordingWebhookPayload(BaseModel):
    tenant_id: str = Field(..., min_length=1, max_length=64)
    call_id: str = Field(..., min_length=1, max_length=64)
    direction: Literal["inbound", "outbound"]
    source_mode: Literal["ai_agent", "manual_browser", "manual_bridge"] = "ai_agent"
    remote_number: str = ""
    local_number: str = ""
    rx_path: str
    tx_path: str
    mix_path: str = ""
    recorded_at: Optional[str] = None

    @field_validator("tenant_id", "call_id")
    @classmethod
    def _validate_safe_id(cls, value: str) -> str:
        if not SAFE_ID_RE.match(value):
            raise ValueError("Invalid identifier format")
        return value


def verify_hmac_signature(
    *,
    secret: str,
    timestamp_header: str,
    signature_header: str,
    raw_body: bytes,
    max_age_seconds: int = 300,
    now_ts: Optional[int] = None,
) -> None:
    if not secret:
        raise HTTPException(status_code=500, detail="ASTERISK_WEBHOOK_SECRET not configured")
    if not timestamp_header or not signature_header:
        raise HTTPException(status_code=401, detail="Missing webhook signature headers")
    try:
        ts = int(timestamp_header.strip())
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid webhook timestamp") from exc

    current = int(time.time()) if now_ts is None else int(now_ts)
    if abs(current - ts) > max_age_seconds:
        raise HTTPException(status_code=401, detail="Expired webhook timestamp")

    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected_sig = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    provided_sig = signature_header.strip().lower()
    if provided_sig.startswith("sha256="):
        provided_sig = provided_sig[7:]
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")


def validate_path_within_base(path_str: str, base_dir: str) -> Path:
    base_resolved = Path(base_dir).resolve()
    target_resolved = Path(path_str).resolve()
    try:
        target_resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise ValueError(f"Path {path_str!r} escapes base dir {base_dir!r}") from exc
    return target_resolved


def _read_mono_pcm16(path: Path) -> tuple[int, array.array]:
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        if channels != 1:
            raise ValueError(f"Expected mono WAV in {path}, got {channels} channels")
        if sampwidth != 2:
            raise ValueError(f"Expected 16-bit PCM WAV in {path}, got {sampwidth * 8}-bit")
        if framerate not in (8000, 16000):
            raise ValueError(f"Unsupported sample rate {framerate} Hz in {path}; expected 8000 or 16000")
        raw = wf.readframes(wf.getnframes())
    samples = array.array("h")
    samples.frombytes(raw)
    return framerate, samples


def merge_stereo_wav(rx_path: Path, tx_path: Path, out_path: Path) -> Optional[Dict[str, Any]]:
    """Merge mono 16-bit PCM rx (Left=PSTN) & tx (Right=Agent) WAVs into stereo WAV using stdlib only."""
    rx_valid = rx_path.is_file() and rx_path.stat().st_size >= MIN_WAV_BYTES
    tx_valid = tx_path.is_file() and tx_path.stat().st_size >= MIN_WAV_BYTES
    if not rx_valid and not tx_valid:
        return None

    rx_rate: Optional[int] = None
    tx_rate: Optional[int] = None
    rx_samples = array.array("h")
    tx_samples = array.array("h")

    if rx_valid:
        rx_rate, rx_samples = _read_mono_pcm16(rx_path)
    if tx_valid:
        tx_rate, tx_samples = _read_mono_pcm16(tx_path)

    if rx_rate is not None and tx_rate is not None and rx_rate != tx_rate:
        raise ValueError(f"Sample rate mismatch: rx={rx_rate} Hz vs tx={tx_rate} Hz")

    sample_rate = rx_rate or tx_rate or 8000
    max_len = max(len(rx_samples), len(tx_samples))
    if max_len == 0:
        return None

    if len(rx_samples) < max_len:
        rx_samples.extend([0] * (max_len - len(rx_samples)))
    if len(tx_samples) < max_len:
        tx_samples.extend([0] * (max_len - len(tx_samples)))

    stereo = array.array("h", [0]) * (max_len * 2)
    stereo[0::2] = rx_samples  # Left = remote PSTN
    stereo[1::2] = tx_samples  # Right = internal AI/operator

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(stereo.tobytes())

    raw_out = out_path.read_bytes()
    sha256_hex = hashlib.sha256(raw_out).hexdigest()
    duration_sec = round(max_len / float(sample_rate), 2)
    return {
        "output_path": out_path,
        "sample_rate_hz": sample_rate,
        "duration_sec": duration_sec,
        "size_bytes": len(raw_out),
        "sha256_hex": sha256_hex,
    }


async def compress_to_opus(wav_path: Path, ogg_path: Path) -> Dict[str, Any]:
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-i", str(wav_path), "-c:a", "libopus", "-b:a", "32k", str(ogg_path),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg Opus compression failed: {stderr.decode('utf-8', 'ignore')[:200]}")
    raw_out = ogg_path.read_bytes()
    return {
        "output_path": ogg_path,
        "size_bytes": len(raw_out),
        "sha256_hex": hashlib.sha256(raw_out).hexdigest(),
    }


def build_storage_object_path(tenant_id: str, direction: str, call_id: str, ext: str, recorded_at: Optional[str]) -> str:
    dt = datetime.now(timezone.utc)
    if recorded_at:
        try:
            dt = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
        except ValueError:
            pass
    return f"tenants/{tenant_id}/{direction}/{dt.strftime('%Y')}/{dt.strftime('%m')}/{call_id}.{ext}"


async def _retry_async(fn, attempts: int = 3, base_delay: float = 1.0):
    last_exc: Optional[Exception] = None
    for idx in range(attempts):
        try:
            return await fn()
        except Exception as exc:
            last_exc = exc
            if idx < attempts - 1:
                await asyncio.sleep(base_delay * (2**idx))
    assert last_exc is not None
    raise last_exc


async def upload_recording_bytes(
    cfg: RecorderSettings,
    object_path: str,
    file_bytes: bytes,
    content_type: str,
) -> None:
    if cfg.storage_backend == "s3":
        import boto3

        def _put_s3() -> None:
            kwargs: Dict[str, Any] = {"region_name": cfg.s3_region}
            if cfg.s3_endpoint_url:
                kwargs["endpoint_url"] = cfg.s3_endpoint_url
            client = boto3.client("s3", **kwargs)
            put_args: Dict[str, Any] = {
                "Bucket": cfg.s3_bucket,
                "Key": object_path,
                "Body": file_bytes,
                "ContentType": content_type,
            }
            if cfg.s3_sse:
                put_args["ServerSideEncryption"] = cfg.s3_sse
            client.put_object(**put_args)

        await asyncio.to_thread(_put_s3)
        return

    if not cfg.supabase_url or not cfg.supabase_service_role_key:
        raise RuntimeError("SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY missing for upload")
    url = f"{cfg.supabase_url}/storage/v1/object/{cfg.storage_bucket}/{quote(object_path)}"
    headers = {
        "Authorization": f"Bearer {cfg.supabase_service_role_key}",
        "apikey": cfg.supabase_service_role_key,
        "Content-Type": content_type,
        "x-upsert": "true",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, content=file_bytes, headers=headers)
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Supabase Storage upload failed ({resp.status_code}): {resp.text[:200]}")


async def upsert_call_recording_row(cfg: RecorderSettings, row: Dict[str, Any]) -> None:
    if not cfg.supabase_url or not cfg.supabase_service_role_key:
        raise RuntimeError("SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY missing for DB upsert")
    url = f"{cfg.supabase_url}/rest/v1/call_recordings?on_conflict=call_id"
    headers = {
        "Authorization": f"Bearer {cfg.supabase_service_role_key}",
        "apikey": cfg.supabase_service_role_key,
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, json=row, headers=headers)
        if resp.status_code not in (200, 201, 204):
            raise RuntimeError(f"call_recordings upsert failed ({resp.status_code}): {resp.text[:200]}")


async def process_recording_job(cfg: RecorderSettings, payload: RecordingWebhookPayload) -> None:
    rx_path = validate_path_within_base(payload.rx_path, cfg.recording_base_dir)
    tx_path = validate_path_within_base(payload.tx_path, cfg.recording_base_dir)
    mix_path = validate_path_within_base(payload.mix_path, cfg.recording_base_dir) if payload.mix_path else None

    stereo_wav = rx_path.parent / f"{payload.call_id}_stereo.wav"
    merged = await asyncio.to_thread(merge_stereo_wav, rx_path, tx_path, stereo_wav)
    if merged is None:
        logger.info("Skipping empty recording for call_id=%s", payload.call_id)
        return

    final_path: Path = merged["output_path"]
    ext = "wav"
    content_type = "audio/wav"
    if cfg.enable_opus_compression:
        ogg_path = rx_path.parent / f"{payload.call_id}_stereo.ogg"
        opus_meta = await compress_to_opus(final_path, ogg_path)
        final_path = opus_meta["output_path"]
        merged["size_bytes"] = opus_meta["size_bytes"]
        merged["sha256_hex"] = opus_meta["sha256_hex"]
        ext = "ogg"
        content_type = "audio/ogg"

    object_path = build_storage_object_path(
        payload.tenant_id, payload.direction, payload.call_id, ext, payload.recorded_at
    )
    bucket_name = cfg.s3_bucket if cfg.storage_backend == "s3" else cfg.storage_bucket

    if cfg.dry_run:
        logger.info(
            "DRY_RUN=true: merged stereo recording call_id=%s path=%s duration=%.2fs sha256=%s (skipping upload/DB/delete)",
            payload.call_id,
            final_path,
            merged["duration_sec"],
            merged["sha256_hex"],
        )
        return

    file_bytes = await asyncio.to_thread(final_path.read_bytes)
    await _retry_async(lambda: upload_recording_bytes(cfg, object_path, file_bytes, content_type))

    db_row = {
        "tenant_id": payload.tenant_id,
        "call_id": payload.call_id,
        "direction": payload.direction,
        "source_mode": payload.source_mode,
        "remote_number": payload.remote_number or None,
        "local_number": payload.local_number or None,
        "storage_backend": "s3" if cfg.storage_backend == "s3" else "supabase",
        "storage_bucket": bucket_name,
        "storage_path": object_path,
        "channel_map": {"left": "remote_pstn", "right": "agent"},
        "sample_rate_hz": merged["sample_rate_hz"],
        "duration_sec": merged["duration_sec"],
        "size_bytes": merged["size_bytes"],
        "sha256_hex": merged["sha256_hex"],
        "recorded_at": payload.recorded_at or datetime.now(timezone.utc).isoformat(),
    }
    await _retry_async(lambda: upsert_call_recording_row(cfg, db_row))

    if cfg.delete_local_after_upload:
        for p in (rx_path, tx_path, mix_path, stereo_wav, final_path):
            if p and p.is_file():
                p.unlink(missing_ok=True)


def create_app(settings_override: Optional[RecorderSettings] = None) -> FastAPI:
    cfg = settings_override or RecorderSettings()
    job_queue: asyncio.Queue[RecordingWebhookPayload] = asyncio.Queue(maxsize=cfg.queue_maxsize)
    semaphore = asyncio.Semaphore(cfg.max_concurrent_jobs)
    workers: list[asyncio.Task[Any]] = []

    async def _worker_loop() -> None:
        while True:
            item = await job_queue.get()
            try:
                async with semaphore:
                    await process_recording_job(cfg, item)
            except Exception as exc:
                logger.exception("Recorder job failed for call_id=%s: %s", item.call_id, exc)
            finally:
                job_queue.task_done()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        for _ in range(cfg.max_concurrent_jobs):
            workers.append(asyncio.create_task(_worker_loop()))
        try:
            yield
        finally:
            for w in workers:
                w.cancel()

    app = FastAPI(title="TeloxTech Stereo Call Recorder", version="1.0.0", lifespan=lifespan)
    app.state.cfg = cfg
    app.state.queue = job_queue

    @app.get("/healthz")
    async def healthz() -> Dict[str, Any]:
        return {
            "status": "ok",
            "dry_run": cfg.dry_run,
            "storage_backend": cfg.storage_backend,
            "queued_jobs": job_queue.qsize(),
        }

    @app.post("/webhooks/asterisk/recording", status_code=status.HTTP_202_ACCEPTED)
    async def ingest_asterisk_recording(
        request: Request,
        x_webhook_timestamp: str = Header(default=""),
        x_webhook_signature: str = Header(default=""),
    ) -> Dict[str, Any]:
        raw_body = await request.body()
        verify_hmac_signature(
            secret=cfg.webhook_secret,
            timestamp_header=x_webhook_timestamp,
            signature_header=x_webhook_signature,
            raw_body=raw_body,
            max_age_seconds=cfg.webhook_max_age_seconds,
        )
        try:
            payload = RecordingWebhookPayload.model_validate(json.loads(raw_body.decode("utf-8")))
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid payload: {exc}") from exc

        for p_str in [payload.rx_path, payload.tx_path] + ([payload.mix_path] if payload.mix_path else []):
            try:
                validate_path_within_base(p_str, cfg.recording_base_dir)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        try:
            job_queue.put_nowait(payload)
        except asyncio.QueueFull as exc:
            raise HTTPException(status_code=503, detail="Recorder queue full") from exc

        return {"accepted": True, "call_id": payload.call_id}

    @app.get("/recordings/{call_id}/playback-url")
    async def get_playback_url(call_id: str, authorization: str = Header(default="")) -> Dict[str, Any]:
        if not SAFE_ID_RE.match(call_id):
            raise HTTPException(status_code=400, detail="Invalid call_id")
        if not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing Bearer JWT")
        if not cfg.supabase_url or not cfg.supabase_anon_key or not cfg.supabase_service_role_key:
            raise HTTPException(status_code=500, detail="Supabase configuration incomplete")

        # Verify caller ownership strictly through PostgREST + RLS using caller JWT & anon key.
        rls_url = f"{cfg.supabase_url}/rest/v1/call_recordings?call_id=eq.{quote(call_id)}&select=call_id,storage_backend,storage_bucket,storage_path,duration_sec,channel_map&limit=1"
        async with httpx.AsyncClient(timeout=10.0) as client:
            rls_resp = await client.get(
                rls_url,
                headers={"Authorization": authorization, "apikey": cfg.supabase_anon_key},
            )
            if rls_resp.status_code in (401, 403):
                raise HTTPException(status_code=401, detail="Invalid or unauthorized JWT")
            if rls_resp.status_code != 200:
                raise HTTPException(status_code=502, detail="RLS lookup failed")
            rows = rls_resp.json()
            if not rows:
                raise HTTPException(status_code=404, detail="Recording not found")
            rec = rows[0]

        if rec["storage_backend"] == "s3":
            import boto3

            def _sign_s3() -> str:
                kwargs: Dict[str, Any] = {"region_name": cfg.s3_region}
                if cfg.s3_endpoint_url:
                    kwargs["endpoint_url"] = cfg.s3_endpoint_url
                s3_client = boto3.client("s3", **kwargs)
                return s3_client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": rec["storage_bucket"], "Key": rec["storage_path"]},
                    ExpiresIn=300,
                )

            signed_url = await asyncio.to_thread(_sign_s3)
            return {"call_id": call_id, "signed_url": signed_url, "expires_in": 300, "channel_map": rec["channel_map"]}

        sign_url = f"{cfg.supabase_url}/storage/v1/object/sign/{rec['storage_bucket']}/{quote(rec['storage_path'])}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            sign_resp = await client.post(
                sign_url,
                json={"expiresIn": 300},
                headers={
                    "Authorization": f"Bearer {cfg.supabase_service_role_key}",
                    "apikey": cfg.supabase_service_role_key,
                },
            )
            if sign_resp.status_code != 200:
                raise HTTPException(status_code=502, detail="Failed to sign playback URL")
            signed_path = sign_resp.json().get("signedURL", "")
        full_url = f"{cfg.supabase_url}/storage/v1{signed_path}" if signed_path.startswith("/") else signed_path
        return {"call_id": call_id, "signed_url": full_url, "expires_in": 300, "channel_map": rec["channel_map"]}

    return app


app = create_app()
