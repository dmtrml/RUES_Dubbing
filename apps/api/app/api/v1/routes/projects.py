from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.job import Job, JobStatus, JobType
from app.models.media_block import MediaBlock, MediaBlockMode
from app.models.segment import Segment
from app.schemas.jobs import JobRead
from app.schemas.projects import ProjectCreate, ProjectOutputs, ProjectRead, UploadResponse
from app.services.errors import AppError
from app.services.jobs import create_job
from app.services.multipart import parse_single_file_multipart
from app.services.project_files import project_root
from app.services.projects import (
    create_project,
    delete_project,
    list_projects,
    require_project,
    upload_source_file,
)

router = APIRouter(prefix="/projects")
DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project_endpoint(
    payload: ProjectCreate,
    db: DbSession,
    settings: AppSettings,
) -> ProjectRead:
    return ProjectRead.model_validate(create_project(db, payload, settings))


@router.get("", response_model=list[ProjectRead])
def list_projects_endpoint(db: DbSession) -> list[ProjectRead]:
    return [ProjectRead.model_validate(project) for project in list_projects(db)]


@router.get("/{project_id}", response_model=ProjectRead)
def get_project_endpoint(project_id: str, db: DbSession) -> ProjectRead:
    return ProjectRead.model_validate(require_project(db, project_id))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project_endpoint(
    project_id: str,
    db: DbSession,
    settings: AppSettings,
) -> Response:
    delete_project(db, settings, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/upload", response_model=UploadResponse)
async def upload_project_source_endpoint(
    project_id: str,
    request: Request,
    db: DbSession,
    settings: AppSettings,
) -> UploadResponse:
    multipart_file = parse_single_file_multipart(
        await request.body(),
        request.headers.get("content-type", ""),
    )
    project, job_id = upload_source_file(
        db,
        settings,
        project_id,
        multipart_file.filename,
        multipart_file.content_type,
        multipart_file.content,
    )
    return UploadResponse(project=ProjectRead.model_validate(project), job_id=job_id)


@router.post("/{project_id}/analyze", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
def analyze_project_endpoint(project_id: str, db: DbSession) -> JobRead:
    project = require_project(db, project_id)
    if project.source_path is None:
        raise AppError("PROJECT_SOURCE_MISSING", "Сначала загрузите видео.")
    job = create_job(db, project.id, JobType.TRANSCRIBE, {"source_path": project.source_path})
    return JobRead.model_validate(job)


@router.post("/{project_id}/diarize", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
def diarize_project_endpoint(project_id: str, db: DbSession) -> JobRead:
    project = require_project(db, project_id)
    job = create_job(db, project.id, JobType.DIARIZE)
    return JobRead.model_validate(job)



@router.post(
    "/{project_id}/translate",
    response_model=JobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def translate_project_endpoint(project_id: str, db: DbSession) -> JobRead:
    project = require_project(db, project_id)
    has_segments = db.scalar(
        select(Segment.id).where(Segment.project_id == project.id).limit(1)
    )
    if has_segments is None:
        raise AppError("SEGMENTS_MISSING", "Сначала выполните разделение проекта на реплики.")

    has_es_block = db.scalar(
        select(MediaBlock.id)
        .where(
            MediaBlock.project_id == project.id,
            MediaBlock.mode == MediaBlockMode.ES_DUB.value,
        )
        .limit(1)
    )
    if has_es_block is None:
        raise AppError("ES_BLOCKS_MISSING", "В проекте нет блоков ES_DUB для перевода.")

    active_job = db.scalar(
        select(Job)
        .where(
            Job.project_id == project.id,
            Job.type == JobType.TRANSLATE.value,
            Job.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
        )
        .limit(1)
    )
    if active_job is not None:
        raise AppError("TRANSLATION_ALREADY_RUNNING", "Перевод проекта уже запущен.")

    job = create_job(db, project.id, JobType.TRANSLATE)
    return JobRead.model_validate(job)


@router.post(
    "/{project_id}/generate-tts",
    response_model=JobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def generate_tts_endpoint(project_id: str, db: DbSession) -> JobRead:
    project = require_project(db, project_id)
    job = create_job(db, project.id, JobType.GENERATE_TTS)
    return JobRead.model_validate(job)


@router.post("/{project_id}/render", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
def render_project_endpoint(project_id: str, db: DbSession) -> JobRead:
    project = require_project(db, project_id)
    job = create_job(db, project.id, JobType.RENDER_OUTPUTS)
    return JobRead.model_validate(job)


@router.get("/{project_id}/outputs", response_model=ProjectOutputs)
def project_outputs_endpoint(
    project_id: str,
    db: DbSession,
    settings: AppSettings,
) -> ProjectOutputs:
    project = require_project(db, project_id)
    output_dir = project_root(settings, project.id) / "output"
    files = sorted(path.name for path in output_dir.glob("*") if path.is_file())
    return ProjectOutputs(project_id=project.id, files=files)
