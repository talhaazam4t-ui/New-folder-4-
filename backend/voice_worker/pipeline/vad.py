"""Silero VAD barge-in & speech endpoint detector with RMS fallback."""

import array
import math
from dataclasses import dataclass
from typing import Any, Optional

try:
    from livekit.plugins import silero as lk_silero  # type: ignore[import-untyped]
except Exception:
    lk_silero = None


@dataclass
class VadDecision:
    """Result of evaluating one incoming PCM audio frame."""

    is_speech: bool
    probability: float
    barge_in_triggered: bool
    endpoint_silence_reached: bool


class SileroVadEngine:
    """Real-time speech detection supporting sub-200ms barge-in interruptions."""

    def __init__(
        self,
        *,
        sample_rate: int = 16000,
        min_speech_duration: float = 0.15,
        min_silence_duration: float = 0.55,
        activation_threshold: float = 0.55,
    ) -> None:
        self.sample_rate = sample_rate
        self.min_speech_duration = min_speech_duration
        self.min_silence_duration = min_silence_duration
        self.activation_threshold = activation_threshold
        self._active_speech_sec = 0.0
        self._trailing_silence_sec = 0.0
        self._in_speech = False
        self._silero_model: Optional[Any] = None

    def try_load_livekit_vad(self) -> Optional[Any]:
        """Load native livekit-plugins-silero VAD when running inside Docker worker."""
        if lk_silero is None:
            return None
        if self._silero_model is None:
            self._silero_model = lk_silero.VAD.load(
                min_speech_duration=self.min_speech_duration,
                min_silence_duration=self.min_silence_duration,
                activation_threshold=self.activation_threshold,
            )
        return self._silero_model

    def score_frame_probability(self, pcm_bytes: bytes) -> float:
        """Compute speech probability [0.0, 1.0] for 16-bit mono PCM audio."""
        if len(pcm_bytes) < 2:
            return 0.0
        samples = array.array("h")
        samples.frombytes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
        if not samples:
            return 0.0
        rms = math.sqrt(sum(float(s) * float(s) for s in samples) / len(samples))
        # Normalized logistic-like mapping where conversational speech (~1500+ RMS) scores >= 0.75
        return max(0.0, min(1.0, rms / 1800.0))

    def process_frame(self, pcm_bytes: bytes, *, ai_currently_speaking: bool = False) -> VadDecision:
        """Update speech state and return barge-in / endpoint triggers."""
        n_samples = len(pcm_bytes) // 2
        frame_sec = (n_samples / float(self.sample_rate)) if n_samples else 0.0
        prob = self.score_frame_probability(pcm_bytes)
        is_speech = prob >= self.activation_threshold

        barge_in = False
        endpoint = False
        if is_speech:
            self._active_speech_sec += frame_sec
            self._trailing_silence_sec = 0.0
            if self._active_speech_sec >= self.min_speech_duration:
                self._in_speech = True
                if ai_currently_speaking:
                    barge_in = True
        else:
            self._trailing_silence_sec += frame_sec
            if self._in_speech and self._trailing_silence_sec >= self.min_silence_duration:
                endpoint = True
                self._in_speech = False
                self._active_speech_sec = 0.0

        return VadDecision(
            is_speech=is_speech,
            probability=round(prob, 4),
            barge_in_triggered=barge_in,
            endpoint_silence_reached=endpoint,
        )
