from __future__ import annotations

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
            ok=which(settings.ffmpeg_path) is not None,
            message="Found in PATH." if which(settings.ffmpeg_path) else "Not found in PATH.",
        ),
        PreflightItem(
            name="ffprobe",
            ok=which(settings.ffprobe_path) is not None,
            message="Found in PATH." if which(settings.ffprobe_path) else "Not found in PATH.",
        ),
        PreflightItem(
            name="providers",
            ok=True,
            message="Mock providers configured for Phase 0.",
        ),
    ]

