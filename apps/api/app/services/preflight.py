from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from shutil import which

from app.core.config import Settings


@dataclass(frozen=True)
class PreflightItem:
    name: str
    ok: bool
    message: str


def build_preflight(settings: Settings) -> list[PreflightItem]:
    data_dir = Path(settings.data_dir)
    ffmpeg_found = which(settings.ffmpeg_path) is not None
    ffprobe_found = which(settings.ffprobe_path) is not None
    cuda_available = cuda_is_available()
    return [
        PreflightItem(
            name="backend",
            ok=True,
            message="FastAPI is running.",
        ),
        PreflightItem(
            name="data_dir",
            ok=data_dir.exists() or data_dir.parent.exists(),
            message=str(data_dir),
        ),
        PreflightItem(
            name="database",
            ok=settings.database_url.startswith("sqlite:///"),
            message="SQLite configured.",
        ),
        PreflightItem(
            name="ffmpeg",
            ok=ffmpeg_found,
            message="Found in PATH." if ffmpeg_found else "Not found in PATH.",
        ),
        PreflightItem(
            name="ffprobe",
            ok=ffprobe_found,
            message="Found in PATH." if ffprobe_found else "Not found in PATH.",
        ),
        PreflightItem(
            name="asr_provider",
            ok=settings.asr_provider in {"mock", "faster_whisper"},
            message=f"{settings.asr_provider} / {settings.asr_model}",
        ),
        PreflightItem(
            name="translation_provider",
            ok=(
                settings.translation_provider == "mock"
                or (
                    settings.translation_provider == "openai_compatible"
                    and bool(settings.llm_base_url)
                    and bool(settings.llm_api_key)
                    and bool(settings.llm_model)
                )
            ),
            message=(
                "mock / локальный тестовый сценарий"
                if settings.translation_provider == "mock"
                else f"{settings.translation_provider} / {settings.llm_model or 'model not set'}"
            ),
        ),
        PreflightItem(
            name="gpu",
            ok=True,
            message=(
                "CUDA GPU detected."
                if cuda_available
                else "CUDA GPU not detected; CPU fallback is expected."
            ),
        ),
        PreflightItem(
            name="providers",
            ok=True,
            message="Provider adapters configured.",
        ),
    ]


def cuda_is_available() -> bool:
    if which("nvidia-smi") is None:
        return False
    try:
        completed = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0 and bool(completed.stdout.strip())
