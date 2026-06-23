from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routes.glossary import router as glossary_router
from app.api.v1.routes.health import router as health_router
from app.api.v1.routes.jobs import router as jobs_router
from app.api.v1.routes.media_blocks import router as media_blocks_router
from app.api.v1.routes.preflight import router as preflight_router
from app.api.v1.routes.projects import router as projects_router
from app.api.v1.routes.segments import router as segments_router
from app.api.v1.routes.speakers import router as speakers_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(preflight_router, tags=["preflight"])
api_router.include_router(projects_router, tags=["projects"])
api_router.include_router(glossary_router, tags=["glossary"])
api_router.include_router(jobs_router, tags=["jobs"])
api_router.include_router(media_blocks_router, tags=["media_blocks"])
api_router.include_router(speakers_router, tags=["speakers"])
api_router.include_router(segments_router, tags=["segments"])
