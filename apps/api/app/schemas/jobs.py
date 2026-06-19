from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class JobRead(BaseModel):
    id: str
    project_id: str
    type: str
    status: str
    progress: int
    stage_message: str | None
    attempt: int
    result_json: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    heartbeat_at: datetime | None
    finished_at: datetime | None
    cancel_requested: bool

    model_config = {"from_attributes": True}

