from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.glossary import GlossaryTerm
from app.schemas.glossary import GlossaryTermWrite
from app.services.errors import AppError


def list_glossary_terms(db: Session, project_id: str) -> list[GlossaryTerm]:
    return list(
        db.scalars(
            select(GlossaryTerm)
            .where(GlossaryTerm.project_id == project_id)
            .order_by(GlossaryTerm.source_term.asc())
        ).all()
    )


def replace_glossary_terms(
    db: Session,
    project_id: str,
    terms: list[GlossaryTermWrite],
) -> list[GlossaryTerm]:
    normalized: list[tuple[str, str]] = []
    seen: set[str] = set()
    for term in terms:
        source = " ".join(term.source_term.split())
        target = " ".join(term.target_term.split())
        key = source.casefold()
        if not source or not target:
            continue
        if key in seen:
            raise AppError("GLOSSARY_DUPLICATE", f"Термин «{source}» указан несколько раз.")
        seen.add(key)
        normalized.append((source, target))

    db.execute(delete(GlossaryTerm).where(GlossaryTerm.project_id == project_id))
    db.add_all(
        [
            GlossaryTerm(project_id=project_id, source_term=source, target_term=target)
            for source, target in normalized
        ]
    )
    db.commit()
    return list_glossary_terms(db, project_id)


def glossary_as_dict(db: Session, project_id: str) -> dict[str, str]:
    return {
        term.source_term: term.target_term
        for term in list_glossary_terms(db, project_id)
    }
