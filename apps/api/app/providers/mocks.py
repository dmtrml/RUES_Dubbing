from __future__ import annotations

from pathlib import Path

from app.providers.contracts import (
    DiarizationResult,
    TranscriptResult,
    TranslationInput,
    TranslationOutput,
    TTSRequest,
    TTSResult,
)


class MockTranscriptionProvider:
    def transcribe(self, audio_path: Path) -> TranscriptResult:
        return TranscriptResult(text=f"Mock transcript for {audio_path.name}", language="unknown")


class MockDiarizationProvider:
    def diarize(self, audio_path: Path) -> DiarizationResult:
        return DiarizationResult(speakers=["SPEAKER_00"])


class MockTranslationProvider:
    async def classify_and_translate(
        self,
        segments: list[TranslationInput],
        glossary: dict[str, str],
    ) -> list[TranslationOutput]:
        return [
            TranslationOutput(
                segment_id=segment.segment_id,
                language="unknown",
                translation=None,
                needs_review=True,
                flags=["MOCK_PROVIDER"],
            )
            for segment in segments
        ]

    async def shorten(self, text: str, target_duration_ms: int) -> str:
        return text


class MockTTSProvider:
    async def synthesize(self, request: TTSRequest) -> TTSResult:
        return TTSResult(
            audio_path=Path("mock") / f"{request.segment_id}.wav",
            duration_ms=1000,
            cached=True,
        )
