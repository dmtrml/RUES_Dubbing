from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.segment import Segment
from app.schemas.segments import SegmentRead, SegmentUpdate
from app.services.project_files import ensure_inside_data_dir, project_root
from app.services.projects import require_project

router = APIRouter(prefix="/projects/{project_id}/segments")
DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.get("", response_model=list[SegmentRead])
def list_segments_endpoint(project_id: str, db: DbSession) -> list[SegmentRead]:
    project = require_project(db, project_id)
    stmt = select(Segment).where(Segment.project_id == project.id).order_by(Segment.index.asc())
    segments = db.scalars(stmt).all()
    return [SegmentRead.model_validate(s) for s in segments]


@router.put("", response_model=list[SegmentRead])
def update_segments_endpoint(
    project_id: str,
    payload: list[SegmentUpdate],
    db: DbSession,
    settings: AppSettings,
) -> list[SegmentRead]:
    project = require_project(db, project_id)
    for update in payload:
        segment = db.get(Segment, update.id)
        if segment and segment.project_id == project.id:
            if update.speaker_id is not None:
                # support setting speaker to None/null
                segment.speaker_id = update.speaker_id if update.speaker_id != "" else None
            if update.skip_tts is not None:
                segment.skip_tts = update.skip_tts
            if update.approved is not None:
                segment.approved = update.approved
            if update.audio_action is not None:
                segment.audio_action = update.audio_action
            if update.review_required is not None:
                segment.review_required = update.review_required
            if update.source_text is not None:
                segment.source_text = update.source_text
    db.commit()

    stmt = select(Segment).where(Segment.project_id == project.id).order_by(Segment.index.asc())
    segments = db.scalars(stmt).all()

    working_dir = ensure_inside_data_dir(settings, project_root(settings, project.id) / "working")
    segments_payload = []
    for seg in segments:
        segments_payload.append({
            "id": seg.id,
            "index": seg.index,
            "start_ms": seg.start_ms,
            "end_ms": seg.end_ms,
            "speaker_id": seg.speaker_id,
            "detected_language": seg.detected_language,
            "source_text": seg.source_text,
            "skip_tts": seg.skip_tts,
            "approved": seg.approved,
            "overlap_type": seg.overlap_type,
            "overlap_group_id": seg.overlap_group_id,
            "audio_action": seg.audio_action,
            "review_required": seg.review_required,
            "words": json.loads(seg.words_json) if seg.words_json else [],
        })

    segments_json_path = working_dir / "segments.json"
    segments_json_path.parent.mkdir(parents=True, exist_ok=True)
    segments_json_path.write_text(
        json.dumps(segments_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return [SegmentRead.model_validate(s) for s in segments]
