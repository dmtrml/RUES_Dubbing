from __future__ import annotations

from pathlib import Path

from app.providers.contracts import (
    DiarizationResult,
    DiarizationSegment,
    TranscriptResult,
    TranscriptSegment,
    TranscriptWord,
    TranslationInput,
    TranslationOutput,
    TTSRequest,
    TTSResult,
)


class MockTranscriptionProvider:
    def __init__(self, model: str = "mock-transcription") -> None:
        self._model = model

    def transcribe(self, audio_path: Path) -> TranscriptResult:
        words = [
            TranscriptWord(start_ms=0, end_ms=450, text="Mock", probability=1.0),
            TranscriptWord(start_ms=450, end_ms=950, text="transcript", probability=1.0),
            TranscriptWord(start_ms=950, end_ms=1250, text=audio_path.name, probability=1.0),
        ]
        text = f"Mock transcript for {audio_path.name}"
        return TranscriptResult(
            text=text,
            language="unknown",
            provider="mock",
            model=self._model,
            duration_ms=1250,
            words=words,
            segments=[
                TranscriptSegment(
                    index=0,
                    start_ms=0,
                    end_ms=1250,
                    text=text,
                    language="unknown",
                    words=words,
                )
            ],
        )


class MockDiarizationProvider:
    def diarize(
        self,
        audio_path: Path,
        num_speakers: int | None = None,
        min_speakers: int | None = None,
        max_speakers: int | None = None,
    ) -> DiarizationResult:
        if (num_speakers and num_speakers >= 2) or (max_speakers and max_speakers >= 2):
            return DiarizationResult(
                segments=[
                    DiarizationSegment(start_ms=0, end_ms=600, speaker_label="SPEAKER_00"),
                    DiarizationSegment(start_ms=600, end_ms=1250, speaker_label="SPEAKER_01"),
                ],
                speakers=["SPEAKER_00", "SPEAKER_01"],
            )
        return DiarizationResult(
            segments=[
                DiarizationSegment(start_ms=0, end_ms=1250, speaker_label="SPEAKER_00"),
            ],
            speakers=["SPEAKER_00"],
        )


class MockTranslationProvider:
    async def classify_and_translate(
        self,
        segments: list[TranslationInput],
        glossary: dict[str, str],
    ) -> list[TranslationOutput]:
        from app.services.language_detection import detect_language

        results: list[TranslationOutput] = []
        for segment in segments:
            detection = detect_language(segment.source_text)
            if detection.language != "es":
                results.append(
                    TranslationOutput(
                        segment_id=segment.segment_id,
                        language=detection.language,
                        language_confidence=detection.confidence,
                        translation=None,
                        compact_translation=None,
                        needs_review=True,
                        flags=list(dict.fromkeys(detection.flags + ["MOCK_PROVIDER"])),
                    )
                )
                continue

            translated_source = segment.source_text
            for source_term, target_term in glossary.items():
                translated_source = translated_source.replace(source_term, target_term)
            translation = f"[RU mock] {translated_source}"
            compact = f"[RU compact] {translated_source}"
            results.append(
                TranslationOutput(
                    segment_id=segment.segment_id,
                    language="es",
                    language_confidence=detection.confidence,
                    translation=translation,
                    compact_translation=compact,
                    needs_review=False,
                    flags=list(dict.fromkeys(detection.flags + ["MOCK_PROVIDER"])),
                )
            )
        return results

    async def shorten(self, text: str, target_duration_ms: int) -> str:
        return text


class MockTTSProvider:
    async def synthesize(self, request: TTSRequest) -> TTSResult:
        return TTSResult(
            audio_path=Path("mock") / f"{request.segment_id}.wav",
            duration_ms=1000,
            cached=True,
        )
