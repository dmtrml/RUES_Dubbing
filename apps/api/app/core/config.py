from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    web_origin: str = "http://localhost:3000"
    data_dir: str = "./data"
    database_url: str = "sqlite:///./data/app.db"
    log_level: str = "INFO"

    worker_poll_seconds: int = 2
    stale_job_ttl_seconds: int = 900
    max_concurrent_gpu_jobs: int = 1

    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    max_upload_bytes: int = 2_147_483_648
    max_video_duration_seconds: int = 1800

    asr_provider: str = "mock"
    asr_model: str = "large-v3"
    asr_device: str = "auto"
    asr_compute_type: str = "auto"
    asr_batch_size: int = 8

    diarization_provider: str = "mock"
    hf_token: str = ""
    diarization_model: str = "pyannote/speaker-diarization-community-1"

    translation_provider: str = "mock"
    llm_base_url: str = ""
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = ""
    llm_timeout_seconds: int = 120

    tts_provider: str = "mock"
    elevenlabs_api_key: str = Field(default="", repr=False)
    elevenlabs_base_url: str = "https://api.elevenlabs.io"
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    elevenlabs_output_format: str = "mp3_44100_128"
    elevenlabs_max_retries: int = 3

    voxcpm2_model_id: str = "openbmb/VoxCPM2"
    voxcpm2_device: str = "auto"
    voxcpm2_compute_type: str = "auto"
    voxcpm2_output_sample_rate: int = 48_000
    voxcpm2_reference_audio_dir: str = "./data/voices"
    voxcpm2_max_retries: int = 1

    default_ducking_level: float = 0.18
    max_auto_tts_generations_per_segment: int = 2
    max_auto_atempo: float = 1.10


@lru_cache
def get_settings() -> Settings:
    return Settings()
