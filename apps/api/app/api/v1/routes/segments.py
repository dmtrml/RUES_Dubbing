from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.segment import Segment
from app.schemas.segments import SegmentRead, SegmentUpdate
from app.services.errors import AppError
from app.services.projects import require_project
from app.services.segment_files import write_segments_snapshot
from app.services.translation_fit import estimated_fit_ratio

router = APIRouter(prefix="/projects/{project_id}/segments")
DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.get("", response_model=list[SegmentRead])
def list_segments_endpoint(project_id: str, db: DbSession) -> list[SegmentRead]:
    project = require_project(db, project_id)
    segments = _list_segments(db, project.id)
    return [SegmentRead.model_validate(segment) for segment in segments]


@router.put("", response_model=list[SegmentRead])
def update_segments_endpoint(
    project_id: str,
    payload: list[SegmentUpdate],
    db: DbSession,
    settings: AppSettings,
) -> list[SegmentRead]:
    project = require_project(db, project_id)
    payload_ids = [update.id for update in payload]
    if len(payload_ids) != len(set(payload_ids)):
        raise AppError(
            "SEGMENT_UPDATE_DUPLICATE_IDS",
            "Список изменений содержит повторяющиеся segment.id.",
        )

    segments_by_id = {
        segment.id: segment
        for segment in db.scalars(
            select(Segment).where(
                Segment.project_id == project.id,
                Segment.id.in_(payload_ids),
            )
        ).all()
    }
    unknown_ids = [segment_id for segment_id in payload_ids if segment_id not in segments_by_id]
    if unknown_ids:
        raise AppError(
            "SEGMENT_UPDATE_UNKNOWN_IDS",
            "Не найдены сегменты проекта: " + ", ".join(unknown_ids),
        )

    for update in payload:
        segment = segments_by_id[update.id]
        fields = update.model_fields_set
        if "speaker_id" in fields:
            segment.speaker_id = update.speaker_id or None
        if "skip_tts" in fields and update.skip_tts is not None:
            segment.skip_tts = update.skip_tts
        if "audio_action" in fields and update.audio_action is not None:
            segment.audio_action = update.audio_action
        if "review_required" in fields and update.review_required is not None:
            segment.review_required = update.review_required

        text_changed = False
        if "source_text" in fields and update.source_text is not None:
            normalized = " ".join(update.source_text.split())
            if normalized != segment.source_text:
                segment.source_text = normalized
                text_changed = True
        if "translated_text" in fields:
            translated = update.translated_text.strip() if update.translated_text else None
            if translated != segment.translated_text:
                segment.translated_text = translated
                text_changed = True
        if "compact_translation" in fields:
            compact = update.compact_translation.strip() if update.compact_translation else None
            if compact != segment.compact_translation:
                segment.compact_translation = compact
                text_changed = True
        if "detected_language" in fields and update.detected_language is not None:
            if update.detected_language not in {"ru", "es", "mixed", "unknown"}:
                raise AppError("INVALID_LANGUAGE", "Недопустимый язык сегмента.")
            if update.detected_language != segment.detected_language:
                segment.detected_language = update.detected_language
                segment.language_confidence = None
                text_changed = True

        if text_changed:
            segment.approved = False
            segment.estimated_fit_ratio = estimated_fit_ratio(
                segment.translated_text,
                segment.end_ms - segment.start_ms,
            )

        if "approved" in fields and update.approved is not None:
            if (
                update.approved
                and segment.detected_language == "es"
                and not segment.skip_tts
                and not segment.translated_text
            ):
                raise AppError(
                    "TRANSLATION_REQUIRED",
                    "Испанскую реплику нельзя одобрить без перевода или skip_tts.",
                )
            segment.approved = update.approved

    db.commit()
    write_segments_snapshot(db, settings, project.id)
    return [SegmentRead.model_validate(segment) for segment in _list_segments(db, project.id)]


def _list_segments(db: Session, project_id: str) -> list[Segment]:
    return list(
        db.scalars(
            select(Segment)
            .where(Segment.project_id == project_id)
            .order_by(Segment.index.asc())
        ).all()
    )
