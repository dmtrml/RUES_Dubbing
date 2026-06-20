from __future__ import annotations

import importlib
from pathlib import Path
from types import ModuleType
from typing import Any

from app.core.config import Settings
from app.providers.contracts import DiarizationResult, DiarizationSegment
from app.services.errors import AppError
from app.services.preflight import cuda_is_available


class PyannoteDiarizationProvider:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def diarize(
        self,
        audio_path: Path,
        num_speakers: int | None = None,
        min_speakers: int | None = None,
        max_speakers: int | None = None,
    ) -> DiarizationResult:
        module = _import_pyannote()
        pipeline_class = module.Pipeline

        if not self._settings.hf_token:
            raise AppError(
                "HF_TOKEN_MISSING",
                "Hugging Face token (HF_TOKEN) не задан в настройках. "
                "Получите токен на huggingface.co и укажите его в .env.",
            )

        try:
            pipeline = pipeline_class.from_pretrained(
                self._settings.diarization_model,
                use_auth_token=self._settings.hf_token,
            )
        except Exception as exc:
            raise AppError(
                "DIARIZATION_MODEL_LOAD_FAILED",
                f"Не удалось загрузить модель diarization "
                f"{self._settings.diarization_model}: {exc}",
            ) from exc

        if pipeline is None:
            raise AppError(
                "DIARIZATION_MODEL_LOAD_FAILED",
                f"Модель {self._settings.diarization_model} вернула None при загрузке.",
            )

        import torch  # type: ignore
        device = "cuda" if cuda_is_available() else "cpu"
        pipeline.to(torch.device(device))

        kwargs: dict[str, Any] = {}
        if num_speakers is not None:
            kwargs["num_speakers"] = num_speakers
        else:
            if min_speakers is not None:
                kwargs["min_speakers"] = min_speakers
            if max_speakers is not None:
                kwargs["max_speakers"] = max_speakers

        try:
            diarization = pipeline(str(audio_path), **kwargs)
        except Exception as exc:
            raise AppError(
                "DIARIZATION_FAILED",
                f"Ошибка выполнения diarization: {exc}",
            ) from exc

        segments: list[DiarizationSegment] = []
        for turn, _, speaker in diarization.itertracks(yield_label=True):
            segments.append(
                DiarizationSegment(
                    start_ms=round(turn.start * 1000),
                    end_ms=round(turn.end * 1000),
                    speaker_label=str(speaker),
                )
            )

        speakers = sorted(list(diarization.labels()))
        return DiarizationResult(segments=segments, speakers=speakers)


def _import_pyannote() -> ModuleType:
    try:
        return importlib.import_module("pyannote.audio")
    except ImportError as exc:
        raise AppError(
            "PYANNOTE_NOT_INSTALLED",
            "pyannote.audio не установлен. Используйте "
            "DIARIZATION_PROVIDER=mock или установите pyannote.audio.",
        ) from exc
