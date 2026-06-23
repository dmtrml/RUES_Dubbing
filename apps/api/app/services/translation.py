from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.job import Job
from app.models.media_block import MediaBlock, MediaBlockMode
from app.models.project import Project, ProjectStatus
from app.models.segment import Segment
from app.models.speaker import Speaker
from app.providers.contracts import TranslationInput, TranslationOutput
from app.providers.factory import get_translation_provider
from app.services.errors import AppError
from app.services.glossary import glossary_as_dict
from app.services.language_detection import detect_language, merge_language_decisions
from app.services.segment_files import write_segments_snapshot, write_translations_snapshot
from app.services.translation_fit import estimated_fit_ratio, fit_review_flags

TRANSLATION_BATCH_SIZE = 20
REVIEW_FLAGS = {
    "LANGUAGE_CONFLICT",
    "MIXED_LANGUAGE",
    "OVERLAPPING_SPEECH",
    "SHORT_LANGUAGE_SAMPLE",
    "TRANSLATION_MISSING",
    "TRANSLATION_TOO_LONG",
}


@dataclass(frozen=True)
class TranslationRunResult:
    provider: str
    model: str
    translated_count: int
    skipped_non_es_block_count: int
    skipped_approved_count: int
    review_count: int
    snapshot_warnings: list[str]


def translate_project(
    db: Session,
    settings: Settings,
    project: Project,
    job: Job,
) -> TranslationRunResult:
    segments = list(
        db.scalars(
            select(Segment)
            .where(Segment.project_id == project.id)
            .order_by(Segment.index.asc())
        ).all()
    )
    if not segments:
        raise AppError("SEGMENTS_MISSING", "Сначала выполните разделение проекта на реплики.")

    blocks = {
        block.id: block
        for block in db.scalars(
            select(MediaBlock).where(MediaBlock.project_id == project.id)
        ).all()
    }
    if not blocks:
        raise AppError("BLOCKS_MISSING", "Сначала разметьте языковые блоки.")

    speakers = {
        speaker.id: speaker.display_name
        for speaker in db.scalars(
            select(Speaker).where(Speaker.project_id == project.id)
        ).all()
    }
    glossary = glossary_as_dict(db, project.id)
    provider = get_translation_provider(settings)
    provider_name = settings.translation_provider
    provider_model = (
        settings.llm_model
        if provider_name == "openai_compatible"
        else "mock-translation"
    )

    eligible: list[Segment] = []
    skipped_non_es_block_count = 0
    skipped_approved_count = 0
    for segment in segments:
        block = blocks.get(segment.block_id or "")
        if block is None or block.mode != MediaBlockMode.ES_DUB.value:
            skipped_non_es_block_count += 1
            continue
        if segment.approved:
            skipped_approved_count += 1
            continue
        eligible.append(segment)

    project.status = ProjectStatus.ANALYZING.value
    job.stage_message = "Подготовка испанских реплик к переводу."
    job.progress = 20
    db.commit()

    outputs: dict[str, TranslationOutput] = {}
    for batch_index, start in enumerate(range(0, len(eligible), TRANSLATION_BATCH_SIZE)):
        batch = eligible[start : start + TRANSLATION_BATCH_SIZE]
        inputs = _build_inputs(batch, segments, speakers)
        batch_outputs = asyncio.run(provider.classify_and_translate(inputs, glossary))
        _validate_outputs(batch, batch_outputs)
        outputs.update({output.segment_id: output for output in batch_outputs})
        if eligible:
            completed = min(len(eligible), start + len(batch))
            job.progress = 30 + int(55 * completed / len(eligible))
            job.stage_message = f"Перевод batch {batch_index + 1}."
            db.commit()

    translated_count = 0
    review_count = 0
    for segment in eligible:
        output = outputs.get(segment.id)
        if output is None:
            raise AppError(
                "TRANSLATION_RESPONSE_INCOMPLETE",
                f"Провайдер не вернул результат для segment {segment.id}.",
            )
        local_detection = detect_language(segment.source_text)
        decision = merge_language_decisions(
            local_detection,
            output.language,
            output.language_confidence,
            output.flags,
        )
        flags = _merge_flags(segment.review_flags, decision.flags)
        if segment.overlap_type == "CONTENT_OVERLAP":
            flags = _merge_flags(flags, ["OVERLAPPING_SPEECH"])

        segment.detected_language = decision.language
        segment.language_confidence = decision.confidence
        segment.translation_provider = provider_name
        segment.translation_model = provider_model
        segment.approved = False

        if decision.language == "es" and output.translation:
            segment.translated_text = output.translation.strip()
            segment.compact_translation = (
                output.compact_translation.strip() if output.compact_translation else None
            )
            segment.estimated_fit_ratio = estimated_fit_ratio(
                segment.translated_text,
                segment.end_ms - segment.start_ms,
            )
            flags = _merge_flags(flags, fit_review_flags(segment.estimated_fit_ratio))
            translated_count += 1
        else:
            segment.translated_text = None
            segment.compact_translation = None
            segment.estimated_fit_ratio = None
            segment.skip_tts = True
            segment.audio_action = "KEEP_ORIGINAL"
            if decision.language == "es":
                flags = _merge_flags(flags, ["TRANSLATION_MISSING"])

        segment.review_flags_json = json.dumps(flags, ensure_ascii=False)
        requires_review = output.needs_review or bool(REVIEW_FLAGS.intersection(flags))
        segment.review_required = segment.review_required or requires_review
        if segment.review_required:
            review_count += 1

    project.status = ProjectStatus.READY_FOR_REVIEW.value
    project.last_error = None
    db.commit()

    snapshot_warnings = [
        warning
        for warning in (
            write_segments_snapshot(db, settings, project.id),
            write_translations_snapshot(
                db,
                settings,
                project.id,
                provider_name,
                provider_model,
                glossary,
            ),
        )
        if warning is not None
    ]

    return TranslationRunResult(
        provider=provider_name,
        model=provider_model,
        translated_count=translated_count,
        skipped_non_es_block_count=skipped_non_es_block_count,
        skipped_approved_count=skipped_approved_count,
        review_count=review_count,
        snapshot_warnings=snapshot_warnings,
    )


def _build_inputs(
    batch: list[Segment],
    all_segments: list[Segment],
    speakers: dict[str, str],
) -> list[TranslationInput]:
    index_by_id = {segment.id: index for index, segment in enumerate(all_segments)}
    inputs: list[TranslationInput] = []
    for segment in batch:
        index = index_by_id[segment.id]
        previous_text = all_segments[index - 1].source_text if index > 0 else None
        next_text = all_segments[index + 1].source_text if index + 1 < len(all_segments) else None
        inputs.append(
            TranslationInput(
                segment_id=segment.id,
                source_text=segment.source_text,
                previous_text=previous_text,
                next_text=next_text,
                speaker_name=speakers.get(segment.speaker_id or ""),
                target_duration_ms=max(1, segment.end_ms - segment.start_ms),
                overlap_type=segment.overlap_type,
            )
        )
    return inputs


def _validate_outputs(
    batch: list[Segment],
    outputs: list[TranslationOutput],
) -> None:
    expected_ids = {segment.id for segment in batch}
    output_ids = [output.segment_id for output in outputs]
    if len(output_ids) != len(set(output_ids)):
        raise AppError("TRANSLATION_RESPONSE_DUPLICATE", "Провайдер вернул дубли segment_id.")
    if set(output_ids) != expected_ids:
        raise AppError(
            "TRANSLATION_RESPONSE_MISMATCH",
            "Набор segment_id в ответе провайдера не совпадает с запросом.",
        )


def _merge_flags(existing: list[str], incoming: list[str]) -> list[str]:
    return list(dict.fromkeys(existing + incoming))
