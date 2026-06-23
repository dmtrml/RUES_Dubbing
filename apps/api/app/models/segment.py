from __future__ import annotations

from typing import Any, cast
from uuid import uuid4

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Segment(Base):
    __tablename__ = "segments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("media_blocks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("speakers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    speaker_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    detected_language: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    language_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    translated_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    compact_translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_fit_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_flags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    translation_provider: Mapped[str | None] = mapped_column(String(80), nullable=True)
    translation_model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    skip_tts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    voice_profile_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("voice_profiles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    active_tts_asset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tts_assets.id", ondelete="SET NULL"), nullable=True
    )
    overlap_type: Mapped[str] = mapped_column(String(40), nullable=False, default="NONE")
    overlap_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    audio_action: Mapped[str] = mapped_column(String(40), nullable=False, default="KEEP_ORIGINAL")
    review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    words_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    @property
    def review_flags(self) -> list[str]:
        import json
        try:
            return cast(list[str], json.loads(self.review_flags_json))
        except Exception:
            return []

    @property
    def words(self) -> list[dict[str, Any]] | None:
        if not self.words_json:
            return None
        import json
        try:
            return cast(list[dict[str, Any]], json.loads(self.words_json))
        except Exception:
            return None
