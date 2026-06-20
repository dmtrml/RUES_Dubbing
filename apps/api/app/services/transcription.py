from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from app.core.config import Settings
from app.providers.contracts import TranscriptResult
from app.providers.factory import get_transcription_provider
from app.services.media import AudioExtractionResult, extract_audio_files


def transcribe_project_audio(
    source_path: Path,
    working_dir: Path,
    settings: Settings,
) -> TranscriptResult:
    extraction = extract_audio_files(source_path, working_dir, settings)
    provider = get_transcription_provider(settings)
    result = provider.transcribe(extraction.asr_audio_path)
    _write_transcription_outputs(working_dir, extraction, result)
    return result


def _write_transcription_outputs(
    working_dir: Path,
    extraction: AudioExtractionResult,
    result: TranscriptResult,
) -> None:
    _write_json(working_dir / "words.json", [asdict(word) for word in result.words])
    _write_json(working_dir / "raw_segments.json", [asdict(segment) for segment in result.segments])
    _write_json(
        working_dir / "transcript.json",
        {
            "text": result.text,
            "language": result.language,
            "provider": result.provider,
            "model": result.model,
            "duration_ms": result.duration_ms,
            "asr_audio_path": extraction.asr_audio_path.name,
            "original_audio_path": extraction.original_audio_path.name,
            "words_path": "words.json",
            "raw_segments_path": "raw_segments.json",
            "words_count": len(result.words),
            "segments_count": len(result.segments),
        },
    )


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
