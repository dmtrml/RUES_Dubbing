from __future__ import annotations

from pydantic import BaseModel


class PreflightCheck(BaseModel):
    name: str
    ok: bool
    message: str


class PreflightResponse(BaseModel):
    status: str
    checks: list[PreflightCheck]

