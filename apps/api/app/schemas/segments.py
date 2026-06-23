from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SegmentWord(BaseModel):
    start_ms: int
    end_ms: int
    text: str
    speaker_label: str | None = None
    probability: float | None = None


class SegmentBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int
    start_ms: int
    end_ms: int
    speaker_id: str | None = None
    speaker_confidence: float | None = None
    detected_language: str = "unknown"
    language_confidence: float | None = None
    source_text: str
    translated_text: str | None = None
    compact_translation: str | None = None
    estimated_fit_ratio: float | None = None
    review_flags: list[str] = Field(default_factory=list)
    translation_provider: str | None = None
    translation_model: str | None = None
    skip_tts: bool = False
    approved: bool = False
    voice_profile_id: str | None = None
    active_tts_asset_id: str | None = None
    overlap_type: str = "NONE"
    overlap_group_id: str | None = None
    audio_action: str = "KEEP_ORIGINAL"
    review_required: bool = False
    words: list[SegmentWord] | None = None


class SegmentRead(SegmentBase):
    id: str
    project_id: str
    block_id: str | None = None

    model_config = {"from_attributes": True}


class SegmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    speaker_id: str | None = None
    skip_tts: bool | None = None
    approved: bool | None = None
    audio_action: str | None = None
    review_required: bool | None = None
    source_text: str | None = None
    translated_text: str | None = None
    compact_translation: str | None = None
    detected_language: str | None = None
