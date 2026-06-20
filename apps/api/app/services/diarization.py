from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.job import Job
from app.models.media_block import MediaBlockMode
from app.models.project import Project, ProjectStatus
from app.models.segment import Segment
from app.models.speaker import Speaker
from app.providers.contracts import DiarizationSegment
from app.providers.factory import get_diarization_provider
from app.services.errors import AppError
from app.services.media_blocks import list_media_blocks
from app.services.project_files import ensure_inside_data_dir, project_root


def diarize_project(
    db: Session,
    settings: Settings,
    project: Project,
    job: Job,
) -> None:
    proj_dir = project_root(settings, project.id)
    working_dir = ensure_inside_data_dir(settings, proj_dir / "working")

    asr_audio_path = working_dir / "asr.wav"
    words_path = working_dir / "words.json"
    raw_segments_path = working_dir / "raw_segments.json"

    if not asr_audio_path.exists() or not words_path.exists() or not raw_segments_path.exists():
        raise AppError(
            "TRANSCRIPT_MISSING",
            "Сначала выполните расшифровку (transcribe) проекта.",
        )

    # 1. Fetch blocks
    blocks = list_media_blocks(db, project.id)
    if not blocks:
        raise AppError(
            "BLOCKS_MISSING",
            "Сначала разметьте крупные языковые блоки.",
        )

    es_dub_blocks = [b for b in blocks if b.mode == MediaBlockMode.ES_DUB.value]

    # Load words and raw segments
    try:
        words = json.loads(words_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise AppError(
            "INVALID_TRANSCRIPT_FILES",
            f"Не удалось прочитать words.json: {exc}",
        ) from exc

    # Clean existing speakers and segments
    db.execute(delete(Segment).where(Segment.project_id == project.id))
    db.commit()

    speakers_list = []
    diarization_segments = []

    # 2. Run Diarization if we have ES_DUB blocks (only on ES_DUB audio slices)
    all_speakers_set: set[str] = set()
    all_mapped_segments: list[DiarizationSegment] = []

    if es_dub_blocks:
        job.stage_message = "Запуск diarization по блокам."
        job.progress = 30
        db.commit()

        provider = get_diarization_provider(settings)
        is_mock = (settings.diarization_provider == "mock")

        for block in sorted(es_dub_blocks, key=lambda b: b.index):
            if is_mock:
                block_audio_path = asr_audio_path
            else:
                block_audio_path = working_dir / f"temp_diarize_{block.id}.wav"

            try:
                if not is_mock:
                    _slice_audio(
                        settings.ffmpeg_path,
                        asr_audio_path,
                        block_audio_path,
                        block.start_ms,
                        block.end_ms,
                    )
                res = provider.diarize(
                    block_audio_path,
                    min_speakers=project.expected_speakers_min,
                    max_speakers=project.expected_speakers_max,
                )
            finally:
                if not is_mock and block_audio_path.exists():
                    import contextlib
                    with contextlib.suppress(Exception):
                        block_audio_path.unlink()

            block_duration = block.end_ms - block.start_ms
            for seg in res.segments:
                seg_end = min(seg.end_ms, block_duration)
                seg_start = min(seg.start_ms, seg_end)
                if seg_start >= seg_end:
                    continue

                prefixed_label = f"B{block.index}_{seg.speaker_label}"
                all_speakers_set.add(prefixed_label)
                all_mapped_segments.append(
                    DiarizationSegment(
                        start_ms=block.start_ms + seg_start,
                        end_ms=block.start_ms + seg_end,
                        speaker_label=prefixed_label,
                    )
                )

        speakers_list = sorted(list(all_speakers_set))
        diarization_segments = all_mapped_segments

    # Clean stale speakers (speakers that are not in the new speakers_list)
    if speakers_list:
        db.execute(
            delete(Speaker).where(
                Speaker.project_id == project.id,
                Speaker.label.not_in(speakers_list)
            )
        )
    else:
        db.execute(delete(Speaker).where(Speaker.project_id == project.id))
    db.commit()

    # 3. Create or fetch Speaker entities in DB
    speaker_label_to_id: dict[str, str] = {}
    for label in speakers_list:
        speaker_stmt = select(Speaker).where(
            Speaker.project_id == project.id,
            Speaker.label == label,
        )
        existing_speaker = db.scalar(speaker_stmt)
        if existing_speaker is None:
            new_speaker = Speaker(
                project_id=project.id,
                label=label,
                display_name=label,
            )
            db.add(new_speaker)
            db.commit()
            db.refresh(new_speaker)
            speaker_label_to_id[label] = new_speaker.id
        else:
            speaker_label_to_id[label] = existing_speaker.id

    # 4. Overlap classification across the whole timeline
    overlaps = _detect_overlaps(diarization_segments)
    # Generate UUID for each overlap group
    for overlap in overlaps:
        overlap["group_id"] = str(uuid4())

    # 5. Construct segments per block
    db_segments: list[Segment] = []
    segment_index = 0

    for block in sorted(blocks, key=lambda b: b.index):
        # Filter words inside this block
        block_words = [
            w for w in words
            if block.start_ms <= int(w["start_ms"]) <= block.end_ms
        ]
        if not block_words:
            continue

        if block.mode == MediaBlockMode.RU_ORIGINAL.value:
            # Group words directly with no speaker assigned
            grouped = _group_words_to_segments(
                block_words,
                default_speaker_id=None,
                default_language="ru",
                default_action="KEEP_ORIGINAL",
                skip_tts=True,
                review_required=False,
            )
            for seg_dict in grouped:
                db_seg = Segment(
                    project_id=project.id,
                    block_id=block.id,
                    index=segment_index,
                    start_ms=seg_dict["start_ms"],
                    end_ms=seg_dict["end_ms"],
                    speaker_id=None,
                    detected_language=seg_dict["detected_language"],
                    source_text=seg_dict["source_text"],
                    skip_tts=seg_dict["skip_tts"],
                    audio_action=seg_dict["audio_action"],
                    review_required=seg_dict["review_required"],
                    overlap_type="NONE",
                    words_json=json.dumps(seg_dict["words"], ensure_ascii=False),
                )
                db_segments.append(db_seg)
                segment_index += 1

        elif block.mode == MediaBlockMode.REVIEW.value:
            grouped = _group_words_to_segments(
                block_words,
                default_speaker_id=None,
                default_language="unknown",
                default_action="KEEP_ORIGINAL",
                skip_tts=True,
                review_required=True,
            )
            for seg_dict in grouped:
                db_seg = Segment(
                    project_id=project.id,
                    block_id=block.id,
                    index=segment_index,
                    start_ms=seg_dict["start_ms"],
                    end_ms=seg_dict["end_ms"],
                    speaker_id=None,
                    detected_language=seg_dict["detected_language"],
                    source_text=seg_dict["source_text"],
                    skip_tts=seg_dict["skip_tts"],
                    audio_action=seg_dict["audio_action"],
                    review_required=seg_dict["review_required"],
                    overlap_type="NONE",
                    words_json=json.dumps(seg_dict["words"], ensure_ascii=False),
                )
                db_segments.append(db_seg)
                segment_index += 1

        elif block.mode == MediaBlockMode.ES_DUB.value:
            # Word speaker assignment: assign each word to a speaker label
            assigned_words = []
            for w in block_words:
                w_start = int(w["start_ms"])
                w_end = int(w["end_ms"])
                # Find speaker label with highest overlap duration
                assigned_label = _assign_speaker_to_word(w_start, w_end, diarization_segments)
                word_speaker_id = (
                    speaker_label_to_id.get(assigned_label)
                    if assigned_label
                    else None
                )

                assigned_word = dict(w)
                assigned_word["speaker_label"] = assigned_label
                assigned_word["speaker_id"] = word_speaker_id
                assigned_words.append(assigned_word)

            # Group consecutive words by speaker ID
            grouped = _group_words_to_segments(
                assigned_words,
                default_speaker_id=None,
                default_language="es",
                default_action="DUCK_AND_DUB",
                skip_tts=False,
                review_required=False,
            )

            # Assign overlap metadata to each segment
            for seg_dict in grouped:
                seg_start = seg_dict["start_ms"]
                seg_end = seg_dict["end_ms"]
                speaker_id = seg_dict["speaker_id"]
                speaker_label = None
                # Retrieve label from speaker_label_to_id inversion
                if speaker_id:
                    for k, v in speaker_label_to_id.items():
                        if v == speaker_id:
                            speaker_label = k
                            break

                overlap_type = "NONE"
                overlap_group_id = None
                review_required = False

                for ov in overlaps:
                    # check intersection
                    if (
                        seg_start < ov["end_ms"]
                        and seg_end > ov["start_ms"]
                        and speaker_label in ov["speakers"]
                    ):
                        overlap_group_id = ov["group_id"]
                        if ov["overlap_type"] == "CONTENT_OVERLAP":
                            overlap_type = "CONTENT_OVERLAP"
                            review_required = True
                        elif (
                            overlap_type != "CONTENT_OVERLAP"
                            and ov["overlap_type"] == "SHORT_BACKCHANNEL"
                        ):
                            overlap_type = "SHORT_BACKCHANNEL"

                db_seg = Segment(
                    project_id=project.id,
                    block_id=block.id,
                    index=segment_index,
                    start_ms=seg_start,
                    end_ms=seg_end,
                    speaker_id=speaker_id,
                    detected_language=seg_dict["detected_language"],
                    source_text=seg_dict["source_text"],
                    skip_tts=seg_dict["skip_tts"],
                    audio_action=seg_dict["audio_action"],
                    review_required=review_required or seg_dict["review_required"],
                    overlap_type=overlap_type,
                    overlap_group_id=overlap_group_id,
                    words_json=json.dumps(seg_dict["words"], ensure_ascii=False),
                )
                db_segments.append(db_seg)
                segment_index += 1

    db.add_all(db_segments)
    db.commit()

    diarization_payload = {
        "provider": settings.diarization_provider,
        "model": settings.diarization_model,
        "speakers": speakers_list,
        "segments": [asdict(s) for s in diarization_segments],
    }
    _write_json(working_dir / "diarization.json", diarization_payload)

    # Save segments json
    segments_payload = []
    for db_seg in db_segments:
        segments_payload.append({
            "id": db_seg.id,
            "index": db_seg.index,
            "start_ms": db_seg.start_ms,
            "end_ms": db_seg.end_ms,
            "speaker_id": db_seg.speaker_id,
            "detected_language": db_seg.detected_language,
            "source_text": db_seg.source_text,
            "skip_tts": db_seg.skip_tts,
            "approved": db_seg.approved,
            "overlap_type": db_seg.overlap_type,
            "overlap_group_id": db_seg.overlap_group_id,
            "audio_action": db_seg.audio_action,
            "review_required": db_seg.review_required,
            "words": json.loads(db_seg.words_json) if db_seg.words_json else [],
        })
    _write_json(working_dir / "segments.json", segments_payload)

    project.status = ProjectStatus.READY_FOR_REVIEW.value
    project.last_error = None
    db.commit()


def _assign_speaker_to_word(
    start_ms: int,
    end_ms: int,
    diarization_segments: list[DiarizationSegment],
) -> str | None:
    best_speaker = None
    best_overlap = 0

    for seg in diarization_segments:
        overlap_start = max(start_ms, seg.start_ms)
        overlap_end = min(end_ms, seg.end_ms)
        overlap = overlap_end - overlap_start
        if overlap > best_overlap:
            best_overlap = overlap
            best_speaker = seg.speaker_label

    return best_speaker


def _group_words_to_segments(
    words: list[dict[str, Any]],
    default_speaker_id: str | None,
    default_language: str,
    default_action: str,
    skip_tts: bool,
    review_required: bool,
    gap_threshold_ms: int = 1500,
) -> list[dict[str, Any]]:
    if not words:
        return []

    segments: list[dict[str, Any]] = []
    current_words: list[dict[str, Any]] = []
    current_speaker_id = default_speaker_id

    for word in words:
        word_speaker_id = word.get("speaker_id", default_speaker_id)

        should_split = False
        if not current_words:
            pass
        elif (
            word_speaker_id != current_speaker_id
            or int(word["start_ms"]) - int(current_words[-1]["end_ms"])
            > gap_threshold_ms
        ):
            should_split = True

        if should_split and current_words:
            segments.append({
                "start_ms": int(current_words[0]["start_ms"]),
                "end_ms": int(current_words[-1]["end_ms"]),
                "speaker_id": current_speaker_id,
                "detected_language": default_language,
                "source_text": " ".join(w["text"] for w in current_words),
                "audio_action": default_action,
                "skip_tts": skip_tts,
                "review_required": review_required,
                "words": current_words,
            })
            current_words = []

        current_speaker_id = word_speaker_id
        current_words.append(word)

    if current_words:
        segments.append({
            "start_ms": int(current_words[0]["start_ms"]),
            "end_ms": int(current_words[-1]["end_ms"]),
            "speaker_id": current_speaker_id,
            "detected_language": default_language,
            "source_text": " ".join(w["text"] for w in current_words),
            "audio_action": default_action,
            "skip_tts": skip_tts,
            "review_required": review_required,
            "words": current_words,
        })

    return segments


def _detect_overlaps(
    diarization_segments: list[DiarizationSegment],
) -> list[dict[str, Any]]:
    events: list[tuple[int, str, str]] = []
    for seg in diarization_segments:
        events.append((seg.start_ms, "start", seg.speaker_label))
        events.append((seg.end_ms, "end", seg.speaker_label))

    events.sort(key=lambda x: (x[0], 0 if x[1] == "end" else 1))

    overlaps: list[dict[str, Any]] = []
    active_speakers: set[str] = set()
    prev_time = None

    for time, event_type, speaker in events:
        if len(active_speakers) >= 2 and prev_time is not None and time > prev_time:
            overlaps.append({
                "start_ms": prev_time,
                "end_ms": time,
                "speakers": list(active_speakers),
            })

        prev_time = time
        if event_type == "start":
            active_speakers.add(speaker)
        else:
            active_speakers.discard(speaker)

    merged: list[dict[str, Any]] = []
    for overlap in sorted(overlaps, key=lambda x: x["start_ms"]):
        if not merged:
            merged.append(overlap)
            continue
        last = merged[-1]
        if (
            last["end_ms"] == overlap["start_ms"]
            and set(last["speakers"]) == set(overlap["speakers"])
        ):
            last["end_ms"] = overlap["end_ms"]
        else:
            merged.append(overlap)

    classified: list[dict[str, Any]] = []
    for item in merged:
        duration = item["end_ms"] - item["start_ms"]
        overlap_type = "SHORT_BACKCHANNEL" if duration <= 1500 else "CONTENT_OVERLAP"
        classified.append({
            "start_ms": item["start_ms"],
            "end_ms": item["end_ms"],
            "speakers": item["speakers"],
            "overlap_type": overlap_type,
        })

    return classified


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _slice_audio(
    ffmpeg_path: str,
    input_path: Path,
    output_path: Path,
    start_ms: int,
    end_ms: int,
) -> None:
    start_sec = start_ms / 1000.0
    duration_sec = (end_ms - start_ms) / 1000.0
    import subprocess
    cmd = [
        ffmpeg_path,
        "-y",
        "-ss", f"{start_sec:.3f}",
        "-t", f"{duration_sec:.3f}",
        "-i", str(input_path),
        "-acodec", "pcm_s16le",
        "-ac", "1",
        "-ar", "16000",
        str(output_path)
    ]
    try:
        completed = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise AppError("FFMPEG_NOT_FOUND", "ffmpeg не найден в PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise AppError("FFMPEG_TIMEOUT", "ffmpeg не ответил за отведённое время.") from exc

    if completed.returncode != 0:
        raise AppError(
            "AUDIO_SLICING_FAILED",
            f"Не удалось вырезать аудио через ffmpeg: {completed.stderr}",
        )
