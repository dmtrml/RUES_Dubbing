from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.preflight import PreflightCheck, PreflightResponse
from app.services.preflight import build_preflight

router = APIRouter()


@router.get("/preflight", response_model=PreflightResponse)
def preflight() -> PreflightResponse:
    settings = get_settings()
    checks = build_preflight(settings)
    return PreflightResponse(
        status="ok" if all(check.ok for check in checks) else "warning",
        checks=[
            PreflightCheck(name=check.name, ok=check.ok, message=check.message)
            for check in checks
        ],
    )
