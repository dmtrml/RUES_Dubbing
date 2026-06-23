from __future__ import annotations

import asyncio
from pathlib import Path

from app.providers.contracts import TranslationInput, TTSRequest
from app.providers.mocks import (
    MockDiarizationProvider,
    MockTranscriptionProvider,
    MockTranslationProvider,
    MockTTSProvider,
)


def test_mock_transcription_provider() -> None:
    provider = MockTranscriptionProvider()
    result = provider.transcribe(Path("sample.wav"))

    assert result.language == "unknown"
    assert result.provider == "mock"
    assert result.words
    assert result.segments
    assert "sample.wav" in result.text


def test_mock_diarization_provider() -> None:
    provider = MockDiarizationProvider()
    result = provider.diarize(Path("sample.wav"))

    assert result.speakers == ["SPEAKER_00"]


def test_mock_translation_provider() -> None:
    provider = MockTranslationProvider()
    result = asyncio.run(
        provider.classify_and_translate(
            [
                TranslationInput(
                    segment_id="seg-1",
                    source_text="hola",
                    previous_text=None,
                    next_text=None,
                    speaker_name="Speaker 1",
                    target_duration_ms=1000,
                    overlap_type="NONE",
                )
            ],
            glossary={},
        )
    )

    assert result[0].segment_id == "seg-1"
    assert result[0].needs_review is False
    assert result[0].translation == "[RU mock] hola"
    assert result[0].compact_translation == "[RU compact] hola"
    assert result[0].flags == ["SHORT_LANGUAGE_SAMPLE", "MOCK_PROVIDER"]


def test_mock_tts_provider(tmp_path: Path) -> None:
    provider = MockTTSProvider()
    result = asyncio.run(
        provider.synthesize(
            TTSRequest(
                segment_id="seg-1",
                text="Тестовая реплика",
                language_code="ru",
                previous_text=None,
                next_text=None,
                voice_profile_id="voice-1",
                external_voice_id=None,
                reference_audio_path=None,
                reference_text=None,
                model_id="mock-tts-v1",
                settings={},
                output_dir=tmp_path / "generation_0001",
            )
        )
    )

    assert result.provider == "mock"
    assert result.model_id == "mock-tts-v1"
    assert result.source_path.is_file()
