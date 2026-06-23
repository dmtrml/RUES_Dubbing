from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.segment import Segment
from app.services.project_files import ensure_inside_data_dir, project_root


def segment_payload(segment: Segment) -> dict[str, object]:
    return {
        "id": segment.id,
        "project_id": segment.project_id,
        "block_id": segment.block_id,
        "index": segment.index,
        "start_ms": segment.start_ms,
        "end_ms": segment.end_ms,
        "speaker_id": segment.speaker_id,
        "speaker_confidence": segment.speaker_confidence,
        "detected_language": segment.detected_language,
        "language_confidence": segment.language_confidence,
        "source_text": segment.source_text,
        "translated_text": segment.translated_text,
        "compact_translation": segment.compact_translation,
        "estimated_fit_ratio": segment.estimated_fit_ratio,
        "review_flags": segment.review_flags,
        "skip_tts": segment.skip_tts,
        "approved": segment.approved,
        "voice_profile_id": segment.voice_profile_id,
        "active_tts_asset_id": segment.active_tts_asset_id,
        "overlap_type": segment.overlap_type,
        "overlap_group_id": segment.overlap_group_id,
        "audio_action": segment.audio_action,
        "review_required": segment.review_required,
        "translation_provider": segment.translation_provider,
        "translation_model": segment.translation_model,
        "words": segment.words or [],
    }


def write_segments_snapshot(db: Session, settings: Settings, project_id: str) -> str | None:
    segments = list(
        db.scalars(
            select(Segment)
            .where(Segment.project_id == project_id)
            .order_by(Segment.index.asc())
        ).all()
    )
    path = _working_dir(settings, project_id) / "segments.json"
    return _safe_write_json(path, [segment_payload(segment) for segment in segments])


def write_translations_snapshot(
    db: Session,
    settings: Settings,
    project_id: str,
    provider: str,
    model: str,
    glossary: dict[str, str],
) -> str | None:
    segments = list(
        db.scalars(
            select(Segment)
            .where(Segment.project_id == project_id)
            .order_by(Segment.index.asc())
        ).all()
    )
    payload = {
        "provider": provider,
        "model": model,
        "glossary": glossary,
        "segments": [
            segment_payload(segment)
            for segment in segments
            if segment.translated_text is not None or segment.compact_translation is not None
        ],
    }
    return _safe_write_json(_working_dir(settings, project_id) / "translations.json", payload)


def _working_dir(settings: Settings, project_id: str) -> Path:
    return ensure_inside_data_dir(settings, project_root(settings, project_id) / "working")


def _safe_write_json(path: Path, payload: object) -> str | None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        return str(exc)
    return None
