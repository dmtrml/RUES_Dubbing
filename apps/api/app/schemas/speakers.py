from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class SpeakerBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    display_name: str
    sort_order: int = 0


class SpeakerRead(SpeakerBase):
    id: str
    project_id: str

    model_config = {"from_attributes": True}


class SpeakerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    display_name: str
