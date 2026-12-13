"""Environment configuration for the real-time Open-Source Voice AI Worker."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent


class VoiceWorkerSettings(BaseSettings):
    """Settings for LiveKit Voice Worker (RNNoise, Silero VAD, Whisper, DeepSeek/Groq, Kokoro)."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_DIR / ".env"), str(_ROOT_DIR / ".env.voice-os")),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    livekit_url: str = Field(default="ws://127.0.0.1:7880", alias="LIVEKIT_URL")
    livekit_api_key: str = Field(default="devkey", alias="LIVEKIT_API_KEY")
    livekit_api_secret: str = Field(
        default="devsecret_change_me_32_chars_minimum",
        alias="LIVEKIT_API_SECRET",
    )

    backend_api_url: str = Field(
        default="https://teloxtech.stream/api/v1/voice-os",
        alias="BACKEND_API_URL",
    )
    internal_webhook_secret: str = Field(
        default="change_me_voice_os_internal_secret",
        alias="VOICE_OS_INTERNAL_WEBHOOK_SECRET",
    )
    redis_url: str = Field(default="", alias="REDIS_URL")

    # STT Engine toggles
    stt_provider: Literal["faster_whisper", "groq_whisper"] = Field(
        default="groq_whisper",
        alias="STT_PROVIDER",
    )
    whisper_model_size: str = Field(default="base", alias="WHISPER_MODEL_SIZE")
    groq_api_key: Optional[str] = Field(default=None, alias="GROQ_API_KEY")
    groq_second_api_key: Optional[str] = Field(default=None, alias="GROQ_SECOND_API_KEY")

    # LLM Engine toggles
    llm_provider: Literal["deepseek", "groq"] = Field(
        default="deepseek",
        alias="LLM_PROVIDER",
    )
    deepseek_api_key: Optional[str] = Field(default=None, alias="DEEPSEEK_API_KEY")
    deepseek_model: str = Field(default="deepseek-chat", alias="DEEPSEEK_MODEL")
    groq_llm_model: str = Field(default="qwen/qwen3.8-27b", alias="GROQ_LLM_MODEL")

    # TTS Engine toggles
    tts_provider: Literal["piper", "kokoro", "edge_tts", "xtts"] = Field(
        default="piper",
        alias="TTS_PROVIDER",
    )
    piper_model_name: str = Field(default="en_US-amy-medium", alias="PIPER_MODEL_NAME")
    force_fast_tts: bool = Field(default=True, alias="FORCE_FAST_TTS")
    kokoro_default_voice: str = Field(default="af_bella", alias="KOKORO_DEFAULT_VOICE")
    xtts_api_url: str = Field(default="http://127.0.0.1:8020", alias="XTTS_API_URL")

    # Model cache & VPS RAM safety
    model_cache_dir: str = Field(default="/models", alias="MODEL_CACHE_DIR")
    max_worker_concurrent_jobs: int = Field(
        default=4,
        ge=1,
        le=64,
        alias="MAX_WORKER_CONCURRENT_JOBS",
    )
    telnyx_sip_trunk_id: str = Field(default="", alias="TELNYX_SIP_TRUNK_ID")


@lru_cache(maxsize=1)
def get_worker_settings() -> VoiceWorkerSettings:
    """Return cached VoiceWorkerSettings instance."""
    return VoiceWorkerSettings()
