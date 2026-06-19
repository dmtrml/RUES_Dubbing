from __future__ import annotations

from pathlib import Path

from app.core.config import Settings

PROJECT_DIRS = ("source", "working", "tts", "output", "logs")


def data_root(settings: Settings) -> Path:
    return Path(settings.data_dir).resolve()


def project_root(settings: Settings, project_id: str) -> Path:
    return data_root(settings) / "projects" / project_id


def ensure_project_layout(settings: Settings, project_id: str) -> Path:
    root = project_root(settings, project_id)
    for dirname in PROJECT_DIRS:
        (root / dirname).mkdir(parents=True, exist_ok=True)
    return root


def ensure_inside_data_dir(settings: Settings, path: Path) -> Path:
    resolved_data = data_root(settings)
    resolved_path = path.resolve()
    if not resolved_path.is_relative_to(resolved_data):
        raise ValueError("Path escapes data directory.")
    return resolved_path

