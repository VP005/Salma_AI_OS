from __future__ import annotations

import os
import json
from pathlib import Path


def workspace_root() -> Path:
    configured = os.environ.get("SALMA_WORKSPACE_ROOT")
    if configured:
        return Path(configured).expanduser()
    config_path = Path(os.environ.get("SALMA_WORKSPACE_ENV", "workspace_env.json"))
    if config_path.is_file():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to read workspace config {config_path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("workspace_env.json must contain a JSON object.")
        if data.get("workspace_root"):
            return Path(data["workspace_root"]).expanduser().expanduser()
    if os.name == "nt":
        return Path("E:/Salma_Workspace")
    return Path.home() / ".local" / "share" / "salma-video-studio"


def default_project_path() -> Path:
    configured = os.environ.get("SALMA_PROJECT_DIR")
    data = _workspace_config()
    project_dir = configured or data.get("project_dir")
    return Path(project_dir).expanduser() / "salma_video_project.json" if project_dir else workspace_root() / "projects" / "salma_video_project.json"


def generated_videos_path() -> Path:
    configured = (
        os.environ.get("SALMA_GENERATED_VIDEO_DIR")
        or _workspace_config().get("generated_video_dir")
        or _workspace_config().get("outputs_dir")
    )
    return Path(configured).expanduser() if configured else workspace_root() / "outputs" / "generated_videos"


def _workspace_config() -> dict[str, object]:
    config_path = Path(os.environ.get("SALMA_WORKSPACE_ENV", "workspace_env.json"))
    if not config_path.is_file():
        return {}
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to read workspace config {config_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("workspace_env.json must contain a JSON object.")
    return data
