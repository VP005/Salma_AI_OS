from __future__ import annotations

from pathlib import Path

from modules.video_studio.web_server import StudioApplication, make_handler, serve


def create_app(project_path: str | Path | None = None) -> StudioApplication:
    return StudioApplication(project_path or Path("salma_video_project.json"))


def create_handler(project_path: str | Path | None = None):
    return make_handler(create_app(project_path))


__all__ = ["StudioApplication", "create_app", "create_handler", "serve"]
