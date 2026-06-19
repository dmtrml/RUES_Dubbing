from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.job import Job, JobStatus
from app.schemas.jobs import JobRead
from app.services.errors import AppError
from app.services.projects import require_project

router = APIRouter()
DbSession = Annotated[Session, Depends(get_db)]


@router.get("/projects/{project_id}/jobs", response_model=list[JobRead])
def list_project_jobs_endpoint(project_id: str, db: DbSession) -> list[JobRead]:
    require_project(db, project_id)
    jobs = db.scalars(
        select(Job).where(Job.project_id == project_id).order_by(Job.created_at.desc())
    ).all()
    return [JobRead.model_validate(job) for job in jobs]


@router.get("/jobs/{job_id}", response_model=JobRead)
def get_job_endpoint(job_id: str, db: DbSession) -> JobRead:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("JOB_NOT_FOUND", "Задача не найдена.", recoverable=False)
    return JobRead.model_validate(job)


@router.post("/jobs/{job_id}/cancel", response_model=JobRead)
def cancel_job_endpoint(job_id: str, db: DbSession) -> JobRead:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("JOB_NOT_FOUND", "Задача не найдена.", recoverable=False)
    if job.status == JobStatus.QUEUED.value:
        job.status = JobStatus.CANCELLED.value
        job.finished_at = datetime.now(UTC)
    else:
        job.cancel_requested = True
    db.commit()
    db.refresh(job)
    return JobRead.model_validate(job)


@router.post("/jobs/{job_id}/retry", response_model=JobRead)
def retry_job_endpoint(job_id: str, db: DbSession) -> JobRead:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("JOB_NOT_FOUND", "Задача не найдена.", recoverable=False)
    if job.status not in {JobStatus.FAILED.value, JobStatus.CANCELLED.value}:
        raise AppError("JOB_NOT_RETRYABLE", "Повторить можно только failed/cancelled задачу.")
    job.status = JobStatus.QUEUED.value
    job.progress = 0
    job.stage_message = "Ожидает повторного запуска."
    job.error_code = None
    job.error_message = None
    job.started_at = None
    job.finished_at = None
    job.cancel_requested = False
    job.attempt += 1
    db.commit()
    db.refresh(job)
    return JobRead.model_validate(job)
