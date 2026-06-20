from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.job import Job, JobType
from app.models.media_block import MediaBlock, MediaBlockMode
from app.models.project import Project, ProjectStatus
from app.models.segment import Segment
from app.models.speaker import Speaker
from app.providers.contracts import DiarizationSegment
from app.providers.factory import get_diarization_provider
from app.services.diarization import _detect_overlaps, diarize_project
from app.services.project_files import project_root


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


def test_mock_diarization_provider_factory(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    _, _, settings = client_setup
    settings.diarization_provider = "mock"
    provider = get_diarization_provider(settings)
    result = provider.diarize(Path("dummy.wav"), max_speakers=2)
    assert result.speakers == ["SPEAKER_00", "SPEAKER_01"]
    assert len(result.segments) == 2


def test_detect_overlaps() -> None:
    segs = [
        DiarizationSegment(start_ms=1000, end_ms=3000, speaker_label="SPEAKER_00"),
        DiarizationSegment(start_ms=2000, end_ms=4000, speaker_label="SPEAKER_01"),
        DiarizationSegment(start_ms=5000, end_ms=6000, speaker_label="SPEAKER_00"),
        DiarizationSegment(start_ms=5500, end_ms=7000, speaker_label="SPEAKER_01"),
    ]
    overlaps = _detect_overlaps(segs)
    assert len(overlaps) == 2
    assert overlaps[0]["start_ms"] == 2000
    assert overlaps[0]["end_ms"] == 3000
    assert overlaps[0]["overlap_type"] == "SHORT_BACKCHANNEL"

    assert overlaps[1]["start_ms"] == 5500
    assert overlaps[1]["end_ms"] == 6000
    assert overlaps[1]["overlap_type"] == "SHORT_BACKCHANNEL"


def test_diarize_project_service(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    _, session_factory, settings = client_setup
    with session_factory() as db:
        project = Project(
            name="Test Diarization Project",
            status=ProjectStatus.READY_FOR_REVIEW.value,
            duration_ms=10000,
            expected_speakers_min=1,
            expected_speakers_max=1,
        )
        db.add(project)
        db.commit()
        db.refresh(project)

        p_root = project_root(settings, project.id)
        working_dir = p_root / "working"
        working_dir.mkdir(parents=True, exist_ok=True)

        (working_dir / "asr.wav").write_text("audio content")

        words = [
            {"start_ms": 100, "end_ms": 500, "text": "Hola"},
            {"start_ms": 600, "end_ms": 1100, "text": "mundo"},
            {"start_ms": 5000, "end_ms": 6000, "text": "Привет"},
        ]
        (working_dir / "words.json").write_text(json.dumps(words))
        (working_dir / "raw_segments.json").write_text("[]")

        block_es = MediaBlock(
            project_id=project.id,
            index=0,
            start_ms=0,
            end_ms=4000,
            mode=MediaBlockMode.ES_DUB.value,
            detected_language="es",
        )
        block_ru = MediaBlock(
            project_id=project.id,
            index=1,
            start_ms=4000,
            end_ms=10000,
            mode=MediaBlockMode.RU_ORIGINAL.value,
            detected_language="ru",
        )
        db.add_all([block_es, block_ru])
        db.commit()

        job = Job(project_id=project.id, type=JobType.DIARIZE.value)
        db.add(job)
        db.commit()

        settings.diarization_provider = "mock"
        diarize_project(db, settings, project, job)

        speakers = db.scalars(select(Speaker).where(Speaker.project_id == project.id)).all()
        assert len(speakers) == 1
        assert speakers[0].label == "B0_SPEAKER_00"

        segments = db.scalars(
            select(Segment)
            .where(Segment.project_id == project.id)
            .order_by(Segment.index.asc())
        ).all()
        assert len(segments) == 2
        assert segments[0].detected_language == "es"
        assert segments[0].speaker_id == speakers[0].id
        assert segments[0].audio_action == "DUCK_AND_DUB"

        assert segments[1].detected_language == "ru"
        assert segments[1].speaker_id is None
        assert segments[1].audio_action == "KEEP_ORIGINAL"
        assert segments[1].skip_tts is True


def test_diarize_project_rerun_removes_stale_speakers(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    _, session_factory, settings = client_setup
    with session_factory() as db:
        project = Project(
            name="Rerun Diarization Project",
            status=ProjectStatus.READY_FOR_REVIEW.value,
            duration_ms=4000,
            expected_speakers_min=1,
            expected_speakers_max=2,
        )
        db.add(project)
        db.commit()
        db.refresh(project)

        p_root = project_root(settings, project.id)
        working_dir = p_root / "working"
        working_dir.mkdir(parents=True, exist_ok=True)

        (working_dir / "asr.wav").write_text("audio content")
        words = [
            {"start_ms": 100, "end_ms": 500, "text": "Hola"},
            {"start_ms": 700, "end_ms": 1100, "text": "mundo"},
        ]
        (working_dir / "words.json").write_text(json.dumps(words))
        (working_dir / "raw_segments.json").write_text("[]")

        block_es = MediaBlock(
            project_id=project.id,
            index=0,
            start_ms=0,
            end_ms=4000,
            mode=MediaBlockMode.ES_DUB.value,
            detected_language="es",
        )
        db.add(block_es)
        db.commit()

        settings.diarization_provider = "mock"
        first_job = Job(project_id=project.id, type=JobType.DIARIZE.value)
        db.add(first_job)
        db.commit()
        diarize_project(db, settings, project, first_job)

        speakers = db.scalars(
            select(Speaker)
            .where(Speaker.project_id == project.id)
            .order_by(Speaker.label.asc())
        ).all()
        assert [speaker.label for speaker in speakers] == [
            "B0_SPEAKER_00",
            "B0_SPEAKER_01",
        ]

        speakers[0].display_name = "Manually named speaker"
        stale_speaker = Speaker(
            project_id=project.id,
            label="B99_SPEAKER_00",
            display_name="Stale speaker",
        )
        db.add(stale_speaker)
        project.expected_speakers_max = 1
        second_job = Job(project_id=project.id, type=JobType.DIARIZE.value)
        db.add(second_job)
        db.commit()

        diarize_project(db, settings, project, second_job)

        speakers = db.scalars(
            select(Speaker)
            .where(Speaker.project_id == project.id)
            .order_by(Speaker.label.asc())
        ).all()
        assert [speaker.label for speaker in speakers] == ["B0_SPEAKER_00"]
        assert speakers[0].display_name == "Manually named speaker"
        assert project.status == ProjectStatus.READY_FOR_REVIEW.value


def test_diarization_endpoints(
    client_setup: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, _ = client_setup
    with session_factory() as db:
        project = Project(
            name="API Test Project",
            status=ProjectStatus.READY_FOR_REVIEW.value,
            duration_ms=5000,
        )
        db.add(project)
        db.commit()
        db.refresh(project)

        resp = test_client.post(f"/api/v1/projects/{project.id}/diarize")
        assert resp.status_code == 202
        data = resp.json()
        assert data["type"] == "DIARIZE"

        spk = Speaker(project_id=project.id, label="SPEAKER_00", display_name="Speaker 0")
        db.add(spk)
        db.commit()
        db.refresh(spk)

        seg = Segment(
            project_id=project.id,
            index=0,
            start_ms=0,
            end_ms=1000,
            source_text="hello",
            detected_language="es",
            speaker_id=spk.id,
        )
        db.add(seg)
        db.commit()
        db.refresh(seg)

        # Get Speakers
        resp = test_client.get(f"/api/v1/projects/{project.id}/speakers")
        assert resp.status_code == 200
        speakers_list = resp.json()
        assert len(speakers_list) == 1
        assert speakers_list[0]["display_name"] == "Speaker 0"

        # Put Speakers
        resp = test_client.put(
            f"/api/v1/projects/{project.id}/speakers",
            json=[{"id": spk.id, "display_name": "Alice"}],
        )
        assert resp.status_code == 200
        speakers_list = resp.json()
        assert speakers_list[0]["display_name"] == "Alice"

        # Get Segments
        resp = test_client.get(f"/api/v1/projects/{project.id}/segments")
        assert resp.status_code == 200
        segments_list = resp.json()
        assert len(segments_list) == 1
        assert segments_list[0]["source_text"] == "hello"

        # Put Segments
        resp = test_client.put(
            f"/api/v1/projects/{project.id}/segments",
            json=[
                {
                    "id": seg.id,
                    "skip_tts": True,
                    "approved": True,
                    "source_text": "modified hello",
                }
            ],
        )
        assert resp.status_code == 200
        segments_list = resp.json()
        assert segments_list[0]["source_text"] == "modified hello"
        assert segments_list[0]["skip_tts"] is True
        assert segments_list[0]["approved"] is True
