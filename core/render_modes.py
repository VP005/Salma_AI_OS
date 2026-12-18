from __future__ import annotations

from dataclasses import dataclass
import os
import shutil
from pathlib import Path
from typing import Any


RENDER_MODES = {
    "draft_720p": {"width": 1280, "height": 720, "fps": 24, "provider": "FFMPEG", "min_free_gb": 2, "min_vram_gb": 0},
    "cinema_1080p": {"width": 1920, "height": 1080, "fps": 24, "provider": "FFMPEG", "min_free_gb": 4, "min_vram_gb": 0},
    "cinema_4k": {"width": 3840, "height": 2160, "fps": 24, "provider": "HYBRID", "min_free_gb": 20, "min_vram_gb": 8},
    "master_8k": {"width": 7680, "height": 4320, "fps": 24, "provider": "HYBRID", "min_free_gb": 80, "min_vram_gb": 16},
    "ai_provider": {"width": 1920, "height": 1080, "fps": 24, "provider": "REAL", "min_free_gb": 10, "min_vram_gb": 8},
    "hybrid_fallback": {"width": 1920, "height": 1080, "fps": 24, "provider": "REAL", "min_free_gb": 10, "min_vram_gb": 4},
    "offline_ken_burns": {"width": 1920, "height": 1080, "fps": 24, "provider": "FFMPEG", "min_free_gb": 4, "min_vram_gb": 0},
}


@dataclass(frozen=True)
class RenderModeProfile:
    name: str
    width: int
    height: int
    fps: int
    provider_state: str
    min_free_gb: int
    min_vram_gb: int

    @classmethod
    def get(cls, name: str) -> "RenderModeProfile":
        if name not in RENDER_MODES:
            raise ValueError(f"Unknown render mode: {name}")
        values = RENDER_MODES[name]
        return cls(name=name, provider_state=values["provider"], **{
            key: values[key] for key in ("width", "height", "fps", "min_free_gb", "min_vram_gb")
        })


def resolve_ffmpeg(config_path: str | Path | None = None) -> str | None:
    return resolve_ffmpeg_from_config(config_path)


def resolve_ffmpeg_from_config(config_path: str | Path | None = None) -> str | None:
    path = Path(config_path or os.environ.get("SALMA_WORKSPACE_ENV", "workspace_env.json"))
    configured = None
    if path.is_file():
        import json
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            configured = data.get("ffmpeg_path")
        except (OSError, json.JSONDecodeError):
            configured = None
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
    return shutil.which(os.environ.get("SALMA_FFMPEG_PATH") or "ffmpeg")


def validate_render_guards(
    mode: str,
    workspace_root: str | Path,
    free_bytes_override: int | None = None,
    vram_gb_override: float | None = None,
) -> dict[str, Any]:
    profile = RenderModeProfile.get(mode)
    root = Path(workspace_root)
    existing = root
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    free_bytes = free_bytes_override
    if free_bytes is None:
        import shutil
        free_bytes = shutil.disk_usage(existing).free
    vram_gb = vram_gb_override
    if vram_gb is None:
        raw = os.environ.get("SALMA_VRAM_GB")
        vram_gb = float(raw) if raw else 0.0
    errors = []
    if free_bytes < profile.min_free_gb * 1024**3:
        errors.append(
            f"{mode} requires {profile.min_free_gb} GB free disk; {free_bytes / 1024**3:.2f} GB available"
        )
    if profile.min_vram_gb and vram_gb < profile.min_vram_gb:
        errors.append(
            f"{mode} requires {profile.min_vram_gb} GB VRAM; set SALMA_VRAM_GB or configure a GPU"
        )
    return {
        "mode": mode,
        "valid": not errors,
        "errors": errors,
        "profile": {
            "width": profile.width,
            "height": profile.height,
            "fps": profile.fps,
            "provider_state": profile.provider_state,
        },
        "free_bytes": free_bytes,
        "vram_gb": vram_gb,
    }
