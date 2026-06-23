from __future__ import annotations

import wave
from pathlib import Path

from app.services.errors import AppError


def measure_wav_duration_ms(path: Path) -> int:
    try:
        with wave.open(str(path), "rb") as wav_file:
            frame_rate = wav_file.getframerate()
            frame_count = wav_file.getnframes()
    except (OSError, EOFError, wave.Error) as exc:
        raise AppError(
            "TTS_AUDIO_INVALID",
            "Сгенерированный TTS-файл не является корректным WAV.",
            recoverable=False,
        ) from exc

    if frame_rate <= 0 or frame_count < 0:
        raise AppError(
            "TTS_AUDIO_INVALID",
            "Сгенерированный WAV содержит некорректные параметры.",
            recoverable=False,
        )
    return round(frame_count * 1000 / frame_rate)


def raw_fit_ratio(duration_ms: int, start_ms: int, end_ms: int) -> float | None:
    target_ms = end_ms - start_ms
    if duration_ms < 0 or target_ms <= 0:
        return None
    return round(duration_ms / target_ms, 4)
