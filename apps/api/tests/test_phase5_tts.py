from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.media_block import MediaBlockMode
from app.models.project import Project
from app.models.segment import Segment
from app.models.speaker import Speaker
from app.models.tts_asset import TTSAsset, TTSAssetStatus
from app.models.voice_profile import VoiceProfile, VoiceProvider
from app.providers.contracts import TTSRequest
from app.providers.mocks import MockTTSProvider
from app.services.audio_duration import measure_wav_duration_ms, raw_fit_ratio
from app.services.tts import TTSBlocker, evaluate_tts_eligibility, resolve_voice_profile_id
from app.services.tts_cache import build_tts_cache_key, tts_text_hash


def test_phase5_models_persist_voice_mapping_and_asset_history(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'phase5.db'}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    session_factory = sessionmaker(bind=engine)
    Base.metadata.create_all(engine)

    with session_factory() as db:
        project = Project(name="Phase 5 project")
        voice = VoiceProfile(
            provider=VoiceProvider.MOCK.value,
            display_name="Mock narrator",
        )
        db.add_all([project, voice])
        db.flush()
        speaker = Speaker(
            project_id=project.id,
            label="SPEAKER_00",
            display_name="Интервьюируемый",
            voice_profile_id=voice.id,
        )
        db.add(speaker)
        db.flush()
        segment = Segment(
            project_id=project.id,
            index=0,
            start_ms=0,
            end_ms=2000,
            speaker_id=speaker.id,
            detected_language="es",
            source_text="Hola",
            translated_text="Здравствуйте",
            approved=True,
        )
        db.add(segment)
        db.flush()
        asset = TTSAsset(
            segment_id=segment.id,
            voice_profile_id=voice.id,
            generation_number=1,
            provider=VoiceProvider.MOCK.value,
            model_id="mock-tts-v1",
            cache_key="a" * 64,
            text_hash="b" * 64,
            status=TTSAssetStatus.READY.value,
        )
        db.add(asset)
        db.flush()
        segment.active_tts_asset_id = asset.id
        db.commit()

        stored_segment = db.get(Segment, segment.id)
        stored_asset = db.get(TTSAsset, asset.id)
        assert stored_segment is not None
        assert stored_segment.active_tts_asset_id == asset.id
        assert stored_asset is not None
        assert stored_asset.generation_number == 1


def test_voice_resolution_prefers_segment_override() -> None:
    speaker = Speaker(
        id="speaker-1",
        project_id="project-1",
        label="SPEAKER_00",
        display_name="Speaker",
        voice_profile_id="speaker-voice",
    )
    segment = Segment(
        id="segment-1",
        project_id="project-1",
        index=0,
        start_ms=0,
        end_ms=1000,
        source_text="Hola",
        voice_profile_id="segment-voice",
    )
    assert resolve_voice_profile_id(segment, speaker) == "segment-voice"
    segment.voice_profile_id = None
    assert resolve_voice_profile_id(segment, speaker) == "speaker-voice"


def test_tts_eligibility_requires_approved_es_dub_and_valid_voice() -> None:
    voice = VoiceProfile(
        id="voice-1",
        provider=VoiceProvider.MOCK.value,
        display_name="Mock voice",
    )
    speaker = Speaker(
        id="speaker-1",
        project_id="project-1",
        label="SPEAKER_00",
        display_name="Speaker",
        voice_profile_id=voice.id,
    )
    segment = Segment(
        id="segment-1",
        project_id="project-1",
        index=0,
        start_ms=0,
        end_ms=1200,
        speaker_id=speaker.id,
        detected_language="es",
        source_text="Hola",
        translated_text="Привет",
        approved=True,
    )

    result = evaluate_tts_eligibility(
        segment=segment,
        block_mode=MediaBlockMode.ES_DUB.value,
        speaker=speaker,
        voice_profile=voice,
    )
    assert result.eligible is True
    assert result.blockers == ()
    assert result.voice_profile_id == voice.id

    segment.approved = False
    segment.detected_language = "mixed"
    segment.review_required = True
    blocked = evaluate_tts_eligibility(
        segment=segment,
        block_mode=MediaBlockMode.REVIEW.value,
        speaker=speaker,
        voice_profile=voice,
    )
    assert blocked.eligible is False
    assert blocked.blockers == (
        TTSBlocker.NOT_ES_DUB.value,
        TTSBlocker.LANGUAGE_NOT_ES.value,
        TTSBlocker.TRANSLATION_NOT_APPROVED.value,
        TTSBlocker.REVIEW_REQUIRED.value,
    )


def test_tts_eligibility_validates_provider_specific_voice_fields() -> None:
    voice = VoiceProfile(
        id="voice-1",
        provider=VoiceProvider.ELEVENLABS.value,
        display_name="Incomplete external voice",
    )
    speaker = Speaker(
        id="speaker-1",
        project_id="project-1",
        label="SPEAKER_00",
        display_name="Speaker",
        voice_profile_id=voice.id,
    )
    segment = Segment(
        id="segment-1",
        project_id="project-1",
        index=0,
        start_ms=0,
        end_ms=1000,
        source_text="Hola",
        translated_text="Привет",
        detected_language="es",
        approved=True,
    )
    result = evaluate_tts_eligibility(
        segment=segment,
        block_mode=MediaBlockMode.ES_DUB.value,
        speaker=speaker,
        voice_profile=voice,
    )
    assert result.blockers == (TTSBlocker.VOICE_INVALID.value,)


def test_tts_cache_key_is_stable_and_sensitive() -> None:
    key = build_tts_cache_key(
        provider="mock",
        voice_fingerprint="voice-1",
        model_id="mock-tts-v1",
        text="  Привет   мир ",
        settings={"speed": 1.0, "style": "neutral"},
    )
    assert key == build_tts_cache_key(
        provider="mock",
        voice_fingerprint="voice-1",
        model_id="mock-tts-v1",
        text="Привет мир",
        settings={"style": "neutral", "speed": 1.0},
    )
    assert key != build_tts_cache_key(
        provider="mock",
        voice_fingerprint="voice-2",
        model_id="mock-tts-v1",
        text="Привет мир",
        settings={"speed": 1.0, "style": "neutral"},
    )
    assert key != build_tts_cache_key(
        provider="mock",
        voice_fingerprint="voice-1",
        model_id="mock-tts-v1",
        text="Другой текст",
        settings={"speed": 1.0, "style": "neutral"},
    )
    assert len(tts_text_hash("Привет мир")) == 64


def test_mock_tts_writes_valid_wav_and_duration(tmp_path: Path) -> None:
    output_dir = tmp_path / "tts" / "segment-1" / "generation_0001"
    request = TTSRequest(
        segment_id="segment-1",
        text="Это тестовая реплика для проверки генерации.",
        language_code="ru",
        previous_text=None,
        next_text=None,
        voice_profile_id="voice-1",
        external_voice_id=None,
        reference_audio_path=None,
        reference_text=None,
        model_id="mock-tts-v1",
        settings={},
        output_dir=output_dir,
    )
    result = asyncio.run(MockTTSProvider().synthesize(request))
    duration_ms = measure_wav_duration_ms(result.source_path)

    assert result.provider == "mock"
    assert result.source_path == output_dir / "source.wav"
    assert result.source_path.is_file()
    assert duration_ms > 400
    assert raw_fit_ratio(duration_ms, 0, 2000) == round(duration_ms / 2000, 4)
