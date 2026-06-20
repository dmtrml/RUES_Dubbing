from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MediaBlockBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    mode: str
    detected_language: str = "unknown"
    confidence: float | None = Field(default=None, ge=0, le=1)
    manually_locked: bool = False
    review_required: bool = False


class MediaBlockWrite(MediaBlockBase):
    id: str | None = None


class MediaBlockRead(MediaBlockBase):
    id: str
    project_id: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MediaBlockListWrite(BaseModel):
    blocks: list[MediaBlockWrite]


class MediaBlockListRead(BaseModel):
    project_id: str
    blocks: list[MediaBlockRead]


class BlockValidationMessage(BaseModel):
    code: str
    message: str
    index: int | None = None


class BlockValidationResult(BaseModel):
    ok: bool
    errors: list[BlockValidationMessage]
    warnings: list[BlockValidationMessage]
