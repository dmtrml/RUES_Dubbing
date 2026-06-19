from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.job import JobType
from app.models.project import Project, ProjectStatus
from app.schemas.projects import ProjectCreate
from app.services.errors import AppError
from app.services.jobs import create_job
from app.services.project_files import ensure_inside_data_dir, ensure_project_layout, project_root

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}
ALLOWED_MIME_PREFIXES = ("video/", "application/octet-stream")


def create_project(db: Session, payload: ProjectCreate, settings: Settings) -> Project:
    project = Project(
        name=payload.name.strip(),
        expected_speakers_min=payload.expected_speakers_min,
        expected_speakers_max=payload.expected_speakers_max,
        ducking_level=settings.default_ducking_level,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    ensure_project_layout(settings, project.id)
    return project


def list_projects(db: Session) -> list[Project]:
    return list(db.scalars(select(Project).order_by(Project.updated_at.desc())).all())


def require_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise AppError("PROJECT_NOT_FOUND", "Проект не найден.", recoverable=False)
    return project


def delete_project(db: Session, settings: Settings, project_id: str) -> None:
    project = require_project(db, project_id)
    root = project_root(settings, project.id)
    db.delete(project)
    db.commit()
    if root.exists():
        resolved_root = ensure_inside_data_dir(settings, root)
        shutil.rmtree(resolved_root)


def upload_source_file(
    db: Session,
    settings: Settings,
    project_id: str,
    filename: str,
    content_type: str,
    content: bytes,
) -> tuple[Project, str]:
    project = require_project(db, project_id)
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise AppError("UNSUPPORTED_MEDIA_TYPE", "Поддерживаются только MP4, MOV, MKV и WEBM.")
    if content_type and not content_type.startswith(ALLOWED_MIME_PREFIXES):
        raise AppError("UNSUPPORTED_MEDIA_TYPE", "Файл должен быть видео.")
    if len(content) > settings.max_upload_bytes:
        raise AppError("UPLOAD_TOO_LARGE", "Файл больше лимита 2 ГБ.")

    root = ensure_project_layout(settings, project.id)
    temp_path = ensure_inside_data_dir(settings, root / "source" / f"uploading{extension}.tmp")
    target_path = ensure_inside_data_dir(settings, root / "source" / f"original{extension}")

    try:
        with temp_path.open("wb") as output:
            output.write(content)
        temp_path.replace(target_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()

    project.source_filename = filename
    project.source_path = str(target_path)
    project.file_size_bytes = len(content)
    project.status = ProjectStatus.ANALYZING.value
    project.last_error = None
    job = create_job(db, project.id, JobType.PROBE, {"source_path": str(target_path)})
    db.add(project)
    db.commit()
    db.refresh(project)
    return project, job.id
