from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.services.errors import AppError


@dataclass(frozen=True)
class ProbeResult:
    duration_ms: int
    format_name: str
    size_bytes: int
    has_video: bool
    has_audio: bool
    audio_streams: int
    video_streams: int


@dataclass(frozen=True)
class AudioExtractionResult:
    asr_audio_path: Path
    original_audio_path: Path


def probe_video(path: Path, settings: Settings) -> ProbeResult:
    command = [
        settings.ffprobe_path,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=60)
    except FileNotFoundError as exc:
        raise AppError("FFPROBE_NOT_FOUND", "ffprobe не найден в PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise AppError("FFPROBE_TIMEOUT", "ffprobe не ответил за 60 секунд.") from exc

    if completed.returncode != 0:
        raise AppError("INVALID_MEDIA", "Не удалось прочитать видео через ffprobe.")

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise AppError("INVALID_FFPROBE_OUTPUT", "ffprobe вернул некорректный JSON.") from exc

    streams = payload.get("streams", [])
    audio_streams = [item for item in streams if item.get("codec_type") == "audio"]
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    format_payload = payload.get("format", {})
    duration_seconds = float(format_payload.get("duration") or 0)
    size_bytes = int(format_payload.get("size") or path.stat().st_size)

    if duration_seconds <= 0:
        raise AppError("INVALID_DURATION", "Не удалось определить длительность видео.")
    if duration_seconds > settings.max_video_duration_seconds:
        raise AppError("VIDEO_TOO_LONG", "Видео длиннее 30 минут.")
    if not audio_streams:
        raise AppError("NO_AUDIO_STREAM", "В видео не найден аудиопоток.")

    return ProbeResult(
        duration_ms=round(duration_seconds * 1000),
        format_name=str(format_payload.get("format_name") or "unknown"),
        size_bytes=size_bytes,
        has_video=bool(video_streams),
        has_audio=bool(audio_streams),
        audio_streams=len(audio_streams),
        video_streams=len(video_streams),
    )


def extract_audio_files(
    source_path: Path,
    working_dir: Path,
    settings: Settings,
) -> AudioExtractionResult:
    working_dir.mkdir(parents=True, exist_ok=True)
    asr_audio_path = working_dir / "asr.wav"
    original_audio_path = working_dir / "original_audio.wav"

    _run_ffmpeg(
        [
            settings.ffmpeg_path,
            "-y",
            "-i",
            str(source_path),
            "-map",
            "0:a:0",
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(asr_audio_path),
        ],
        timeout_seconds=settings.max_video_duration_seconds + 300,
    )
    _run_ffmpeg(
        [
            settings.ffmpeg_path,
            "-y",
            "-i",
            str(source_path),
            "-map",
            "0:a:0",
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ac",
            "2",
            "-ar",
            "48000",
            str(original_audio_path),
        ],
        timeout_seconds=settings.max_video_duration_seconds + 300,
    )

    return AudioExtractionResult(
        asr_audio_path=asr_audio_path,
        original_audio_path=original_audio_path,
    )


def _run_ffmpeg(command: list[str], timeout_seconds: int) -> None:
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
    except FileNotFoundError as exc:
        raise AppError("FFMPEG_NOT_FOUND", "ffmpeg не найден в PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise AppError("FFMPEG_TIMEOUT", "ffmpeg не ответил за отведённое время.") from exc

    if completed.returncode != 0:
        raise AppError(
            "AUDIO_EXTRACTION_FAILED",
            "Не удалось извлечь аудио через ffmpeg.",
        )
