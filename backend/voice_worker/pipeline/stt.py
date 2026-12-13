"""Async Speech-to-Text engine supporting Faster-Whisper (int8 CPU) and Groq Whisper."""

import array
import asyncio
import io
import wave
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings

try:
    from faster_whisper import WhisperModel  # type: ignore[import-untyped]
except Exception:
    WhisperModel = None


def resample_pcm16(pcm_bytes: bytes, *, src_rate: int, dst_rate: int) -> bytes:
    """Linear resample 16-bit mono PCM bytes cleanly (e.g., 8kHz SIP <-> 16kHz Whisper)."""
    if src_rate == dst_rate or len(pcm_bytes) < 4:
        return pcm_bytes
    src = array.array("h")
    src.frombytes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
    n_src = len(src)
    if n_src < 2:
        return pcm_bytes

    n_dst = max(1, int(round(n_src * (dst_rate / float(src_rate)))))
    dst = array.array("h")
    scale = (n_src - 1) / float(max(1, n_dst - 1))
    for i in range(n_dst):
        pos = i * scale
        idx = int(pos)
        frac = pos - idx
        s0 = src[idx]
        s1 = src[min(n_src - 1, idx + 1)]
        dst.append(int(s0 + (s1 - s0) * frac))
    return dst.tobytes()


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw mono 16-bit PCM bytes into a standard WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class VoiceSttEngine:
    """Dual-mode async STT engine (local Faster-Whisper int8 vs Groq Whisper API)."""

    def __init__(self, settings: Optional[VoiceWorkerSettings] = None) -> None:
        self.settings = settings or get_worker_settings()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="vos-whisper")
        self._model: Optional[Any] = None

    def _get_whisper_model(self) -> Any:
        if WhisperModel is None:
            raise RuntimeError("faster-whisper is not installed in this environment")
        if self._model is None:
            self._model = WhisperModel(
                self.settings.whisper_model_size,
                device="cpu",
                compute_type="int8",
                download_root=self.settings.model_cache_dir,
            )
        return self._model

    def _transcribe_wav_sync(self, wav_bytes: bytes, language: str) -> str:
        model = self._get_whisper_model()
        segments, _info = model.transcribe(
            io.BytesIO(wav_bytes),
            language=language or "en",
            beam_size=1,
            vad_filter=True,
        )
        return " ".join(seg.text.strip() for seg in segments if seg.text).strip()

    async def _transcribe_via_groq(self, wav_bytes: bytes, language: str) -> str:
        keys = [
            k.strip()
            for k in (self.settings.groq_api_key or "", self.settings.groq_second_api_key or "")
            if k and k.strip()
        ]
        if not keys:
            raise RuntimeError("GROQ_API_KEY is not configured for groq_whisper STT")
        data = {
            "model": "whisper-large-v3-turbo",
            "language": language or "en",
            "prompt": "Business names, medical clinics, dental clinics, services, opening hours, pricing, Pakistan, US, English.",
            "response_format": "json",
        }
        last_exc: Optional[Exception] = None
        async with httpx.AsyncClient(timeout=20.0) as client:
            for api_key in keys:
                try:
                    files = {"file": ("audio.wav", wav_bytes, "audio/wav")}
                    resp = await client.post(
                        "https://api.groq.com/openai/v1/audio/transcriptions",
                        headers={"Authorization": f"Bearer {api_key}"},
                        data=data,
                        files=files,
                    )
                    resp.raise_for_status()
                    return str((resp.json() or {}).get("text") or "").strip()
                except Exception as exc:
                    last_exc = exc
        if last_exc is not None:
            raise last_exc
        return ""

    async def transcribe_pcm(
        self,
        pcm_bytes: bytes,
        *,
        sample_rate: int = 16000,
        language: str = "en",
        provider_override: Optional[str] = None,
    ) -> str:
        """Transcribe raw 16-bit mono PCM audio asynchronously without blocking the event loop."""
        if not pcm_bytes:
            return ""
        pcm_16k = resample_pcm16(pcm_bytes, src_rate=sample_rate, dst_rate=16000)
        wav_bytes = pcm16_to_wav_bytes(pcm_16k, sample_rate=16000)

        provider = provider_override or self.settings.stt_provider
        if provider == "groq_whisper":
            try:
                return await self._transcribe_via_groq(wav_bytes, language)
            except Exception:
                if WhisperModel is None or provider_override == "groq_whisper":
                    raise

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._executor,
            self._transcribe_wav_sync,
            wav_bytes,
            language,
        )
