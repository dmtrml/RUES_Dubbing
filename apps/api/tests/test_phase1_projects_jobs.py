from __future__ import annotations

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
from app.models import Job, JobStatus, Project, ProjectStatus
from app.services.jobs import run_job
from app.services.media import ProbeResult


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


def test_project_crud(client: tuple[TestClient, sessionmaker[Session], Settings]) -> None:
    test_client, _, _ = client

    create_response = test_client.post(
        "/api/v1/projects",
        json={"name": "Тест", "expected_speakers_min": 1, "expected_speakers_max": 2},
    )
    assert create_response.status_code == 201
    project_id = create_response.json()["id"]

    list_response = test_client.get("/api/v1/projects")
    assert list_response.status_code == 200
    assert [project["id"] for project in list_response.json()] == [project_id]

    delete_response = test_client.delete(f"/api/v1/projects/{project_id}")
    assert delete_response.status_code == 204
    assert test_client.get("/api/v1/projects").json() == []


def test_upload_creates_probe_job(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, settings = client
    project_id = test_client.post("/api/v1/projects", json={"name": "Upload"}).json()["id"]

    response = test_client.post(
        f"/api/v1/projects/{project_id}/upload",
        files={"file": ("sample.mp4", b"fake-video", "video/mp4")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["project"]["status"] == ProjectStatus.ANALYZING.value
    assert body["project"]["source_filename"] == "sample.mp4"
    assert body["job_id"]
    assert (Path(settings.data_dir) / "projects" / project_id / "source" / "original.mp4").exists()

    with session_factory() as db:
        jobs = db.scalars(select(Job).where(Job.project_id == project_id)).all()
        assert len(jobs) == 1
        assert jobs[0].status == JobStatus.QUEUED.value


def test_probe_job_updates_project(
    client: tuple[TestClient, sessionmaker[Session], Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_client, session_factory, settings = client
    project_id = test_client.post("/api/v1/projects", json={"name": "Probe"}).json()["id"]
    job_id = test_client.post(
        f"/api/v1/projects/{project_id}/upload",
        files={"file": ("sample.mp4", b"fake-video", "video/mp4")},
    ).json()["job_id"]

    def fake_probe_video(path: Path, settings: Settings) -> ProbeResult:
        return ProbeResult(
            duration_ms=12_000,
            format_name="mov,mp4,m4a,3gp,3g2,mj2",
            size_bytes=10,
            has_video=True,
            has_audio=True,
            audio_streams=1,
            video_streams=1,
        )

    monkeypatch.setattr("app.services.jobs.probe_video", fake_probe_video)

    with session_factory() as db:
        job = db.get(Job, job_id)
        assert job is not None
        run_job(db, settings, job)

    with session_factory() as db:
        project = db.get(Project, project_id)
        job = db.get(Job, job_id)
        assert project is not None
        assert job is not None
        assert project.status == ProjectStatus.UPLOADED.value
        assert project.duration_ms == 12_000
        assert job.status == JobStatus.SUCCEEDED.value
        assert job.progress == 100
