"""Background noise reduction pre-processor using RNNoise with spectral/high-pass fallback."""

import array
import math
from typing import Any, Optional

try:
    import rnnoise  # type: ignore[import-not-found]
except Exception:
    rnnoise = None


class AudioDenoiser:
    """Suppresses background line/street noise on 16-bit signed PCM frames."""

    def __init__(self, sample_rate: int = 16000, noise_gate_rms: float = 140.0) -> None:
        self.sample_rate = sample_rate
        self.noise_gate_rms = noise_gate_rms
        self._prev_x = 0.0
        self._prev_y = 0.0
        self._native: Optional[Any] = None
        if rnnoise is not None and hasattr(rnnoise, "RNNoise"):
            try:
                self._native = rnnoise.RNNoise()
            except Exception:
                self._native = None

    @property
    def backend_name(self) -> str:
        """Report whether native RNNoise or built-in DSP high-pass filter is active."""
        return "rnnoise" if self._native is not None else "dsp_highpass_gate"

    def process_frame(self, pcm_bytes: bytes, *, enabled: bool = True) -> bytes:
        """Denoise 16-bit little-endian mono PCM audio bytes (returns original if disabled)."""
        if not enabled or len(pcm_bytes) < 2:
            return pcm_bytes

        if self._native is not None and hasattr(self._native, "process_frame"):
            try:
                return bytes(self._native.process_frame(pcm_bytes))
            except Exception:
                pass

        # Built-in 1st-order DC-blocking high-pass filter + soft noise gate
        samples = array.array("h")
        samples.frombytes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
        if not samples:
            return pcm_bytes

        alpha = 0.96
        energy_acc = 0.0
        filtered = array.array("h")
        for sample in samples:
            x = float(sample)
            y = alpha * (self._prev_y + x - self._prev_x)
            self._prev_x = x
            self._prev_y = y
            energy_acc += y * y
            clamped = max(-32768, min(32767, int(y)))
            filtered.append(clamped)

        rms = math.sqrt(energy_acc / len(filtered))
        if rms < self.noise_gate_rms:
            # Smooth attenuation (-18dB) rather than abrupt hard zeroing
            for idx in range(len(filtered)):
                filtered[idx] = int(filtered[idx] * 0.12)
        return filtered.tobytes()
