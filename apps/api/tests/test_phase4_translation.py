from __future__ import annotations

import asyncio
import json
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.glossary import GlossaryTerm
from app.models.job import Job, JobStatus, JobType
from app.models.media_block import MediaBlock, MediaBlockMode
from app.models.project import Project, ProjectStatus
from app.models.segment import Segment
from app.providers.contracts import TranslationInput, TranslationOutput
from app.providers.openai_compatible_translation import OpenAICompatibleTranslationProvider
from app.services.errors import AppError
from app.services.jobs import run_job
from app.services.language_detection import detect_language, merge_language_decisions
from app.services.project_files import project_root
from app.services.translation import _validate_outputs
from app.services.translation_fit import estimated_fit_ratio, fit_review_flags


@pytest.fixture()
def client_setup(tmp_path: Path) -> Generator[tuple[TestClient, sessionmaker[Session], Settings]]:
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    settings = Settings(data_dir=str(tmp_path / "data"), database_url=database_url)
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_db() -> Generator[Session]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    def override_settings() -> Settings:
        return settings

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = override_settings
    try:
        yield TestClient(app), session_factory, settings
    finally:
        app.dependency_overrides.clear()


def test_openai_compatible_provider_parses_strict_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        translation_provider="openai_compatible",
        llm_base_url="https://example.test/v1",
        llm_api_key="secret",
        llm_model="test-model",
    )
    provider = OpenAICompatibleTranslationProvider(settings)

    async def fake_request(messages: list[dict[str, str]]) -> str:
        assert messages[0]["role"] == "system"
        return (
            '{"items":[{"segment_id":"seg-1","language":"es",'
            '"language_confidence":0.99,"translation":"Перевод",'
            '"compact_translation":"Кратко","needs_review":false,"flags":[]}]}'
        )

    monkeypatch.setattr(provider, "_request", fake_request)
    result = asyncio.run(
        provider.classify_and_translate(
            [
                TranslationInput(
                    segment_id="seg-1",
                    source_text="Empezamos la obra en marzo",
                    previous_text=None,
                    next_text=None,
                    speaker_name="Speaker 1",
                    target_duration_ms=2500,
                    overlap_type="NONE",
                )
            ],
            glossary={},
        )
    )
    assert result[0].translation == "Перевод"
    assert result[0].compact_translation == "Кратко"


def test_openai_compatible_provider_retries_malformed_json_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        translation_provider="openai_compatible",
        llm_base_url="https://example.test/v1",
        llm_api_key="secret",
        llm_model="test-model",
    )
    provider = OpenAICompatibleTranslationProvider(settings)
    responses = iter(
        [
            "not-json",
            (
                '{"items":[{"segment_id":"seg-1","language":"es",'
                '"language_confidence":0.95,"translation":"Перевод после retry",'
                '"compact_translation":null,"needs_review":false,"flags":[]}]}'
            ),
        ]
    )
    calls = 0

    async def fake_request(messages: list[dict[str, str]]) -> str:
        nonlocal calls
        calls += 1
        if calls == 2:
            assert "не прошёл проверку JSON" in messages[-1]["content"]
        return next(responses)

    monkeypatch.setattr(provider, "_request", fake_request)
    result = asyncio.run(
        provider.classify_and_translate(
            [
                TranslationInput(
                    segment_id="seg-1",
                    source_text="Empezamos la obra en marzo",
                    previous_text=None,
                    next_text=None,
                    speaker_name=None,
                    target_duration_ms=2500,
                    overlap_type="NONE",
                )
            ],
            glossary={},
        )
    )
    assert calls == 2
    assert result[0].translation == "Перевод после retry"


def test_translation_output_validation_rejects_duplicate_and_unknown_ids() -> None:
    batch = [
        Segment(
            id="seg-1",
            project_id="project-1",
            index=0,
            start_ms=0,
            end_ms=1000,
            source_text="Uno",
        ),
        Segment(
            id="seg-2",
            project_id="project-1",
            index=1,
            start_ms=1000,
            end_ms=2000,
            source_text="Dos",
        ),
    ]
    duplicate = TranslationOutput(
        segment_id="seg-1",
        language="es",
        language_confidence=1.0,
        translation="Один",
        compact_translation=None,
        needs_review=False,
        flags=[],
    )
    with pytest.raises(AppError, match="дубли"):
        _validate_outputs(batch, [duplicate, duplicate])

    unknown = TranslationOutput(
        segment_id="unknown",
        language="es",
        language_confidence=1.0,
        translation="Неизвестный",
        compact_translation=None,
        needs_review=False,
        flags=[],
    )
    with pytest.raises(AppError, match="не совпадает"):
        _validate_outputs(batch, [duplicate, unknown])


def test_language_detection_and_estimated_fit() -> None:
    assert detect_language("Мы начали работы в марте").language == "ru"
    assert detect_language("Empezamos la obra en marzo").language == "es"
    mixed = detect_language("Мы начали obra в марте")
    assert mixed.language == "mixed"
    assert "MIXED_LANGUAGE" in mixed.flags
    unknown = detect_language("123 !!!")
    assert unknown.language == "unknown"

    conflict = merge_language_decisions(
        detect_language("Empezamos la obra en marzo"),
        provider_language="ru",
        provider_confidence=0.9,
        provider_flags=[],
    )
    assert conflict.language == "unknown"
    assert "LANGUAGE_CONFLICT" in conflict.flags

    ratio = estimated_fit_ratio("Это достаточно длинный тестовый перевод", 1000)
    assert ratio is not None and ratio > 1.35
    assert fit_review_flags(ratio) == ["TRANSLATION_TOO_LONG"]


def test_glossary_replace_api(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, session_factory, _ = client_setup
    with session_factory() as db:
        project = Project(name="Glossary project")
        db.add(project)
        db.commit()
        db.refresh(project)
        project_id = project.id

    response = client.put(
        f"/api/v1/projects/{project_id}/glossary",
        json={
            "terms": [
                {"source_term": "hormigón", "target_term": "бетон"},
                {"source_term": "losa", "target_term": "перекрытие"},
            ]
        },
    )
    assert response.status_code == 200
    assert len(response.json()["terms"]) == 2

    response = client.get(f"/api/v1/projects/{project_id}/glossary")
    assert response.status_code == 200
    assert response.json()["terms"][0]["source_term"] == "hormigón"


def test_translation_job_only_translates_unapproved_es_segments(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    _, session_factory, settings = client_setup
    settings.translation_provider = "mock"

    with session_factory() as db:
        project = Project(
            name="Translation project",
            status=ProjectStatus.READY_FOR_REVIEW.value,
            duration_ms=12000,
        )
        db.add(project)
        db.commit()
        db.refresh(project)

        es_block = MediaBlock(
            project_id=project.id,
            index=0,
            start_ms=0,
            end_ms=6000,
            mode=MediaBlockMode.ES_DUB.value,
            detected_language="es",
        )
        ru_block = MediaBlock(
            project_id=project.id,
            index=1,
            start_ms=6000,
            end_ms=9000,
            mode=MediaBlockMode.RU_ORIGINAL.value,
            detected_language="ru",
        )
        review_block = MediaBlock(
            project_id=project.id,
            index=2,
            start_ms=9000,
            end_ms=12000,
            mode=MediaBlockMode.REVIEW.value,
            detected_language="unknown",
        )
        db.add_all([es_block, ru_block, review_block])
        db.commit()

        es_segment = Segment(
            project_id=project.id,
            block_id=es_block.id,
            index=0,
            start_ms=0,
            end_ms=3000,
            detected_language="es",
            source_text="Empezamos la obra con hormigón en marzo",
            audio_action="DUCK_AND_DUB",
        )
        approved_segment = Segment(
            project_id=project.id,
            block_id=es_block.id,
            index=1,
            start_ms=3000,
            end_ms=6000,
            detected_language="es",
            source_text="Este texto ya fue revisado por una persona",
            translated_text="Проверенный перевод",
            compact_translation="Проверено",
            approved=True,
            audio_action="DUCK_AND_DUB",
        )
        ru_segment = Segment(
            project_id=project.id,
            block_id=ru_block.id,
            index=2,
            start_ms=6000,
            end_ms=9000,
            detected_language="ru",
            source_text="Этот русский текст остаётся оригинальным",
            skip_tts=True,
            audio_action="KEEP_ORIGINAL",
        )
        review_segment = Segment(
            project_id=project.id,
            block_id=review_block.id,
            index=3,
            start_ms=9000,
            end_ms=12000,
            detected_language="unknown",
            source_text="Неоднозначная реплика",
            skip_tts=True,
            review_required=True,
            audio_action="KEEP_ORIGINAL",
        )
        db.add_all([es_segment, approved_segment, ru_segment, review_segment])
        db.add(
            GlossaryTerm(
                project_id=project.id,
                source_term="hormigón",
                target_term="бетон",
            )
        )
        job = Job(project_id=project.id, type=JobType.TRANSLATE.value)
        db.add(job)
        db.commit()
        job_id = job.id
        project_id = project.id
        es_segment_id = es_segment.id
        approved_segment_id = approved_segment.id
        ru_segment_id = ru_segment.id
        review_segment_id = review_segment.id

        run_job(db, settings, job)

    with session_factory() as db:
        completed_job = db.get(Job, job_id)
        assert completed_job is not None
        assert completed_job.status == JobStatus.SUCCEEDED.value

        saved_project = db.get(Project, project_id)
        assert saved_project is not None
        assert saved_project.status == ProjectStatus.READY_FOR_REVIEW.value

        translated = db.get(Segment, es_segment_id)
        assert translated is not None
        assert translated.translated_text is not None
        assert "бетон" in translated.translated_text
        assert translated.compact_translation is not None
        assert translated.estimated_fit_ratio is not None
        assert translated.approved is False

        approved = db.get(Segment, approved_segment_id)
        assert approved is not None
        assert approved.translated_text == "Проверенный перевод"
        assert approved.compact_translation == "Проверено"
        assert approved.approved is True

        ru = db.get(Segment, ru_segment_id)
        assert ru is not None
        assert ru.translated_text is None
        assert ru.audio_action == "KEEP_ORIGINAL"
        assert ru.skip_tts is True

        review = db.get(Segment, review_segment_id)
        assert review is not None
        assert review.translated_text is None
        assert review.review_required is True

        working_dir = project_root(settings, project_id) / "working"
        segments_snapshot = json.loads(
            (working_dir / "segments.json").read_text(encoding="utf-8")
        )
        translations_snapshot = json.loads(
            (working_dir / "translations.json").read_text(encoding="utf-8")
        )
        segments_by_id = {item["id"]: item for item in segments_snapshot}
        translations_by_id = {
            item["id"]: item for item in translations_snapshot["segments"]
        }
        assert segments_by_id[es_segment_id]["translated_text"] == translated.translated_text
        assert segments_by_id[ru_segment_id]["translated_text"] is None
        assert translations_by_id[approved_segment_id]["translated_text"] == "Проверенный перевод"
        assert ru_segment_id not in translations_by_id

        second_job = Job(project_id=project_id, type=JobType.TRANSLATE.value)
        db.add(second_job)
        db.commit()
        run_job(db, settings, second_job)
        db.refresh(approved)
        assert approved.translated_text == "Проверенный перевод"
        assert approved.approved is True


def test_translation_endpoint_and_manual_edit_reset_approval(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, session_factory, _ = client_setup
    with session_factory() as db:
        project = Project(name="Translation API project", duration_ms=3000)
        db.add(project)
        db.commit()
        db.refresh(project)
        block = MediaBlock(
            project_id=project.id,
            index=0,
            start_ms=0,
            end_ms=3000,
            mode=MediaBlockMode.ES_DUB.value,
            detected_language="es",
        )
        db.add(block)
        db.commit()
        segment = Segment(
            project_id=project.id,
            block_id=block.id,
            index=0,
            start_ms=0,
            end_ms=3000,
            detected_language="es",
            source_text="Empezamos la obra durante el mes de marzo",
            translated_text="Мы начали работы в марте",
            approved=True,
            audio_action="DUCK_AND_DUB",
        )
        db.add(segment)
        db.commit()
        db.refresh(segment)
        project_id = project.id
        segment_id = segment.id

    response = client.post(f"/api/v1/projects/{project_id}/translate")
    assert response.status_code == 202
    assert response.json()["type"] == "TRANSLATE"

    response = client.put(
        f"/api/v1/projects/{project_id}/segments",
        json=[{"id": segment_id, "translated_text": "Новый ручной перевод"}],
    )
    assert response.status_code == 200
    item = response.json()[0]
    assert item["translated_text"] == "Новый ручной перевод"
    assert item["approved"] is False

    response = client.put(
        f"/api/v1/projects/{project_id}/segments",
        json=[{"id": segment_id, "approved": True}],
    )
    assert response.status_code == 200
    assert response.json()[0]["approved"] is True


def test_segment_bulk_update_rejects_duplicate_and_unknown_ids_atomically(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    client, session_factory, _ = client_setup
    with session_factory() as db:
        project = Project(name="Bulk update project")
        other_project = Project(name="Other project")
        db.add_all([project, other_project])
        db.commit()
        db.refresh(project)
        db.refresh(other_project)

        segment = Segment(
            project_id=project.id,
            index=0,
            start_ms=0,
            end_ms=1000,
            detected_language="es",
            source_text="Texto original",
            translated_text="Исходный перевод",
        )
        other_segment = Segment(
            project_id=other_project.id,
            index=0,
            start_ms=0,
            end_ms=1000,
            detected_language="es",
            source_text="Otro texto",
        )
        db.add_all([segment, other_segment])
        db.commit()
        db.refresh(segment)
        db.refresh(other_segment)
        project_id = project.id
        segment_id = segment.id
        other_segment_id = other_segment.id

    duplicate_response = client.put(
        f"/api/v1/projects/{project_id}/segments",
        json=[
            {"id": segment_id, "translated_text": "Первое изменение"},
            {"id": segment_id, "translated_text": "Второе изменение"},
        ],
    )
    assert duplicate_response.status_code == 400
    assert duplicate_response.json()["error"]["code"] == "SEGMENT_UPDATE_DUPLICATE_IDS"

    unknown_response = client.put(
        f"/api/v1/projects/{project_id}/segments",
        json=[
            {"id": segment_id, "translated_text": "Не должно сохраниться"},
            {"id": other_segment_id, "translated_text": "Чужой проект"},
        ],
    )
    assert unknown_response.status_code == 400
    assert unknown_response.json()["error"]["code"] == "SEGMENT_UPDATE_UNKNOWN_IDS"

    with session_factory() as db:
        saved_segment = db.get(Segment, segment_id)
        assert saved_segment is not None
        assert saved_segment.translated_text == "Исходный перевод"
