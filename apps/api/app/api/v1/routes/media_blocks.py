from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.media_blocks import (
    BlockValidationResult,
    MediaBlockListRead,
    MediaBlockListWrite,
    MediaBlockRead,
)
from app.services.media_blocks import (
    list_media_blocks,
    replace_media_blocks,
    suggest_media_blocks,
    validate_media_blocks,
)
from app.services.projects import require_project

router = APIRouter(prefix="/projects/{project_id}/blocks")
DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.get("", response_model=MediaBlockListRead)
def list_media_blocks_endpoint(project_id: str, db: DbSession) -> MediaBlockListRead:
    project = require_project(db, project_id)
    blocks = list_media_blocks(db, project.id)
    return MediaBlockListRead(
        project_id=project.id,
        blocks=[MediaBlockRead.model_validate(block) for block in blocks],
    )


@router.post("/suggest", response_model=MediaBlockListRead)
def suggest_media_blocks_endpoint(
    project_id: str,
    db: DbSession,
    settings: AppSettings,
) -> MediaBlockListRead:
    project = require_project(db, project_id)
    blocks = suggest_media_blocks(db, settings, project)
    return MediaBlockListRead(
        project_id=project.id,
        blocks=[MediaBlockRead.model_validate(block) for block in blocks],
    )


@router.put("", response_model=MediaBlockListRead)
def replace_media_blocks_endpoint(
    project_id: str,
    payload: MediaBlockListWrite,
    db: DbSession,
) -> MediaBlockListRead:
    project = require_project(db, project_id)
    blocks = replace_media_blocks(db, project, payload.blocks)
    return MediaBlockListRead(
        project_id=project.id,
        blocks=[MediaBlockRead.model_validate(block) for block in blocks],
    )


@router.post("/validate", response_model=BlockValidationResult)
def validate_media_blocks_endpoint(
    project_id: str,
    payload: MediaBlockListWrite,
    db: DbSession,
) -> BlockValidationResult:
    project = require_project(db, project_id)
    return validate_media_blocks(project, payload.blocks)
