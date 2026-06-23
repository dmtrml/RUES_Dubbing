from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class TranslationProviderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segment_id: str
    language: str
    language_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    translation: str | None = None
    compact_translation: str | None = None
    needs_review: bool = False
    flags: list[str] = Field(default_factory=list)


class TranslationProviderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[TranslationProviderItem]
