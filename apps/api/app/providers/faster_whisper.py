from __future__ import annotations

import importlib
from pathlib import Path
from types import ModuleType
from typing import Any, SupportsFloat, SupportsIndex, cast

from app.core.config import Settings
from app.providers.contracts import TranscriptResult, TranscriptSegment, TranscriptWord
from app.services.errors import AppError
from app.services.preflight import cuda_is_available


class FasterWhisperTranscriptionProvider:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def transcribe(self, audio_path: Path) -> TranscriptResult:
        module = _import_faster_whisper()
        model_class = module.WhisperModel
        device = _resolve_device(self._settings.asr_device)
        compute_type = _resolve_compute_type(self._settings.asr_compute_type, device)
        model = model_class(self._settings.asr_model, device=device, compute_type=compute_type)

        raw_segments, raw_info = model.transcribe(
            str(audio_path),
            word_timestamps=True,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        info = cast(Any, raw_info)
        transcript_segments: list[TranscriptSegment] = []
        transcript_words: list[TranscriptWord] = []
        text_parts: list[str] = []

        for index, raw_segment in enumerate(raw_segments):
            segment = cast(Any, raw_segment)
            segment_words: list[TranscriptWord] = []
            for raw_word in getattr(segment, "words", None) or []:
                word = cast(Any, raw_word)
                transcript_word = TranscriptWord(
                    start_ms=_seconds_to_ms(float(word.start)),
                    end_ms=_seconds_to_ms(float(word.end)),
                    text=str(word.word).strip(),
                    probability=_optional_float(getattr(word, "probability", None)),
                )
                segment_words.append(transcript_word)
                transcript_words.append(transcript_word)

            segment_text = str(segment.text).strip()
            text_parts.append(segment_text)
            transcript_segments.append(
                TranscriptSegment(
                    index=index,
                    start_ms=_seconds_to_ms(float(segment.start)),
                    end_ms=_seconds_to_ms(float(segment.end)),
                    text=segment_text,
                    language=str(getattr(info, "language", "unknown") or "unknown"),
                    avg_logprob=_optional_float(getattr(segment, "avg_logprob", None)),
                    no_speech_prob=_optional_float(getattr(segment, "no_speech_prob", None)),
                    words=segment_words,
                )
            )

        return TranscriptResult(
            text=" ".join(part for part in text_parts if part).strip(),
            language=str(getattr(info, "language", "unknown") or "unknown"),
            provider="faster_whisper",
            model=self._settings.asr_model,
            duration_ms=_optional_duration_ms(getattr(info, "duration", None)),
            words=transcript_words,
            segments=transcript_segments,
        )


def _import_faster_whisper() -> ModuleType:
    try:
        return importlib.import_module("faster_whisper")
    except ImportError as exc:
        raise AppError(
            "FASTER_WHISPER_NOT_INSTALLED",
            "faster-whisper не установлен. Используйте ASR_PROVIDER=mock или установите provider.",
        ) from exc


def _resolve_device(value: str) -> str:
    if value != "auto":
        return value
    return "cuda" if cuda_is_available() else "cpu"


def _resolve_compute_type(value: str, device: str) -> str:
    if value != "auto":
        return value
    return "float16" if device == "cuda" else "int8"


def _seconds_to_ms(value: float) -> int:
    return round(value * 1000)


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(cast(str | bytes | SupportsFloat | SupportsIndex, value))


def _optional_duration_ms(value: object) -> int | None:
    if value is None:
        return None
    return _seconds_to_ms(float(cast(str | bytes | SupportsFloat | SupportsIndex, value)))
