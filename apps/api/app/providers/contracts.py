from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class TranscriptWord:
    start_ms: int
    end_ms: int
    text: str
    probability: float | None = None


@dataclass(frozen=True)
class TranscriptSegment:
    index: int
    start_ms: int
    end_ms: int
    text: str
    language: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    words: list[TranscriptWord] | None = None


@dataclass(frozen=True)
class TranscriptResult:
    text: str
    language: str
    provider: str
    model: str
    duration_ms: int | None
    words: list[TranscriptWord]
    segments: list[TranscriptSegment]


@dataclass(frozen=True)
class DiarizationSegment:
    start_ms: int
    end_ms: int
    speaker_label: str


@dataclass(frozen=True)
class DiarizationResult:
    segments: list[DiarizationSegment]
    speakers: list[str]



@dataclass(frozen=True)
class TranslationInput:
    segment_id: str
    source_text: str
    previous_text: str | None
    next_text: str | None
    speaker_name: str | None
    target_duration_ms: int
    overlap_type: str


@dataclass(frozen=True)
class TranslationOutput:
    segment_id: str
    language: str
    language_confidence: float | None
    translation: str | None
    compact_translation: str | None
    needs_review: bool
    flags: list[str]


@dataclass(frozen=True)
class TTSRequest:
    segment_id: str
    text: str
    language_code: str
    previous_text: str | None
    next_text: str | None
    voice_profile_id: str
    external_voice_id: str | None
    reference_audio_path: Path | None
    reference_text: str | None
    model_id: str
    settings: dict[str, object]
    output_dir: Path


@dataclass(frozen=True)
class TTSResult:
    provider: str
    model_id: str
    source_path: Path
    external_request_id: str | None = None


class TranscriptionProvider(Protocol):
    def transcribe(self, audio_path: Path) -> TranscriptResult:
        ...


class DiarizationProvider(Protocol):
    def diarize(
        self,
        audio_path: Path,
        num_speakers: int | None = None,
        min_speakers: int | None = None,
        max_speakers: int | None = None,
    ) -> DiarizationResult:
        ...


class TranslationProvider(Protocol):
    async def classify_and_translate(
        self,
        segments: list[TranslationInput],
        glossary: dict[str, str],
    ) -> list[TranslationOutput]:
        ...

    async def shorten(self, text: str, target_duration_ms: int) -> str:
        ...


class TTSProvider(Protocol):
    async def synthesize(self, request: TTSRequest) -> TTSResult:
        ...
