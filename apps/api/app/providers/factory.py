from __future__ import annotations

from app.core.config import Settings
from app.providers.contracts import DiarizationProvider, TranscriptionProvider
from app.providers.faster_whisper import FasterWhisperTranscriptionProvider
from app.providers.mocks import MockDiarizationProvider, MockTranscriptionProvider
from app.providers.pyannote import PyannoteDiarizationProvider
from app.services.errors import AppError


def get_transcription_provider(settings: Settings) -> TranscriptionProvider:
    if settings.asr_provider == "mock":
        return MockTranscriptionProvider(model=settings.asr_model)
    if settings.asr_provider == "faster_whisper":
        return FasterWhisperTranscriptionProvider(settings)
    raise AppError(
        "UNKNOWN_ASR_PROVIDER",
        f"Неизвестный ASR provider: {settings.asr_provider}.",
        recoverable=False,
    )


def get_diarization_provider(settings: Settings) -> DiarizationProvider:
    if settings.diarization_provider == "mock":
        return MockDiarizationProvider()
    if settings.diarization_provider == "pyannote":
        return PyannoteDiarizationProvider(settings)
    raise AppError(
        "UNKNOWN_DIARIZATION_PROVIDER",
        f"Неизвестный Diarization provider: {settings.diarization_provider}.",
        recoverable=False,
    )
