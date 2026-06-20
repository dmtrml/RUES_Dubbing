from __future__ import annotations

import json
import subprocess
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
from app.models import Job, JobStatus, JobType, Project, ProjectStatus
from app.providers.contracts import TranscriptResult, TranscriptSegment, TranscriptWord
from app.services.jobs import run_job
from app.services.media import AudioExtractionResult, extract_audio_files
from app.services.transcription import transcribe_project_audio


@pytest.fixture()
def client(tmp_path: Path) -> Generator[tuple[TestClient, sessionmaker[Session], Settings]]:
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


def test_analyze_creates_transcribe_job(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, _ = client
    project_id = test_client.post("/api/v1/projects", json={"name": "Analyze"}).json()["id"]
    test_client.post(
        f"/api/v1/projects/{project_id}/upload",
        files={"file": ("sample.mp4", b"fake-video", "video/mp4")},
    )

    response = test_client.post(f"/api/v1/projects/{project_id}/analyze")

    assert response.status_code == 202
    assert response.json()["type"] == JobType.TRANSCRIBE.value
    with session_factory() as db:
        jobs = db.scalars(select(Job).where(Job.project_id == project_id)).all()
        assert [job.type for job in jobs] == [JobType.PROBE.value, JobType.TRANSCRIBE.value]


def test_extract_audio_files_invokes_ffmpeg(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[list[str]] = []

    def fake_run(
        command: list[str],
        check: bool,
        capture_output: bool,
        text: bool,
        timeout: int,
    ) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("app.services.media.subprocess.run", fake_run)

    result = extract_audio_files(tmp_path / "source.mp4", tmp_path / "working", Settings())

    assert result.asr_audio_path.name == "asr.wav"
    assert result.original_audio_path.name == "original_audio.wav"
    assert commands[0][-7:] == [
        "-acodec",
        "pcm_s16le",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(result.asr_audio_path),
    ]
    assert commands[1][-7:] == [
        "-acodec",
        "pcm_s16le",
        "-ac",
        "2",
        "-ar",
        "48000",
        str(result.original_audio_path),
    ]


def test_transcribe_project_audio_writes_raw_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    working_dir = tmp_path / "working"

    def fake_extract_audio_files(
        source_path: Path,
        next_working_dir: Path,
        settings: Settings,
    ) -> AudioExtractionResult:
        return AudioExtractionResult(
            asr_audio_path=next_working_dir / "asr.wav",
            original_audio_path=next_working_dir / "original_audio.wav",
        )

    monkeypatch.setattr(
        "app.services.transcription.extract_audio_files",
        fake_extract_audio_files,
    )

    result = transcribe_project_audio(tmp_path / "source.mp4", working_dir, Settings())

    assert result.provider == "mock"
    words = json.loads((working_dir / "words.json").read_text(encoding="utf-8"))
    segments = json.loads((working_dir / "raw_segments.json").read_text(encoding="utf-8"))
    transcript = json.loads((working_dir / "transcript.json").read_text(encoding="utf-8"))
    assert len(words) == 3
    assert len(segments) == 1
    assert transcript["provider"] == "mock"
    assert transcript["asr_audio_path"] == "asr.wav"
    assert transcript["words_path"] == "words.json"
    assert transcript["raw_segments_path"] == "raw_segments.json"
    assert transcript["segments_count"] == 1


def test_transcribe_job_updates_project(
    client: tuple[TestClient, sessionmaker[Session], Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_client, session_factory, settings = client
    project_id = test_client.post("/api/v1/projects", json={"name": "Transcribe"}).json()["id"]
    test_client.post(
        f"/api/v1/projects/{project_id}/upload",
        files={"file": ("sample.mp4", b"fake-video", "video/mp4")},
    )
    job_id = test_client.post(f"/api/v1/projects/{project_id}/analyze").json()["id"]

    def fake_transcribe_project_audio(
        source_path: Path,
        working_dir: Path,
        settings: Settings,
    ) -> TranscriptResult:
        words = [TranscriptWord(start_ms=0, end_ms=500, text="hola", probability=0.9)]
        return TranscriptResult(
            text="hola",
            language="es",
            provider="mock",
            model="mock",
            duration_ms=500,
            words=words,
            segments=[
                TranscriptSegment(
                    index=0,
                    start_ms=0,
                    end_ms=500,
                    text="hola",
                    language="es",
                    words=words,
                )
            ],
        )

    monkeypatch.setattr("app.services.jobs.transcribe_project_audio", fake_transcribe_project_audio)

    with session_factory() as db:
        job = db.get(Job, job_id)
        assert job is not None
        run_job(db, settings, job)

    with session_factory() as db:
        project = db.get(Project, project_id)
        job = db.get(Job, job_id)
        assert project is not None
        assert job is not None
        assert project.status == ProjectStatus.READY_FOR_REVIEW.value
        assert job.status == JobStatus.SUCCEEDED.value
        assert job.progress == 100
        assert job.result_json is not None
        assert json.loads(job.result_json)["segments_count"] == 1
