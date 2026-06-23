from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.glossary import GlossaryReplaceRequest, GlossaryResponse, GlossaryTermRead
from app.services.glossary import list_glossary_terms, replace_glossary_terms
from app.services.projects import require_project

router = APIRouter(prefix="/projects/{project_id}/glossary")
DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=GlossaryResponse)
def get_glossary_endpoint(project_id: str, db: DbSession) -> GlossaryResponse:
    project = require_project(db, project_id)
    terms = list_glossary_terms(db, project.id)
    return GlossaryResponse(
        terms=[GlossaryTermRead.model_validate(term) for term in terms]
    )


@router.put("", response_model=GlossaryResponse)
def replace_glossary_endpoint(
    project_id: str,
    payload: GlossaryReplaceRequest,
    db: DbSession,
) -> GlossaryResponse:
    project = require_project(db, project_id)
    terms = replace_glossary_terms(db, project.id, payload.terms)
    return GlossaryResponse(terms=[GlossaryTermRead.model_validate(term) for term in terms])
