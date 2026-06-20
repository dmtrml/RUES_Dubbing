from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.media_block import DetectedLanguage, MediaBlock, MediaBlockMode
from app.models.project import Project
from app.schemas.media_blocks import (
    BlockValidationMessage,
    BlockValidationResult,
    MediaBlockWrite,
)
from app.services.errors import AppError
from app.services.project_files import ensure_inside_data_dir, project_root

SHORT_OUTLIER_MS = 3_000


@dataclass(frozen=True)
class SegmentSeed:
    start_ms: int
    end_ms: int
    language: str
    confidence: float | None


@dataclass(frozen=True)
class BlockSeed:
    start_ms: int
    end_ms: int
    mode: str
    detected_language: str
    confidence: float | None
    review_required: bool


VALID_MODES = {item.value for item in MediaBlockMode}
VALID_LANGUAGES = {item.value for item in DetectedLanguage}


def list_media_blocks(db: Session, project_id: str) -> list[MediaBlock]:
    return list(
        db.scalars(
            select(MediaBlock)
            .where(MediaBlock.project_id == project_id)
            .order_by(MediaBlock.index.asc(), MediaBlock.start_ms.asc())
        ).all()
    )


def suggest_media_blocks(db: Session, settings: Settings, project: Project) -> list[MediaBlock]:
    raw_segments_path = ensure_inside_data_dir(
        settings,
        project_root(settings, project.id) / "working" / "raw_segments.json",
    )
    if not raw_segments_path.exists():
        raise AppError("TRANSCRIPT_MISSING", "Сначала выполните транскрипцию проекта.")

    seeds = _seeds_from_raw_segments(raw_segments_path)
    if not seeds:
        raise AppError("TRANSCRIPT_EMPTY", "В транскрипции нет сегментов для разметки блоков.")

    generated = _group_block_seeds(
        _cover_timeline(_smooth_short_outliers(_group_segments(seeds)), project.duration_ms)
    )
    locked_blocks = [block for block in list_media_blocks(db, project.id) if block.manually_locked]
    unlocked_ids = [
        block.id for block in list_media_blocks(db, project.id) if not block.manually_locked
    ]

    for block_id in unlocked_ids:
        db.execute(delete(MediaBlock).where(MediaBlock.id == block_id))

    next_blocks: list[MediaBlock] = locked_blocks[:]
    for seed in _remove_locked_intersections(generated, locked_blocks):
        next_blocks.append(_block_from_seed(project.id, seed, manually_locked=False))

    _normalize_indexes(next_blocks)
    db.add_all(next_blocks)
    db.commit()
    return list_media_blocks(db, project.id)


def replace_media_blocks(
    db: Session,
    project: Project,
    blocks: list[MediaBlockWrite],
) -> list[MediaBlock]:
    validation = validate_media_blocks(project, blocks)
    if validation.errors:
        raise AppError("BLOCK_VALIDATION_FAILED", "Блоки содержат ошибки валидации.")

    db.execute(delete(MediaBlock).where(MediaBlock.project_id == project.id))
    rows: list[MediaBlock] = []
    for index, block in enumerate(sorted(blocks, key=lambda item: (item.start_ms, item.end_ms))):
        row = MediaBlock(
            project_id=project.id,
            index=index,
            start_ms=block.start_ms,
            end_ms=block.end_ms,
            mode=block.mode,
            detected_language=block.detected_language,
            confidence=block.confidence,
            manually_locked=block.manually_locked,
            review_required=block.review_required,
        )
        if block.id:
            row.id = block.id
        rows.append(row)
    db.add_all(rows)
    db.commit()
    return list_media_blocks(db, project.id)


def validate_media_blocks(
    project: Project,
    blocks: list[MediaBlockWrite],
) -> BlockValidationResult:
    errors: list[BlockValidationMessage] = []
    warnings: list[BlockValidationMessage] = []
    sorted_blocks = sorted(enumerate(blocks), key=lambda item: (item[1].start_ms, item[1].end_ms))

    previous_end: int | None = None
    for original_index, block in sorted_blocks:
        if block.mode not in VALID_MODES:
            errors.append(
                BlockValidationMessage(
                    code="INVALID_MODE",
                    message=f"Недопустимый тип блока: {block.mode}.",
                    index=original_index,
                )
            )
        if block.detected_language not in VALID_LANGUAGES:
            errors.append(
                BlockValidationMessage(
                    code="INVALID_LANGUAGE",
                    message=f"Недопустимый язык блока: {block.detected_language}.",
                    index=original_index,
                )
            )
        if block.start_ms >= block.end_ms:
            errors.append(
                BlockValidationMessage(
                    code="INVALID_INTERVAL",
                    message="Начало блока должно быть меньше конца.",
                    index=original_index,
                )
            )
        if project.duration_ms is not None and block.end_ms > project.duration_ms:
            errors.append(
                BlockValidationMessage(
                    code="BLOCK_OUT_OF_RANGE",
                    message="Блок выходит за длительность проекта.",
                    index=original_index,
                )
            )
        if previous_end is not None:
            if block.start_ms < previous_end:
                errors.append(
                    BlockValidationMessage(
                        code="BLOCKS_OVERLAP",
                        message="Блоки не должны перекрываться.",
                        index=original_index,
                    )
                )
            elif block.start_ms > previous_end:
                warnings.append(
                    BlockValidationMessage(
                        code="BLOCKS_HAVE_GAP",
                        message="Между блоками есть разрыв.",
                        index=original_index,
                    )
                )
        previous_end = max(previous_end or 0, block.end_ms)

    return BlockValidationResult(ok=not errors, errors=errors, warnings=warnings)


def _seeds_from_raw_segments(path: Path) -> list[SegmentSeed]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise AppError("INVALID_TRANSCRIPT", "raw_segments.json должен быть списком.")

    seeds: list[SegmentSeed] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        start_ms = int(item.get("start_ms") or 0)
        end_ms = int(item.get("end_ms") or 0)
        if end_ms <= start_ms:
            continue
        language = _normalize_language(str(item.get("language") or "unknown"))
        confidence = _confidence_from_segment(item)
        seeds.append(
            SegmentSeed(
                start_ms=start_ms,
                end_ms=end_ms,
                language=language,
                confidence=confidence,
            )
        )
    return sorted(seeds, key=lambda item: (item.start_ms, item.end_ms))


def _group_segments(seeds: list[SegmentSeed]) -> list[BlockSeed]:
    blocks: list[BlockSeed] = []
    current: BlockSeed | None = None
    confidences: list[float] = []

    for seed in seeds:
        mode = _mode_from_language(seed.language)
        if current is None or current.mode != mode:
            if current is not None:
                blocks.append(_with_confidence(current, confidences))
            current = BlockSeed(
                start_ms=seed.start_ms,
                end_ms=seed.end_ms,
                mode=mode,
                detected_language=seed.language,
                confidence=seed.confidence,
                review_required=mode == MediaBlockMode.REVIEW.value,
            )
            confidences = [seed.confidence] if seed.confidence is not None else []
            continue

        current = BlockSeed(
            start_ms=current.start_ms,
            end_ms=max(current.end_ms, seed.end_ms),
            mode=current.mode,
            detected_language=current.detected_language,
            confidence=current.confidence,
            review_required=current.review_required,
        )
        if seed.confidence is not None:
            confidences.append(seed.confidence)

    if current is not None:
        blocks.append(_with_confidence(current, confidences))
    return blocks


def _smooth_short_outliers(blocks: list[BlockSeed]) -> list[BlockSeed]:
    if len(blocks) < 3:
        return blocks

    smoothed = blocks[:]
    for index in range(1, len(smoothed) - 1):
        previous = smoothed[index - 1]
        current = smoothed[index]
        following = smoothed[index + 1]
        if (
            current.end_ms - current.start_ms <= SHORT_OUTLIER_MS
            and previous.mode == following.mode
            and current.mode != MediaBlockMode.REVIEW.value
        ):
            smoothed[index] = BlockSeed(
                start_ms=current.start_ms,
                end_ms=current.end_ms,
                mode=previous.mode,
                detected_language=previous.detected_language,
                confidence=current.confidence,
                review_required=False,
            )
    return _group_block_seeds(smoothed)


def _cover_timeline(blocks: list[BlockSeed], duration_ms: int | None) -> list[BlockSeed]:
    if not blocks:
        return []

    covered: list[BlockSeed] = []
    cursor = 0
    for block in blocks:
        if block.start_ms > cursor:
            covered.append(_review_seed(cursor, block.start_ms))
        covered.append(block)
        cursor = max(cursor, block.end_ms)
    if duration_ms is not None and cursor < duration_ms:
        covered.append(_review_seed(cursor, duration_ms))
    return [block for block in covered if block.end_ms > block.start_ms]


def _remove_locked_intersections(
    generated: list[BlockSeed],
    locked_blocks: list[MediaBlock],
) -> list[BlockSeed]:
    locked_ranges = sorted((block.start_ms, block.end_ms) for block in locked_blocks)
    output: list[BlockSeed] = []
    for seed in generated:
        fragments = [seed]
        for locked_start, locked_end in locked_ranges:
            next_fragments: list[BlockSeed] = []
            for fragment in fragments:
                if locked_end <= fragment.start_ms or locked_start >= fragment.end_ms:
                    next_fragments.append(fragment)
                    continue
                if fragment.start_ms < locked_start:
                    next_fragments.append(_resize_seed(fragment, fragment.start_ms, locked_start))
                if locked_end < fragment.end_ms:
                    next_fragments.append(_resize_seed(fragment, locked_end, fragment.end_ms))
            fragments = next_fragments
        output.extend(fragments)
    return [seed for seed in output if seed.end_ms > seed.start_ms]


def _group_block_seeds(blocks: list[BlockSeed]) -> list[BlockSeed]:
    if not blocks:
        return []

    grouped: list[BlockSeed] = [blocks[0]]
    for block in blocks[1:]:
        last = grouped[-1]
        if last.mode == block.mode and last.detected_language == block.detected_language:
            grouped[-1] = BlockSeed(
                start_ms=last.start_ms,
                end_ms=block.end_ms,
                mode=last.mode,
                detected_language=last.detected_language,
                confidence=_average_optional(last.confidence, block.confidence),
                review_required=last.review_required or block.review_required,
            )
        else:
            grouped.append(block)
    return grouped


def _block_from_seed(project_id: str, seed: BlockSeed, manually_locked: bool) -> MediaBlock:
    return MediaBlock(
        project_id=project_id,
        index=0,
        start_ms=seed.start_ms,
        end_ms=seed.end_ms,
        mode=seed.mode,
        detected_language=seed.detected_language,
        confidence=seed.confidence,
        manually_locked=manually_locked,
        review_required=seed.review_required,
    )


def _normalize_indexes(blocks: list[MediaBlock]) -> None:
    for index, block in enumerate(sorted(blocks, key=lambda item: (item.start_ms, item.end_ms))):
        block.index = index


def _mode_from_language(language: str) -> str:
    if language == DetectedLanguage.RU.value:
        return MediaBlockMode.RU_ORIGINAL.value
    if language == DetectedLanguage.ES.value:
        return MediaBlockMode.ES_DUB.value
    return MediaBlockMode.REVIEW.value


def _normalize_language(language: str) -> str:
    lowered = language.lower()
    if lowered.startswith("ru"):
        return DetectedLanguage.RU.value
    if lowered.startswith("es"):
        return DetectedLanguage.ES.value
    return DetectedLanguage.UNKNOWN.value


def _confidence_from_segment(item: dict[str, object]) -> float | None:
    value = item.get("confidence")
    if isinstance(value, int | float):
        return float(value)
    avg_logprob = item.get("avg_logprob")
    if isinstance(avg_logprob, int | float):
        return max(0.0, min(1.0, 1.0 + float(avg_logprob)))
    return None


def _with_confidence(block: BlockSeed, confidences: list[float]) -> BlockSeed:
    return BlockSeed(
        start_ms=block.start_ms,
        end_ms=block.end_ms,
        mode=block.mode,
        detected_language=block.detected_language,
        confidence=sum(confidences) / len(confidences) if confidences else block.confidence,
        review_required=block.review_required,
    )


def _review_seed(start_ms: int, end_ms: int) -> BlockSeed:
    return BlockSeed(
        start_ms=start_ms,
        end_ms=end_ms,
        mode=MediaBlockMode.REVIEW.value,
        detected_language=DetectedLanguage.UNKNOWN.value,
        confidence=None,
        review_required=True,
    )


def _resize_seed(seed: BlockSeed, start_ms: int, end_ms: int) -> BlockSeed:
    return BlockSeed(
        start_ms=start_ms,
        end_ms=end_ms,
        mode=seed.mode,
        detected_language=seed.detected_language,
        confidence=seed.confidence,
        review_required=seed.review_required,
    )


def _average_optional(left: float | None, right: float | None) -> float | None:
    values = [value for value in (left, right) if value is not None]
    return sum(values) / len(values) if values else None
