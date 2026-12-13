"""DSP Answering Machine Detection (AMD) for outbound Voice OS calls."""

import array
import math
from typing import Literal


class AnsweringMachineDetector:
    """Classifies initial outbound call audio as 'human', 'machine', or 'unknown'.

    Detects continuous 1000-1400 Hz voicemail/answering-machine beep tones via Goertzel
    energy ratio and overly long uninterrupted monologues typical of greetings.
    """

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate

    def _goertzel_power(self, samples: array.array, target_hz: float) -> float:
        n = len(samples)
        if n == 0:
            return 0.0
        k = int(0.5 + (n * target_hz) / self.sample_rate)
        omega = (2.0 * math.pi * k) / n
        coeff = 2.0 * math.cos(omega)
        q1 = 0.0
        q2 = 0.0
        for sample in samples:
            q0 = coeff * q1 - q2 + float(sample)
            q2 = q1
            q1 = q0
        return q1 * q1 + q2 * q2 - q1 * q2 * coeff

    def analyze_pcm(
        self,
        pcm_bytes: bytes,
        *,
        continuous_speech_seconds: float = 0.0,
    ) -> Literal["human", "machine", "unknown"]:
        """Classify a PCM audio window into human vs voicemail/answering machine."""
        if len(pcm_bytes) < 640:
            return "unknown"

        samples = array.array("h")
        samples.frombytes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
        total_energy = sum(float(s) * float(s) for s in samples)
        if total_energy <= 1e4:
            return "unknown"

        n = len(samples)
        # Check strong narrowband tone around typical 1000Hz-1400Hz voicemail beep
        max_tone_ratio = 0.0
        for freq in (1000.0, 1200.0, 1400.0):
            power = self._goertzel_power(samples, freq)
            # Parseval-normalized narrowband ratio
            ratio = (2.0 * power) / (n * total_energy + 1e-9)
            if ratio > max_tone_ratio:
                max_tone_ratio = ratio

        if max_tone_ratio > 0.55 or continuous_speech_seconds >= 4.2:
            return "machine"
        return "human"
