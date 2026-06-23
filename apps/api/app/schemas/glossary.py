from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GlossaryTermWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = None
    source_term: str = Field(min_length=1, max_length=255)
    target_term: str = Field(min_length=1, max_length=255)


class GlossaryTermRead(BaseModel):
    id: str
    project_id: str
    source_term: str
    target_term: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GlossaryReplaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    terms: list[GlossaryTermWrite]


class GlossaryResponse(BaseModel):
    terms: list[GlossaryTermRead]
