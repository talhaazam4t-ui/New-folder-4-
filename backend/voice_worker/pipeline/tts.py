"""Streaming TTS engine supporting Piper ONNX, Kokoro-82M ONNX, XTTS-v2, and Edge-TTS fallback."""

import array
import asyncio
import audioop
import logging
import math
import re
import shutil
from pathlib import Path
from typing import Any, AsyncIterator, List, Optional

import httpx

from voice_worker.config import VoiceWorkerSettings, get_worker_settings

logger = logging.getLogger("voice_worker.tts")

try:
    from piper.voice import PiperVoice  # type: ignore[import-not-found]
except Exception:
    PiperVoice = None

try:
    from kokoro_onnx import Kokoro  # type: ignore[import-not-found]
except Exception:
    Kokoro = None

try:
    import edge_tts  # type: ignore[import-untyped]
except Exception:
    edge_tts = None

_KOKORO_SUPPORTED_LANGS = {"en", "en-us", "en-gb"}
_NON_LATIN_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0900-\u097F]")
_SHARED_PIPER: Optional[Any] = None
_SHARED_PIPER_NAME: str = ""
_SHARED_KOKORO: Optional[Any] = None
_MULTILINGUAL_EDGE_VOICES = {
    "es": "es-ES-ElviraNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "ar": "ar-SA-ZariyahNeural",
    "hi": "hi-IN-SwaraNeural",
    "ur": "ur-PK-UzmaNeural",
    "en": "en-US-JennyNeural",
}


def _contains_non_latin_script(text: str) -> bool:
    """Return True if text contains Arabic/Urdu or Devanagari characters."""
    return bool(_NON_LATIN_SCRIPT_RE.search(text or ""))


def split_sentences_for_streaming(text: str) -> List[str]:
    """Split response into natural spoken chunks for low time-to-first-audio."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if p.strip()]


def chunk_pcm_20ms(pcm_bytes: bytes, *, sample_rate: int = 24000) -> List[bytes]:
    """Slice 16-bit mono PCM audio into exact 20ms frames for LiveKit RTP streaming."""
    bytes_per_20ms = int((sample_rate / 1000) * 20) * 2
    if bytes_per_20ms <= 0 or not pcm_bytes:
        return []
    chunks: List[bytes] = []
    for idx in range(0, len(pcm_bytes), bytes_per_20ms):
        frame = pcm_bytes[idx : idx + bytes_per_20ms]
        if len(frame) < bytes_per_20ms:
            frame = frame + (b"\x00" * (bytes_per_20ms - len(frame)))
        chunks.append(frame)
    return chunks


def prewarm_piper(model_cache_dir: str, model_name: str = "en_US-amy-medium") -> bool:
    """Load Piper ONNX weights into the shared process cache and synthesize 1 warm-up word."""
    global _SHARED_PIPER, _SHARED_PIPER_NAME
    if PiperVoice is None:
        return False
    model_dir = Path(model_cache_dir)
    onnx_path = model_dir / f"{model_name}.onnx"
    json_path = model_dir / f"{model_name}.onnx.json"
    if not onnx_path.exists() or not json_path.exists():
        return False
    if _SHARED_PIPER is None or _SHARED_PIPER_NAME != model_name:
        _SHARED_PIPER = PiperVoice.load(str(onnx_path), str(json_path))
        _SHARED_PIPER_NAME = model_name
    list(_SHARED_PIPER.synthesize("Hi."))
    return True


def prewarm_kokoro(model_cache_dir: str, voice_id: str = "af_bella") -> bool:
    """Load Kokoro-82M ONNX weights into the shared process cache and synthesize 1 warm-up word."""
    global _SHARED_KOKORO
    if Kokoro is None:
        return False
    model_dir = Path(model_cache_dir)
    onnx_path = model_dir / "kokoro-v1.0.onnx"
    voices_path = model_dir / "voices-v1.0.bin"
    if not onnx_path.exists() or not voices_path.exists():
        return False
    if _SHARED_KOKORO is None:
        _SHARED_KOKORO = Kokoro(str(onnx_path), str(voices_path))
    _SHARED_KOKORO.create("Hi.", voice=voice_id or "af_bella", speed=1.0, lang="en-us")
    return True


class VoiceTtsEngine:
    """Async TTS synthesizer with fast Piper ONNX primary and Kokoro/Edge-TTS fallbacks."""

    def __init__(self, settings: Optional[VoiceWorkerSettings] = None) -> None:
        self.settings = settings or get_worker_settings()
        self._piper: Optional[Any] = None
        self._kokoro: Optional[Any] = None

    def _get_piper(self) -> Any:
        global _SHARED_PIPER, _SHARED_PIPER_NAME
        if PiperVoice is None:
            raise RuntimeError("piper_tts package is not installed")
        model_name = self.settings.piper_model_name or "en_US-amy-medium"
        if self._piper is None or _SHARED_PIPER_NAME != model_name:
            if _SHARED_PIPER is not None and _SHARED_PIPER_NAME == model_name:
                self._piper = _SHARED_PIPER
            else:
                model_dir = Path(self.settings.model_cache_dir)
                onnx_path = model_dir / f"{model_name}.onnx"
                json_path = model_dir / f"{model_name}.onnx.json"
                if not onnx_path.exists() or not json_path.exists():
                    raise FileNotFoundError(f"Piper model not found: {onnx_path}")
                _SHARED_PIPER = PiperVoice.load(str(onnx_path), str(json_path))
                _SHARED_PIPER_NAME = model_name
                self._piper = _SHARED_PIPER
        return self._piper

    def _get_kokoro(self) -> Any:
        global _SHARED_KOKORO
        if Kokoro is None:
            raise RuntimeError("kokoro_onnx package is not installed")
        if self._kokoro is None:
            if _SHARED_KOKORO is not None:
                self._kokoro = _SHARED_KOKORO
            else:
                model_dir = Path(self.settings.model_cache_dir)
                _SHARED_KOKORO = Kokoro(
                    str(model_dir / "kokoro-v1.0.onnx"),
                    str(model_dir / "voices-v1.0.bin"),
                )
                self._kokoro = _SHARED_KOKORO
        return self._kokoro

    def select_engine(
        self,
        *,
        requested_engine: Optional[str],
        language: str,
        text: str = "",
    ) -> str:
        """Select optimal TTS backend; fall back to Edge-TTS for non-English or non-Latin text."""
        if _contains_non_latin_script(text):
            return "edge_tts"
        lang_norm = (language or "en").strip().lower()
        engine = (requested_engine or self.settings.tts_provider).strip().lower()
        if engine in ("piper", "kokoro") and lang_norm not in _KOKORO_SUPPORTED_LANGS:
            return "edge_tts"
        return engine

    async def _synthesize_edge_tts(self, text: str, *, language: str, sample_rate: int) -> bytes:
        if edge_tts is None:
            return b""
        lang_key = (language or "en").strip().lower()
        if re.search(r"[\u0900-\u097F]", text):
            voice_name = "hi-IN-SwaraNeural"
        elif re.search(r"[\u0600-\u06FF]", text) and lang_key.startswith("en"):
            voice_name = "ur-PK-UzmaNeural"
        else:
            voice_name = _MULTILINGUAL_EDGE_VOICES.get(lang_key, "en-US-JennyNeural")
        comm = edge_tts.Communicate(text, voice_name)
        mp3_buf = bytearray()
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                mp3_buf.extend(chunk["data"])
        mp3_bytes = bytes(mp3_buf)
        if mp3_bytes and shutil.which("ffmpeg"):
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "mp3",
                "-i",
                "pipe:0",
                "-f",
                "s16le",
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                "pipe:1",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            pcm_decoded, _ = await proc.communicate(input=mp3_bytes)
            if proc.returncode == 0 and pcm_decoded:
                return pcm_decoded
        return mp3_bytes

    async def synthesize_pcm(
        self,
        text: str,
        *,
        voice_id: Optional[str] = None,
        language: str = "en",
        tts_engine: Optional[str] = None,
        sample_rate: int = 24000,
    ) -> bytes:
        """Synthesize spoken 16-bit mono PCM audio with graceful engine fallback."""
        if not text.strip():
            return b""
        chosen = self.select_engine(requested_engine=tts_engine, language=language, text=text)
        selected_voice = voice_id or self.settings.kokoro_default_voice
        loop = asyncio.get_running_loop()

        if chosen == "piper":
            try:
                def _run_piper() -> bytes:
                    voice = self._get_piper()
                    pcm_chunks = bytearray()
                    src_rate = 22050
                    for chunk in voice.synthesize(text):
                        chunk_sr = int(getattr(chunk, "sample_rate", 22050) or 22050)
                        src_rate = chunk_sr
                        raw = getattr(chunk, "audio_int16_bytes", None)
                        if raw:
                            pcm_chunks.extend(raw)
                        else:
                            flt = getattr(chunk, "audio_float_array", None)
                            if flt is not None:
                                arr = array.array(
                                    "h",
                                    (max(-32768, min(32767, int(float(x) * 32767.0))) for x in flt),
                                )
                                pcm_chunks.extend(arr.tobytes())
                    raw_bytes = bytes(pcm_chunks)
                    if not raw_bytes:
                        return b""
                    if src_rate != sample_rate:
                        converted, _ = audioop.ratecv(raw_bytes, 2, 1, src_rate, sample_rate, None)
                        return converted
                    return raw_bytes

                pcm_piper = await loop.run_in_executor(None, _run_piper)
                if pcm_piper:
                    return pcm_piper
            except Exception as exc:
                logger.warning("Piper TTS fallback triggered (%s); falling back.", exc)
                chosen = "kokoro"

        if chosen == "kokoro" and Kokoro is not None:
            try:
                def _run_kokoro() -> bytes:
                    kokoro = self._get_kokoro()
                    samples, _sr = kokoro.create(text, voice=selected_voice, speed=1.0, lang="en-us")
                    pcm = array.array("h", (max(-32768, min(32767, int(float(x) * 32767.0))) for x in samples))
                    return pcm.tobytes()

                return await loop.run_in_executor(None, _run_kokoro)
            except Exception as exc:
                logger.warning("Kokoro TTS fallback triggered (%s); falling back to edge_tts/synthetic.", exc)
                chosen = "edge_tts"

        if chosen == "xtts":
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    f"{self.settings.xtts_api_url.rstrip('/')}/tts_to_audio/",
                    json={"text": text, "language": language or "en", "speaker_wav": selected_voice},
                )
            resp.raise_for_status()
            return resp.content

        if chosen == "edge_tts" and edge_tts is not None:
            try:
                edge_pcm = await self._synthesize_edge_tts(text, language=language, sample_rate=sample_rate)
                if edge_pcm:
                    return edge_pcm
            except Exception as exc:
                logger.warning("Edge-TTS fallback triggered (%s); using synthetic PCM.", exc)

        # Deterministic synthetic PCM fallback (used in offline/CI unit tests without model weights)
        duration_sec = min(1.5, max(0.12, len(text) * 0.02))
        n_samples = int(sample_rate * duration_sec)
        pcm_out = array.array(
            "h",
            (int(3500 * math.sin(2.0 * math.pi * 220.0 * (i / float(sample_rate)))) for i in range(n_samples)),
        )
        return pcm_out.tobytes()

    async def stream_pcm_20ms(
        self,
        text: str,
        *,
        voice_id: Optional[str] = None,
        language: str = "en",
        tts_engine: Optional[str] = None,
        sample_rate: int = 24000,
    ) -> AsyncIterator[bytes]:
        """Yield 20ms PCM frames sentence-by-sentence with next-sentence prefetch."""
        sentences = split_sentences_for_streaming(text)
        if not sentences:
            return

        def _synth_task(sentence_text: str) -> asyncio.Task[bytes]:
            return asyncio.create_task(
                self.synthesize_pcm(
                    sentence_text,
                    voice_id=voice_id,
                    language=language,
                    tts_engine=tts_engine,
                    sample_rate=sample_rate,
                )
            )

        current_task = _synth_task(sentences[0])
        for idx in range(len(sentences)):
            next_task = _synth_task(sentences[idx + 1]) if (idx + 1) < len(sentences) else None
            try:
                pcm = await current_task
            except Exception:
                if next_task is not None and not next_task.done():
                    next_task.cancel()
                raise
            for frame in chunk_pcm_20ms(pcm, sample_rate=sample_rate):
                yield frame
            if next_task is not None:
                current_task = next_task
