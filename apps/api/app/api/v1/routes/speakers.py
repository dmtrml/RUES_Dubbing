from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.speaker import Speaker
from app.schemas.speakers import SpeakerRead, SpeakerUpdate
from app.services.projects import require_project

router = APIRouter(prefix="/projects/{project_id}/speakers")
DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[SpeakerRead])
def list_speakers_endpoint(project_id: str, db: DbSession) -> list[SpeakerRead]:
    project = require_project(db, project_id)
    stmt = (
        select(Speaker)
        .where(Speaker.project_id == project.id)
        .order_by(Speaker.sort_order.asc(), Speaker.label.asc())
    )
    speakers = db.scalars(stmt).all()
    return [SpeakerRead.model_validate(s) for s in speakers]


@router.put("", response_model=list[SpeakerRead])
def update_speakers_endpoint(
    project_id: str,
    payload: list[SpeakerUpdate],
    db: DbSession,
) -> list[SpeakerRead]:
    project = require_project(db, project_id)
    for update in payload:
        speaker = db.get(Speaker, update.id)
        if speaker and speaker.project_id == project.id:
            speaker.display_name = update.display_name
    db.commit()

    stmt = (
        select(Speaker)
        .where(Speaker.project_id == project.id)
        .order_by(Speaker.sort_order.asc(), Speaker.label.asc())
    )
    speakers = db.scalars(stmt).all()
    return [SpeakerRead.model_validate(s) for s in speakers]
