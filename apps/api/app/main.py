from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.services.errors import AppError


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Bilingual Dubbing API", version="0.1.0")
    allowed_origins = {
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        settings.web_origin,
    }
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(allowed_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=404 if exc.code.endswith("_NOT_FOUND") else 400,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "recoverable": exc.recoverable,
                    "details": {},
                }
            },
        )

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
