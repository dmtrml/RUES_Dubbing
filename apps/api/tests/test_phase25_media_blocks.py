from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import MediaBlockMode, Project
from app.services.project_files import ensure_project_layout, project_root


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


def test_media_blocks_table_exists(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    _, session_factory, _ = client
    with session_factory() as db:
        table_names = inspect(db.get_bind()).get_table_names()

    assert "media_blocks" in table_names


def test_suggest_blocks_from_raw_segments(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, settings = client
    project_id = _create_project_with_segments(test_client, session_factory, settings)

    response = test_client.post(f"/api/v1/projects/{project_id}/blocks/suggest")

    assert response.status_code == 200
    blocks = response.json()["blocks"]
    assert [block["mode"] for block in blocks] == [
        MediaBlockMode.RU_ORIGINAL.value,
        MediaBlockMode.ES_DUB.value,
        MediaBlockMode.REVIEW.value,
    ]
    assert blocks[0]["start_ms"] == 0
    assert blocks[-1]["end_ms"] == 10_000


def test_validate_rejects_overlap(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, settings = client
    project_id = _create_project_with_segments(test_client, session_factory, settings)

    response = test_client.post(
        f"/api/v1/projects/{project_id}/blocks/validate",
        json={
            "blocks": [
                _block_payload(0, 0, 5_000, MediaBlockMode.RU_ORIGINAL.value),
                _block_payload(1, 4_000, 7_000, MediaBlockMode.ES_DUB.value),
            ]
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["errors"][0]["code"] == "BLOCKS_OVERLAP"


def test_api_rejects_raw_path_fields(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, settings = client
    project_id = _create_project_with_segments(test_client, session_factory, settings)
    payload = _block_payload(0, 0, 5_000, MediaBlockMode.RU_ORIGINAL.value)
    payload["path"] = "C:/secret/video.mp4"

    response = test_client.post(
        f"/api/v1/projects/{project_id}/blocks/validate",
        json={"blocks": [payload]},
    )

    assert response.status_code == 422


def test_save_creates_block_without_client_id(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, settings = client
    project_id = _create_project_with_segments(test_client, session_factory, settings)
    payload = _block_payload(0, 0, 5_000, MediaBlockMode.REVIEW.value)

    response = test_client.put(
        f"/api/v1/projects/{project_id}/blocks",
        json={"blocks": [payload]},
    )

    assert response.status_code == 200
    block = response.json()["blocks"][0]
    assert block["id"]
    assert block["mode"] == MediaBlockMode.REVIEW.value


def test_locked_blocks_survive_rerun_suggestion(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, session_factory, settings = client
    project_id = _create_project_with_segments(test_client, session_factory, settings)

    first_response = test_client.post(f"/api/v1/projects/{project_id}/blocks/suggest")
    first_blocks = [_write_payload(block) for block in first_response.json()["blocks"]]
    first_blocks[1]["mode"] = MediaBlockMode.REVIEW.value
    first_blocks[1]["manually_locked"] = True

    save_response = test_client.put(
        f"/api/v1/projects/{project_id}/blocks",
        json={"blocks": first_blocks},
    )
    assert save_response.status_code == 200

    second_response = test_client.post(f"/api/v1/projects/{project_id}/blocks/suggest")

    assert second_response.status_code == 200
    locked_blocks = [
        block for block in second_response.json()["blocks"] if block["manually_locked"]
    ]
    assert len(locked_blocks) == 1
    assert locked_blocks[0]["mode"] == MediaBlockMode.REVIEW.value
    assert locked_blocks[0]["start_ms"] == first_blocks[1]["start_ms"]
    assert locked_blocks[0]["end_ms"] == first_blocks[1]["end_ms"]


def test_suggest_requires_transcript(
    client: tuple[TestClient, sessionmaker[Session], Settings],
) -> None:
    test_client, _, _ = client
    project_id = test_client.post("/api/v1/projects", json={"name": "No transcript"}).json()["id"]

    response = test_client.post(f"/api/v1/projects/{project_id}/blocks/suggest")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TRANSCRIPT_MISSING"


def _create_project_with_segments(
    test_client: TestClient,
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> str:
    project_response = test_client.post("/api/v1/projects", json={"name": "Blocks"})
    project_id = cast(str, project_response.json()["id"])
    ensure_project_layout(settings, project_id)
    _write_raw_segments(project_root(settings, project_id) / "working" / "raw_segments.json")
    with session_factory() as db:
        project = db.get(Project, project_id)
        assert project is not None
        project.duration_ms = 10_000
        db.commit()
    return project_id


def _write_raw_segments(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {"index": 0, "start_ms": 0, "end_ms": 2_000, "text": "привет", "language": "ru"},
                {"index": 1, "start_ms": 2_000, "end_ms": 5_000, "text": "hola", "language": "es"},
                {
                    "index": 2,
                    "start_ms": 5_000,
                    "end_ms": 7_500,
                    "text": "unknown",
                    "language": "unknown",
                },
            ]
        ),
        encoding="utf-8",
    )


def _block_payload(index: int, start_ms: int, end_ms: int, mode: str) -> dict[str, object]:
    language = "ru" if mode == MediaBlockMode.RU_ORIGINAL.value else "es"
    return {
        "index": index,
        "start_ms": start_ms,
        "end_ms": end_ms,
        "mode": mode,
        "detected_language": language,
        "confidence": None,
        "manually_locked": False,
        "review_required": False,
    }


def _write_payload(block: dict[str, object]) -> dict[str, object]:
    return {
        "id": block["id"],
        "index": block["index"],
        "start_ms": block["start_ms"],
        "end_ms": block["end_ms"],
        "mode": block["mode"],
        "detected_language": block["detected_language"],
        "confidence": block["confidence"],
        "manually_locked": block["manually_locked"],
        "review_required": block["review_required"],
    }
