from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.job import Job, JobStatus, JobType
from app.models.project import Project, ProjectStatus
from app.services.errors import AppError
from app.services.media import ProbeResult, probe_video
from app.services.project_files import ensure_inside_data_dir, project_root
from app.services.transcription import transcribe_project_audio


def create_job(
    db: Session,
    project_id: str,
    job_type: JobType,
    payload: dict[str, object] | None = None,
) -> Job:
    job = Job(
        project_id=project_id,
        type=job_type.value,
        payload_json=json.dumps(payload or {}, ensure_ascii=False),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def get_next_queued_job(db: Session) -> Job | None:
    return db.scalars(
        select(Job)
        .where(Job.status == JobStatus.QUEUED.value)
        .order_by(Job.created_at.asc())
        .limit(1)
    ).first()


def run_job(db: Session, settings: Settings, job: Job) -> None:
    now = datetime.now(UTC)
    job.status = JobStatus.RUNNING.value
    job.progress = 5
    job.started_at = now
    job.heartbeat_at = now
    job.stage_message = "Задача запущена."
    db.commit()

    try:
        if job.type == JobType.PROBE.value:
            _run_probe_job(db, settings, job)
        elif job.type == JobType.TRANSCRIBE.value:
            _run_transcribe_job(db, settings, job)
        elif job.type == JobType.DIARIZE.value:
            _run_diarize_job(db, settings, job)
        elif job.type == JobType.TRANSLATE.value:
            _run_translate_job(db, settings, job)
        else:
            raise AppError("JOB_NOT_IMPLEMENTED", f"Тип задачи {job.type} пока не реализован.")
    except AppError as exc:
        project = db.get(Project, job.project_id)
        job.status = JobStatus.FAILED.value
        job.error_code = exc.code
        job.error_message = exc.message
        job.stage_message = exc.message
        job.finished_at = datetime.now(UTC)
        if project is not None:
            project.status = ProjectStatus.FAILED.value
            project.last_error = exc.message
        db.commit()
    except Exception as exc:
        project = db.get(Project, job.project_id)
        job.status = JobStatus.FAILED.value
        job.error_code = "UNEXPECTED_ERROR"
        job.error_message = "Непредвиденная ошибка задачи."
        job.stage_message = "Непредвиденная ошибка задачи."
        job.finished_at = datetime.now(UTC)
        if project is not None:
            project.status = ProjectStatus.FAILED.value
            project.last_error = str(exc)
        db.commit()


def _run_probe_job(db: Session, settings: Settings, job: Job) -> None:
    project = db.get(Project, job.project_id)
    if project is None or project.source_path is None:
        raise AppError("PROJECT_SOURCE_MISSING", "Исходный файл проекта не найден.")

    job.stage_message = "Проверка видео через ffprobe."
    job.progress = 25
    job.heartbeat_at = datetime.now(UTC)
    db.commit()

    source_path = ensure_inside_data_dir(settings, Path(project.source_path))
    result = probe_video(source_path, settings)
    _apply_probe_result(project, result)

    job.status = JobStatus.SUCCEEDED.value
    job.progress = 100
    job.stage_message = "Видео проверено."
    job.result_json = json.dumps(result.__dict__, ensure_ascii=False)
    job.finished_at = datetime.now(UTC)
    project.status = ProjectStatus.UPLOADED.value
    project.last_error = None
    db.commit()


def _run_transcribe_job(db: Session, settings: Settings, job: Job) -> None:
    project = db.get(Project, job.project_id)
    if project is None or project.source_path is None:
        raise AppError("PROJECT_SOURCE_MISSING", "Исходный файл проекта не найден.")

    project.status = ProjectStatus.ANALYZING.value
    job.stage_message = "Извлечение аудио через ffmpeg."
    job.progress = 20
    job.heartbeat_at = datetime.now(UTC)
    db.commit()

    source_path = ensure_inside_data_dir(settings, Path(project.source_path))
    working_dir = ensure_inside_data_dir(settings, project_root(settings, project.id) / "working")
    result = transcribe_project_audio(source_path, working_dir, settings)

    job.status = JobStatus.SUCCEEDED.value
    job.progress = 100
    job.stage_message = "Транскрипция готова."
    job.result_json = json.dumps(
        {
            "provider": result.provider,
            "model": result.model,
            "language": result.language,
            "duration_ms": result.duration_ms,
            "words_count": len(result.words),
            "segments_count": len(result.segments),
            "transcript_path": "working/transcript.json",
            "words_path": "working/words.json",
            "raw_segments_path": "working/raw_segments.json",
            "asr_audio_path": "working/asr.wav",
            "original_audio_path": "working/original_audio.wav",
        },
        ensure_ascii=False,
    )
    job.finished_at = datetime.now(UTC)
    project.status = ProjectStatus.READY_FOR_REVIEW.value
    project.last_error = None
    db.commit()


def _run_translate_job(db: Session, settings: Settings, job: Job) -> None:
    project = db.get(Project, job.project_id)
    if project is None:
        raise AppError("PROJECT_NOT_FOUND", "Проект не найден.")

    from app.services.translation import translate_project

    result = translate_project(db, settings, project, job)
    job.status = JobStatus.SUCCEEDED.value
    job.progress = 100
    job.stage_message = "Перевод завершён. Требуется проверка пользователем."
    job.result_json = json.dumps(
        {
            "provider": result.provider,
            "model": result.model,
            "translated_count": result.translated_count,
            "skipped_non_es_block_count": result.skipped_non_es_block_count,
            "skipped_approved_count": result.skipped_approved_count,
            "review_count": result.review_count,
            "snapshot_warnings": result.snapshot_warnings,
            "translations_path": "working/translations.json",
        },
        ensure_ascii=False,
    )
    job.finished_at = datetime.now(UTC)
    db.commit()


def _apply_probe_result(project: Project, result: ProbeResult) -> None:
    project.duration_ms = result.duration_ms
    project.file_size_bytes = result.size_bytes


def _run_diarize_job(db: Session, settings: Settings, job: Job) -> None:
    project = db.get(Project, job.project_id)
    if project is None:
        raise AppError("PROJECT_NOT_FOUND", "Проект не найден.")

    project.status = ProjectStatus.ANALYZING.value
    job.stage_message = "Подготовка к diarization."
    job.progress = 10
    db.commit()

    from app.services.diarization import diarize_project

    diarize_project(db, settings, project, job)

    job.status = JobStatus.SUCCEEDED.value
    job.progress = 100
    job.stage_message = "Разделение по спикерам завершено."
    job.finished_at = datetime.now(UTC)
    db.commit()
