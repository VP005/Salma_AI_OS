from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..render_engine import FFmpegRenderEngine
from ..local_adapters import OllamaDirector
from ..services.providers import OllamaProvider, ProviderRegistry
from ..workspace import default_project_path, workspace_root


@dataclass(frozen=True)
class WorkspaceConfig:
    root: Path
    generated_videos: Path
    project_dir: Path
    config_path: Path | None = None
    ffmpeg_path: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    asset_manifest: Path | None = None
    free_space_guard_bytes: int = 1_000_000_000

    @classmethod
    def load(cls, config_path: str | Path | None = None) -> WorkspaceConfig:
        path = Path(
            config_path
            or os.environ.get(
                "SALMA_WORKSPACE_ENV",
                str(Path(__file__).resolve().parents[3] / "Clean_Core" / "workspace_env.json"),
            )
        ).expanduser()
        data: dict[str, Any] = {}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"Unable to load workspace config {path}: {exc}") from exc
            if not isinstance(loaded, dict):
                raise ValueError("workspace_env.json must contain a JSON object.")
            data = loaded
        configured_root = data.get("workspace_root")
        if os.name != "nt" and isinstance(configured_root, str) and len(configured_root) > 1 and configured_root[1] == ":":
            configured_root = None
        root = Path(
            os.environ.get("SALMA_WORKSPACE_ROOT")
            or configured_root
            or workspace_root()
        ).expanduser()
        configured_outputs = (
            data.get("generated_video_dir") or data.get("outputs_dir")
        )
        if (
            os.name != "nt"
            and isinstance(configured_outputs, str)
            and len(configured_outputs) > 1
            and configured_outputs[1] == ":"
        ):
            configured_outputs = None
        outputs = Path(
            os.environ.get("SALMA_GENERATED_VIDEO_DIR")
            or configured_outputs
            or root / "outputs" / "generated_videos"
        ).expanduser()
        projects = Path(
            os.environ.get("SALMA_PROJECT_DIR")
            or data.get("project_dir")
            or root / "projects"
        ).expanduser()
        manifest_value = data.get("asset_manifest")
        return cls(
            root=root,
            generated_videos=outputs,
            project_dir=projects,
            config_path=path.resolve(),
            ffmpeg_path=data.get("ffmpeg_path") or os.environ.get("SALMA_FFMPEG_PATH"),
            ollama_base_url=(
                os.environ.get("SALMA_OLLAMA_URL")
                or data.get("ollama_base_url")
                or "http://localhost:11434"
            ),
            asset_manifest=Path(manifest_value).expanduser() if manifest_value else None,
            free_space_guard_bytes=int(
                data.get("free_space_guard_bytes", os.environ.get("SALMA_MIN_FREE_DISK_BYTES", 1_000_000_000))
            ),
        )


class StudioKernel:
    """Single composition root for workspace, provider registry and render engine."""

    def __init__(
        self,
        project_path: str | Path | None = None,
        workspace_config: WorkspaceConfig | None = None,
    ) -> None:
        self.workspace = workspace_config or WorkspaceConfig.load()
        self.project_path = Path(project_path) if project_path else default_project_path()
        self.render_engine = FFmpegRenderEngine(
            project_path=self.project_path,
            workspace_root=self.workspace.root,
            ffmpeg_path=self.workspace.ffmpeg_path,
            minimum_free_bytes=self.workspace.free_space_guard_bytes,
        )
        self.providers = ProviderRegistry(self.render_engine)
        self.ollama = OllamaProvider(
            OllamaDirector(base_url=self.workspace.ollama_base_url)
        )
