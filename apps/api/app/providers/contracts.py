from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class TranscriptResult:
    text: str
    language: str


@dataclass(frozen=True)
class DiarizationResult:
    speakers: list[str]


@dataclass(frozen=True)
class TranslationInput:
    segment_id: str
    source_text: str


@dataclass(frozen=True)
class TranslationOutput:
    segment_id: str
    language: str
    translation: str | None
    needs_review: bool
    flags: list[str]


@dataclass(frozen=True)
class TTSRequest:
    segment_id: str
    text: str
    voice_id: str


@dataclass(frozen=True)
class TTSResult:
    audio_path: Path
    duration_ms: int
    cached: bool


class TranscriptionProvider(Protocol):
    def transcribe(self, audio_path: Path) -> TranscriptResult:
        ...


class DiarizationProvider(Protocol):
    def diarize(self, audio_path: Path) -> DiarizationResult:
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

