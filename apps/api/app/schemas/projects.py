from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    expected_speakers_min: int = Field(default=1, ge=1, le=6)
    expected_speakers_max: int = Field(default=6, ge=1, le=6)

    @model_validator(mode="after")
    def validate_speaker_range(self) -> ProjectCreate:
        if self.expected_speakers_min > self.expected_speakers_max:
            raise ValueError("Минимальное число спикеров не может быть больше максимального.")
        return self


class ProjectRead(BaseModel):
    id: str
    name: str
    status: str
    source_filename: str | None
    duration_ms: int | None
    file_size_bytes: int | None
    expected_speakers_min: int
    expected_speakers_max: int
    ducking_level: float
    created_at: datetime
    updated_at: datetime
    last_error: str | None

    model_config = {"from_attributes": True}


class ProjectOutputs(BaseModel):
    project_id: str
    files: list[str]


class UploadResponse(BaseModel):
    project: ProjectRead
    job_id: str
