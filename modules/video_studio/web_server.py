from __future__ import annotations

import base64
import binascii
import json
import mimetypes
import os
import threading
import webbrowser
from http import HTTPStatus
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .one_click_bridge import run_one_click_bridge_for_ui, serialize_bridge_status
from pathlib import Path
from pathlib import PureWindowsPath
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from Clean_Core.video_pipeline import build_film
from .adapters import ThreeDStudioAdapters
from .assets import AssetsRegistry
from .capabilities import capability_profiles
from .core.asset_library import AssetLibrary
from .core.kernel import StudioKernel
from .director import DirectorAgent
from .models import AssetRef, AudioCue, ProjectSpec, StyleSpec, Timeline, new_id
from .project_io import load_project, save_project
from .providers import (
    DryRunVideoProvider,
    GenerationRouter,
    FallbackVideoProvider,
    HTTPVideoProvider,
    KlingVideoProvider,
    MockVideoProvider,
    PerShotProviderRouter,
    UnavailableVideoProvider,
)
from .continuity import ContinuityGuard
from .devtools import capability_report
from .graph import SceneGraph
from .local_adapters import (
    ComfyUIVideoProvider,
    LocalAudioGenerator,
    LocalServiceError,
)
from .render_engine import RenderCancelled, RenderError
from .schemas import project_from_document, project_to_document, validate_project_document
from .services.providers.optional import optional_component_status
from .style_engine import STYLE_PRESETS, style_spec
from .timeline import TimelineAssembler, shot_variant_tree, snapshot_shot_variant
from .workers import RenderQueue
from .workspace import default_project_path

WEB_ROOT = Path(__file__).with_name("web")
PROVIDER_TEMPLATES = {
    "kling": {
        "label": "Kling",
        "credential_env": "SALMA_KLING_API_KEY",
        "api_key_env": "SALMA_KLING_API_KEY",
        "endpoint_env": "SALMA_KLING_ENDPOINT",
        "adapter_ready": False,
    },
    "wan": {
        "label": "Wan / One2.2",
        "credential_env": "SALMA_WAN_MODEL_PATH",
        "api_key_env": "SALMA_WAN_API_KEY",
        "endpoint_env": "SALMA_WAN_ENDPOINT",
        "adapter_ready": False,
    },
    "veo": {
        "label": "Veo / Flow",
        "credential_env": "SALMA_VEO_API_KEY",
        "api_key_env": "SALMA_VEO_API_KEY",
        "endpoint_env": "SALMA_VEO_ENDPOINT",
        "adapter_ready": False,
    },
    "local": {
        "label": "Local model",
        "credential_env": "SALMA_LOCAL_VIDEO_ENDPOINT",
        "api_key_env": "SALMA_LOCAL_VIDEO_API_KEY",
        "endpoint_env": "SALMA_LOCAL_VIDEO_ENDPOINT",
        "adapter_ready": False,
    },
    "comfyui": {
        "label": "ComfyUI local",
        "credential_env": "SALMA_COMFYUI_URL",
        "api_key_env": "",
        "endpoint_env": "SALMA_COMFYUI_URL",
        "adapter_ready": False,
    },
    "comfyui_wan": {
        "label": "ComfyUI · Wan 2.2",
        "credential_env": "SALMA_COMFYUI_URL",
        "api_key_env": "",
        "endpoint_env": "SALMA_COMFYUI_URL",
        "workflow_env": "SALMA_COMFYUI_WAN_WORKFLOW",
        "input_map_env": "SALMA_COMFYUI_WAN_INPUT_MAP",
        "modes_env": "SALMA_COMFYUI_WAN_MODES",
        "adapter_ready": False,
    },
    "comfyui_ltx": {
        "label": "ComfyUI · LTX-2.5",
        "credential_env": "SALMA_COMFYUI_URL",
        "api_key_env": "",
        "endpoint_env": "SALMA_COMFYUI_URL",
        "workflow_env": "SALMA_COMFYUI_LTX_WORKFLOW",
        "input_map_env": "SALMA_COMFYUI_LTX_INPUT_MAP",
        "modes_env": "SALMA_COMFYUI_LTX_MODES",
        "adapter_ready": False,
    },
    "audio_local": {
        "label": "Local audio model",
        "credential_env": "SALMA_LOCAL_AUDIO_ENDPOINT",
        "api_key_env": "SALMA_LOCAL_AUDIO_API_KEY",
        "endpoint_env": "SALMA_LOCAL_AUDIO_ENDPOINT",
        "adapter_ready": False,
    },
}
IMAGE_SIGNATURES = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
    "image/webp": b"RIFF",
}


class StudioApplication:
    def __init__(self, project_path: str | Path) -> None:
        self.project_path = Path(project_path)
        self.lock = threading.RLock()
        if self.project_path.exists():
            self.project = load_project(self.project_path)
        else:
            self.project = ProjectSpec(
                project_id=new_id("project"),
                title="Untitled Studio",
                provider_settings={"video": "mock", "image": "mock", "audio": "mock"},
            )
            save_project(self.project, self.project_path)
        self.project.provider_settings.setdefault("video", "mock")
        self.project.provider_settings.setdefault("image", "mock")
        self.project.provider_settings.setdefault("audio", "mock")
        self.assembler = TimelineAssembler(GenerationRouter(MockVideoProvider()))
        self.director = DirectorAgent()
        self.kernel = StudioKernel(project_path=self.project_path)
        self.three_d_adapters = ThreeDStudioAdapters(self.kernel.workspace.root)
        self.ollama_provider = self.kernel.ollama
        self.ollama_director = self.ollama_provider.director
        self.audio_generator = LocalAudioGenerator()
        self.render_engine = self.kernel.render_engine
        self.provider_registry = self.kernel.providers
        self._ensure_export_defaults()
        self._save()
        self.render_queue = RenderQueue(
            self.project_path.with_name(
                self.project_path.stem + "_render_jobs.sqlite3"
            ),
            self._run_render_job,
        )
        self._configure_video_provider()

    def _ensure_export_defaults(self) -> None:
        self.project.export.setdefault("render_profile", "draft")
        self.project.export.setdefault(
            "output_path",
            str(
                self.render_engine.output_dir
                / f"{self.project.project_id}-draft.mp4"
            ),
        )

    def state(self) -> dict[str, Any]:
        with self.lock:
            latest_assets = AssetsRegistry.from_project(self.project).latest_assets()
            shots = self.project.all_shots()
            profiles = capability_profiles(
                self.provider_status(),
                self.project.provider_settings,
            )
            profiles["_3d_integrations"] = self.three_d_adapters.capabilities()
            return {
                "project": self.project.to_dict(),
                "summary": {
                    "shot_count": len(shots),
                    "completed": sum(bool(shot.output_uri) for shot in shots),
                    "failed": sum(bool(shot.errors) for shot in shots),
                },
                    "variant_trees": {
                        shot.shot_id: shot_variant_tree(shot)
                        for shot in shots
                    },
                    "continuity_warnings": ContinuityGuard().check_project(self.project),
                "assets": [asset.__dict__ for asset in latest_assets],
                "render_plan": self.assembler.export_plan(self.project),
                "styles": dict(STYLE_PRESETS),
                "provider_templates": self.provider_status(),
                "capability_profiles": profiles,
                "three_d_integrations": self.three_d_adapters.capabilities(),
                "render_engine": self.render_engine.health(),
                "render_jobs": self.render_queue.list(),
            }

    def production_spec(self) -> dict[str, Any]:
        with self.lock:
            return project_to_document(self.project).to_dict()

    def import_production_spec(self, data: dict[str, Any]) -> dict[str, Any]:
        errors = validate_project_document(data)
        if errors:
            raise ValueError("; ".join(errors))
        project = project_from_document(data)
        with self.lock:
            self.project = project
            self._ensure_export_defaults()
            self._configure_video_provider()
            self._save()
            return self.state()

    def import_workspace_assets(self, manifest_path: str | None = None) -> dict[str, Any]:
        configured = (
            manifest_path
            or os.environ.get("SALMA_ASSET_MANIFEST")
            or (
                str(self.kernel.workspace.asset_manifest)
                if self.kernel.workspace.asset_manifest
                else None
            )
        )
        if not configured:
            raise ValueError(
                "Workspace asset manifest is not configured. Set "
                "SALMA_ASSET_MANIFEST or workspace_env.json asset_manifest."
            )
        with self.lock:
            result = AssetLibrary(configured).import_into_project(self.project)
            self._save()
            return {**result, "state": self.state()}

    def validate_render(self, data: dict[str, Any] | None = None) -> dict[str, Any]:
        data = data or {}
        profile = str(data.get("profile", self.project.export.get("render_profile", "draft")))
        return self.render_engine.validate_project(self.project, profile)

    def render_modes_status(self) -> dict[str, Any]:
        from core.render_modes import RENDER_MODES, validate_render_guards

        profiles = {}
        for name in RENDER_MODES:
            status = validate_render_guards(
                name,
                self.kernel.workspace.root,
            )
            ffmpeg_ready = self.render_engine.health()["status"] == "ready"
            is_ai = name in {"ai_provider", "hybrid_fallback"}
            status["execution_state"] = (
                "http_provider"
                if is_ai and any(
                    item.get("state") == "http_provider"
                    for item in self.provider_status().values()
                    if isinstance(item, dict)
                )
                else "local_ready"
                if ffmpeg_ready and status["valid"]
                else "dry_run_only"
            )
            profiles[name] = status
        return {
            "provider_states": ["REAL", "LOCAL_OLLAMA", "FFMPEG", "MOCK", "OFFLINE"],
            "modes": profiles,
        }

    def enqueue_render(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            profile = str(data.get("render_mode", data.get("profile", "draft")))
            if profile == "draft":
                profile = "draft_720p"
            elif profile == "final":
                profile = "cinema_4k"
            fps = int(data.get("fps", self.project.timeline.fps))
            if fps not in {24, 30, 60}:
                raise ValueError("FPS must be 24, 30, or 60.")
            if profile in {"cinema_4k", "master_8k"}:
                from core.render_modes import validate_render_guards

                guard = validate_render_guards(
                    profile,
                    self.kernel.workspace.root,
                    vram_gb_override=(
                        float(data["vram_gb"])
                        if data.get("vram_gb") is not None
                        else None
                    ),
                )
                if not guard["valid"]:
                    raise ValueError("; ".join(guard["errors"]))
            project_snapshot = self.project.to_dict()
            scene_id = data.get("scene_id")
            if scene_id:
                scene = next(
                    (item for item in self.project.scenes if item.scene_id == scene_id),
                    None,
                )
                if scene is None:
                    raise KeyError(f"Scene not found: {scene_id}")
                shot_ids = {shot.shot_id for shot in scene.shots}
                if not shot_ids:
                    raise ValueError(f"Scene has no shots: {scene_id}")
                project_snapshot["scenes"] = [
                    item
                    for item in project_snapshot["scenes"]
                    if item["scene_id"] == scene_id
                ]
                project_snapshot["timeline"]["shot_order"] = [
                    shot_id
                    for shot_id in self.project.timeline.shot_order
                    if shot_id in shot_ids
                ]
                project_snapshot["timeline"]["audio_cues"] = [
                    cue
                    for cue in project_snapshot["timeline"]["audio_cues"]
                    if not cue.get("shot_id") or cue["shot_id"] in shot_ids
                ]
            render_project = ProjectSpec.from_dict(project_snapshot)
            validation = self.render_engine.validate_project(render_project, profile)
            if not validation["valid"]:
                raise ValueError("; ".join(validation["errors"]))
            resolution = {
                "draft": 1080,
                "final": 2160,
                "draft_720p": 720,
                "cinema_1080p": 1080,
                "cinema_4k": 2160,
                "master_8k": 4320,
                "ai_provider": 1080,
                "hybrid_fallback": 1080,
                "offline_ken_burns": 1080,
            }[profile]
            scene_suffix = (
                "-" + "".join(char if char.isalnum() or char in "-_" else "_" for char in str(scene_id))
                if scene_id
                else ""
            )
            output_path = str(
                data.get("output_path")
                or (
                    self.render_engine.output_dir
                    / f"{self.project.project_id}{scene_suffix}-{profile}.mp4"
                )
            )
            if _is_forbidden_windows_path(output_path):
                raise ValueError("Export path must not use C: or D:; use the configured workspace output directory.")
            if os.name == "nt" and not _is_under_workspace(output_path, self.kernel.workspace.root):
                raise ValueError("Export path must remain under E:\\Salma_Workspace.")
            self.project.export["render_profile"] = profile
            self.project.export["resolution"] = resolution
            self.project.export["output_path"] = output_path
            self.project.timeline.fps = fps
            self._save()
            queued = self.render_queue.enqueue(
                {
                    "project": render_project.to_dict(),
                    "profile": profile,
                    "fps": fps,
                    "output_path": output_path,
                    "chunk_size": int(data.get("chunk_size", 4)),
                    "scene_id": scene_id,
                }
            )
            selected_shots = {
                item.shot_id
                for scene in self.project.scenes
                if not scene_id or scene.scene_id == scene_id
                for item in scene.shots
            }
            for shot in self.project.all_shots():
                if shot.shot_id in selected_shots:
                    shot.render_job_id = queued["job_id"]
            self.project.export.setdefault("render_jobs", []).append(
                {
                    "job_id": queued["job_id"],
                    "profile": profile,
                    "fps": fps,
                    "scene_id": scene_id,
                    "status": queued.get("status", "queued"),
                }
            )
            self._save()
            return queued

    def _run_render_job(
        self,
        payload: dict[str, Any],
        progress: Any,
        cancelled: Any,
    ) -> dict[str, Any]:
        project = ProjectSpec.from_dict(payload["project"])
        try:
            references = self._reference_paths(project)
            result = build_film(
                self.project_path,
                references,
                payload["output_path"],
                ffmpeg_exe=self.render_engine.ffmpeg_path,
                render_mode=payload["profile"],
                project_spec=project.to_dict(),
                fps=payload.get("fps"),
                progress=progress,
                cancelled=cancelled,
                workspace_config=self.kernel.workspace.config_path,
            )
            if not result.get("ok"):
                raise RenderError(
                    result.get("diagnostics", {}).get("error")
                    or result.get("reason", "Render pipeline failed.")
                )
            # The Clean_Core bridge calls the same resumable engine; preserve
            # diagnostics and job identity in the project snapshot.
            project.export["last_pipeline_diagnostics"] = result.get("diagnostics", {})
        except RenderCancelled:
            raise
        except RenderError as exc:
            with self.lock:
                if self.project.project_id == project.project_id:
                    for shot in self.project.all_shots():
                        if shot.render_job_id and shot.render_job_id == payload.get("render_job_id"):
                            shot.errors.append(
                                {"type": type(exc).__name__, "message": str(exc)}
                            )
                    self._save()
            raise
        except Exception as exc:
            raise RenderError(f"Clean_Core render pipeline failed: {exc}") from exc
        with self.lock:
            if self.project.project_id == project.project_id:
                self.project.export["last_render"] = {
                    "status": "complete",
                    "profile": payload["profile"],
                    "output_path": result["output_path"],
                    "job_completed": True,
                }
                self._save()
        return result

    def _reference_paths(self, project: ProjectSpec) -> list[str]:
        latest_assets = {
            asset.asset_id: asset
            for asset in sorted(project.assets, key=lambda item: item.version)
        }
        paths = []
        for shot in project.all_shots():
            for value in [
                shot.start_frame,
                *shot.input_frames,
                *[
                    uri
                    for asset_id in shot.asset_refs
                    if asset_id in latest_assets
                    for uri in [
                        latest_assets[asset_id].views.get("front"),
                        latest_assets[asset_id].uri,
                        *latest_assets[asset_id].views.values(),
                    ]
                ],
            ]:
                path = self.render_engine.resolve_media_path(value)
                if path and path.is_file() and path.suffix.casefold() in {
                    ".jpg", ".jpeg", ".png", ".webp", ".bmp",
                }:
                    paths.append(str(path))
                    break
        return paths

    def create_project(self, data: dict[str, Any]) -> dict[str, Any]:
        scenario = data.get("scenario", "")
        title = data.get("title")
        source_type = data.get("source_type", "markdown")
        with self.lock:
            if source_type == "image":
                if not isinstance(scenario, str) or not scenario.strip():
                    raise ValueError("Image project prompt is required.")
                if not data.get("data_base64"):
                    raise ValueError("A reference image is required.")
                uri = self._save_image(
                    str(data["data_base64"]),
                    str(data.get("mime_type", "")),
                )
                project_title = str(title).strip() if title else "Image film"
                project = self.director.from_markdown(
                    f"# {project_title}\n\n## Visual sequence\n\n"
                    f"### Opening image\n{scenario}",
                    title=project_title,
                )
                registry = AssetsRegistry.from_project(project)
                asset = registry.add(
                    AssetRef(
                        asset_id=new_id("asset"),
                        kind="location",
                        uri=uri,
                        metadata={
                            "name": "Opening reference",
                            "description": scenario.strip(),
                            "mime_type": str(data.get("mime_type", "")),
                            "uploaded": True,
                        },
                    )
                )
                registry.bind("location", asset.asset_id)
                project.assets = registry.all_assets()
                project.asset_bindings = registry.bindings
                shot = project.all_shots()[0]
                shot.mode = "frames_to_video"
                shot.start_frame = uri
                shot.asset_refs = [asset.asset_id]
            elif source_type == "ollama":
                if not isinstance(scenario, str) or not scenario.strip():
                    raise ValueError("A film idea is required for Ollama screenplay generation.")
                image_base64 = data.get("data_base64")
                if image_base64 and not isinstance(image_base64, str):
                    raise ValueError("Image input must be base64 data.")
                project = self.ollama_director.generate_project(
                    scenario,
                    image_base64=image_base64,
                    title=title,
                    target_minutes=int(data.get("target_minutes", 18)),
                )
                if image_base64:
                    uri = self._save_image(
                        image_base64,
                        str(data.get("mime_type", "")),
                    )
                    asset = AssetRef(
                        asset_id=new_id("asset"),
                        kind="location",
                        uri=uri,
                        metadata={
                            "name": "Ollama visual reference",
                            "description": scenario.strip(),
                            "mime_type": str(data.get("mime_type", "")),
                            "uploaded": True,
                        },
                    )
                    registry = AssetsRegistry.from_project(project)
                    registry.add(asset)
                    registry.bind("location", asset.asset_id)
                    project.assets = registry.all_assets()
                    project.asset_bindings = registry.bindings
                    if project.all_shots():
                        project.all_shots()[0].mode = "frames_to_video"
                        project.all_shots()[0].start_frame = uri
                        project.all_shots()[0].asset_refs = [asset.asset_id]
            elif source_type == "json":
                if not isinstance(scenario, str) or not scenario.strip():
                    raise ValueError("Scenario text is required.")
                project = self.director.from_json(scenario)
                if title:
                    project.title = str(title)
            elif source_type == "markdown":
                if not isinstance(scenario, str) or not scenario.strip():
                    raise ValueError("Scenario text is required.")
                project = self.director.from_markdown(scenario, title=title)
            else:
                raise ValueError("source_type must be markdown, json, image, or ollama.")
            if not project.all_shots():
                raise ValueError("Scenario must contain at least one shot.")
            project.provider_settings = dict(self.project.provider_settings)
            self.project = project
            self._ensure_export_defaults()
            self._configure_video_provider()
            report = self.assembler.build(self.project)
            self._save()
            return {"state": self.state(), "build": report}

    def health_check(self) -> dict[str, Any]:
        ollama = self.ollama_director.health()
        comfy = ComfyUIVideoProvider().health()
        audio = self.audio_generator.health()
        ffmpeg = self.render_engine.health()
        kling = KlingVideoProvider().health()
        services = {
            "ollama": ollama,
            "comfyui": comfy,
            "comfyui_wan": self._comfy_provider("comfyui_wan").health(),
            "comfyui_ltx": self._comfy_provider("comfyui_ltx").health(),
            "ffmpeg": ffmpeg,
            "tts": audio["tts"],
            "music": audio["music"],
            "kling": kling,
            "three_d_integrations": self.three_d_adapters.health(),
        }
        services["status"] = (
            "ready"
            if ollama["status"] == "online"
            and comfy["status"] == "online"
            and ffmpeg["status"] == "ready"
            else "degraded"
        )
        services["error_code"] = (
            "HEALTH_OK" if services["status"] == "ready" else "LOCAL_SERVICES_MISSING"
        )
        return services

    def providers_status(self) -> dict[str, Any]:
        registered = self.provider_registry.status()
        current = self.provider_status()
        for key, status in current.items():
            if key in registered:
                registered[key].update(status)
        active = self.project.provider_settings.get("video", "mock")
        return {
            "active_provider": active,
            "providers": registered,
            "ollama": self.ollama_provider.health(),
            "health": self.health_check(),
            "optional_components": optional_component_status(),
        }

    def blender_scene_command(self, data: dict[str, Any]) -> dict[str, Any]:
        command = data.get("scene")
        if not isinstance(command, dict):
            raise ValueError("scene must be an object.")
        return self.three_d_adapters.blender.build_scene(command)

    def blender_room_command(self, data: dict[str, Any]) -> dict[str, Any]:
        command = data.get("room")
        if not isinstance(command, dict):
            raise ValueError("room must be an object.")
        return self.three_d_adapters.blender.build_room(command)

    def polyhaven_search(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.three_d_adapters.polyhaven.search(
            str(data.get("query", "")),
            str(data.get("asset_type", "textures")),
        )

    def polyhaven_download(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.three_d_adapters.polyhaven.download(
            str(data.get("asset_id", "")),
            str(data.get("asset_type", "textures")),
            str(data.get("resolution", "1k")),
            str(data.get("format", "jpg")),
        )

    def hunyuan_image_to_3d(self, data: dict[str, Any]) -> dict[str, Any]:
        asset = self._find_visual_asset(data.get("asset_id"))
        path = self._local_asset_path(asset)
        result = self.three_d_adapters.hunyuan3d.image_to_3d(
            path,
            asset_id=asset.asset_id,
            prompt=str(data.get("prompt", "")),
        )
        asset.metadata["hunyuan3d_job"] = {
            "job_id": result["job_id"],
            "status": result["status"],
            "state": result["state"],
        }
        self._save()
        return {"result": result, "asset": asset.__dict__}

    def unirig_character(self, data: dict[str, Any]) -> dict[str, Any]:
        asset = self._find_visual_asset(data.get("asset_id"), required_kind="character")
        raw_path = data.get("model_path") or asset.metadata.get("model_path")
        if not isinstance(raw_path, str) or not raw_path:
            raise ValueError("A local model_path is required for character auto-rigging.")
        path = Path(raw_path).expanduser().resolve()
        if not path.is_relative_to(self.kernel.workspace.root.resolve()):
            raise ValueError("Character model must be located inside the configured workspace.")
        if path.suffix.casefold() not in {".glb", ".gltf", ".fbx", ".obj", ".blend"}:
            raise ValueError("Character model must be GLB, GLTF, FBX, OBJ, or BLEND.")
        result = self.three_d_adapters.unirig.auto_rig(
            asset.asset_id,
            path,
            rig_type=str(data.get("rig_type", "humanoid")),
        )
        asset.metadata["unirig"] = {
            "job_id": result["job_id"],
            "status": result["status"],
            "state": result["state"],
            "rig_type": result.get("rig_type", data.get("rig_type", "humanoid")),
        }
        self._save()
        return {"result": result, "asset": asset.__dict__}

    def map_anything_reconstruct(self, data: dict[str, Any]) -> dict[str, Any]:
        asset_ids = data.get("asset_ids")
        if not isinstance(asset_ids, list) or not all(
            isinstance(asset_id, str) for asset_id in asset_ids
        ):
            raise ValueError("asset_ids must be an array of visual asset IDs.")
        assets = [self._find_visual_asset(asset_id) for asset_id in asset_ids]
        paths = [self._local_asset_path(asset) for asset in assets]
        result = self.three_d_adapters.map_anything.reconstruct(
            paths,
            unit=str(data.get("unit", "meters")),
            scene_id=str(data.get("scene_id", "")) or None,
        )
        self.project.export.setdefault("3d_reconstructions", []).append(
            {
                "job_id": result["job_id"],
                "scene_id": result.get("scene_id"),
                "status": result["status"],
                "validation_report": result["validation_report"],
            }
        )
        self._save()
        return result

    def _find_visual_asset(
        self,
        asset_id: Any,
        *,
        required_kind: str | None = None,
    ) -> AssetRef:
        if not isinstance(asset_id, str) or not asset_id:
            raise ValueError("asset_id is required.")
        asset = next(
            (item for item in self.project.assets if item.asset_id == asset_id),
            None,
        )
        if asset is None:
            raise KeyError(f"Asset not found: {asset_id}")
        allowed = {required_kind} if required_kind else {"character", "location", "style"}
        if asset.kind not in allowed:
            raise ValueError(f"Asset {asset_id} must have visual kind {sorted(allowed)}.")
        return asset

    def _local_asset_path(self, asset: AssetRef) -> Path:
        sources = [*asset.views.values(), asset.uri]
        for source in sources:
            resolved = self.render_engine.resolve_media_path(source)
            if resolved and resolved.is_file():
                return resolved
        raise ValueError(f"Asset {asset.asset_id} has no readable local image reference.")

    def generate_audio(self, cue_id: str) -> dict[str, Any]:
        with self.lock:
            cue = next(
                (
                    item
                    for item in self.project.timeline.audio_cues
                    if item.cue_id == cue_id
                ),
                None,
            )
            if cue is None:
                raise KeyError(f"Audio cue not found: {cue_id}")
            generated = self.audio_generator.generate(
                cue.kind,
                cue.text or "",
                cue.cue_id,
            )
            asset = AssetRef(
                asset_id=new_id("audio"),
                kind=cue.kind,
                uri=generated["uri"],
                metadata={
                    "name": cue.text or f"{cue.kind} audio",
                    "mime_type": generated["mime_type"],
                    "generated_locally": True,
                },
            )
            self.project.assets.append(asset)
            cue.asset_id = asset.asset_id
            self._save()
            return {"cue": cue.__dict__, "asset": asset.__dict__, "state": self.state()}

    def build_all(self) -> dict[str, Any]:
        with self.lock:
            report = self.assembler.build(self.project)
            self._save()
            return {"build": report, "state": self.state()}

    def produce_film(self) -> dict[str, Any]:
        with self.lock:
            build = self.assembler.build(self.project)
            self._save()
            output_path = str(
                self.project.export.get(
                    "output_path",
                    self.render_engine.output_dir
                    / f"{self.project.project_id}-draft.mp4",
                )
            )
            render = self.assembler.render(
                self.project,
                output_path=output_path,
                dry_run=False,
            )
            self.project.export["last_render"] = {
                "status": (
                    "complete"
                    if render["ok"] and not render["dry_run"]
                    else render.get("reason", "render_plan_ready")
                ),
                "output_path": output_path,
                "dry_run": render["dry_run"],
                "ok": render["ok"],
            }
            self._save()
            return {"build": build, "render": render, "state": self.state()}

    def add_asset(self, data: dict[str, Any]) -> dict[str, Any]:
        role = data.get("role", "character")
        if role not in {
            "character",
            "location",
            "style",
            "dialogue",
            "voiceover",
            "sfx",
            "music",
        }:
            raise ValueError("Unsupported asset type.")
        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Asset name is required.")
        with self.lock:
            matching_asset = next(
                (
                    asset
                    for asset in reversed(self.project.assets)
                    if asset.kind == role
                    and asset.metadata.get("name", "").casefold()
                    == name.strip().casefold()
                ),
                None,
            )
            asset_id = matching_asset.asset_id if matching_asset else new_id("asset")
            uri = str(data.get("uri") or "") or None
            metadata = {
                "name": name.strip(),
                "description": str(data.get("description", "")).strip(),
            }
            views: dict[str, str] = {}
            view_mime_types: dict[str, str] = {}
            if data.get("views_base64"):
                if role not in {"character", "location", "style"}:
                    raise ValueError("Reference image views require a visual asset type.")
                view_data = data["views_base64"]
                if not isinstance(view_data, dict):
                    raise ValueError("views_base64 must be an object.")
                allowed_views = {"front", "side", "expressions", "outfits"}
                unknown_views = set(view_data) - allowed_views
                if unknown_views:
                    raise ValueError(
                        "Unsupported reference views: "
                        + ", ".join(sorted(unknown_views))
                    )
                mime_types = data.get("view_mime_types", {})
                if not isinstance(mime_types, dict):
                    raise ValueError("view_mime_types must be an object.")
                for view_name, encoded in view_data.items():
                    mime_type = str(mime_types.get(view_name, ""))
                    views[view_name] = self._save_image(str(encoded), mime_type)
                    view_mime_types[view_name] = mime_type
                uri = views.get("front") or next(iter(views.values()), uri)
                metadata["view_mime_types"] = view_mime_types
                metadata["uploaded"] = True
            if data.get("mime_type"):
                metadata["mime_type"] = data["mime_type"]
            if data.get("data_base64"):
                if role not in {"character", "location", "style"}:
                    raise ValueError("Reference image uploads require a visual asset type.")
                if views:
                    raise ValueError("Use either a single image or multi-view images, not both.")
                uri = self._save_image(
                    data["data_base64"], str(data.get("mime_type", ""))
                )
                metadata["uploaded"] = True
                views["front"] = uri
                view_mime_types["front"] = str(data.get("mime_type", ""))
                metadata["view_mime_types"] = view_mime_types
            asset = AssetRef(
                asset_id=asset_id,
                kind=role,
                uri=uri,
                metadata=metadata,
                tags=[str(tag) for tag in data.get("tags", [])],
                views=views,
            )
            registry = AssetsRegistry.from_project(self.project)
            asset = registry.add(asset)
            if role in {"character", "location", "style"}:
                registry.bind(role, asset.asset_id)
            self.project.assets = registry.all_assets()
            self.project.asset_bindings = registry.bindings
            self._save()
            return {"asset": asset.__dict__, "state": self.state()}

    def update_style(self, data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get("name", self.project.style.name))
        overrides = {key: value for key, value in data.items() if key != "name"}
        with self.lock:
            if name in STYLE_PRESETS:
                self.project.style = style_spec(name, overrides or None)
            else:
                self.project.style = StyleSpec(
                    **{**self.project.style.__dict__, **overrides, "name": name}
                )
            self._save()
            return self.state()

    def update_provider_settings(self, data: dict[str, Any]) -> dict[str, Any]:
        allowed_by_kind = {
            "video": {"mock", "dry_run", "kling", "wan", "veo", "local", "comfyui", "comfyui_wan", "comfyui_ltx", "ffmpeg_image_motion"},
            "image": {"mock", "dry_run", "kling", "wan", "local"},
            "audio": {"mock", "dry_run", "audio_local", "local"},
        }
        with self.lock:
            settings = dict(self.project.provider_settings)
            for kind in ("video", "image", "audio"):
                if kind in data:
                    provider = str(data[kind])
                    if provider not in allowed_by_kind[kind]:
                        raise ValueError(f"Unsupported {kind} provider: {provider}")
                    settings[kind] = provider
            if "routing" in data:
                if not isinstance(data["routing"], dict):
                    raise ValueError("routing must be an object.")
                valid_modes = {
                    "text_to_video",
                    "frames_to_video",
                    "references_to_video",
                    "video_to_video",
                    "extend",
                }
                routing = {
                    str(mode): str(provider)
                    for mode, provider in data["routing"].items()
                }
                unknown_modes = set(routing) - valid_modes - {"default"}
                if unknown_modes:
                    raise ValueError(
                        "Unsupported routing modes: "
                        + ", ".join(sorted(unknown_modes))
                    )
                valid_providers = {
                    "mock",
                    "dry_run",
                    "kling",
                    "wan",
                    "veo",
                    "local",
                    "comfyui",
                    "comfyui_wan",
                    "comfyui_ltx",
                    "ffmpeg_image_motion",
                }
                unknown_providers = set(routing.values()) - valid_providers
                if unknown_providers:
                    raise ValueError(
                        "Unsupported routing providers: "
                        + ", ".join(sorted(unknown_providers))
                    )
                settings["routing"] = routing
            self.project.provider_settings = settings
            self._configure_video_provider()
            self._save()
            return self.state()

    def provider_status(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "mock": {
                "label": "Deterministic mock",
                "active": self.project.provider_settings.get("video") == "mock",
                "ready": True,
            },
            "dry_run": {
                "label": "Dry run",
                "active": self.project.provider_settings.get("video") == "dry_run",
                "ready": True,
            },
            "ffmpeg_image_motion": {
                "label": "FFmpeg reference-image motion",
                "active": self.project.provider_settings.get("video") == "ffmpeg_image_motion",
                "credential_present": False,
                "endpoint_present": False,
                "adapter_ready": self.render_engine.health()["status"] == "ready",
                "generates_mp4": self.render_engine.health()["status"] == "ready",
                "capabilities": {
                    "text_to_video": False,
                    "frames_to_video": True,
                    "references_to_video": True,
                    "video_to_video": False,
                    "extend": False,
                    "method": "Ken Burns motion from user-provided stills; not AI video synthesis",
                },
            },
        }
        for key, template in PROVIDER_TEMPLATES.items():
            endpoint_env = template["endpoint_env"]
            if key.startswith("comfyui"):
                comfy = self._comfy_provider(key)
                result[key] = {
                    **template,
                    "active": self.project.provider_settings.get("video") == key,
                    "credential_present": False,
                    "endpoint_present": bool(os.environ.get(endpoint_env)),
                    "workflow_configured": comfy.workflow_path.is_file(),
                    "input_mapping_configured": "prompt" in comfy.input_map,
                    "modes": sorted(comfy.supported_modes),
                    "adapter_ready": (
                        comfy.workflow_path.is_file()
                        and "prompt" in comfy.input_map
                        and bool(comfy.supported_modes)
                    ),
                    "state": (
                        "local_ready"
                        if comfy.workflow_path.is_file()
                        and "prompt" in comfy.input_map
                        and bool(comfy.supported_modes)
                        else "dry_run_only"
                    ),
                }
                continue
            if key == "kling":
                kling = KlingVideoProvider()
                kling_health = kling.health()
                result[key] = {
                    **template,
                    "active": key in self.project.provider_settings.values(),
                    "credential_present": bool(os.environ.get(template["credential_env"], "").strip()),
                    "endpoint_present": bool(kling.endpoint),
                    "adapter_ready": bool(kling.endpoint),
                    "fallback_provider": "ffmpeg_image_motion",
                    "fallback_available": self.render_engine.health()["status"] == "ready",
                    "health": kling_health,
                    "state": kling_health["state"],
                    "capabilities": {
                        "text_to_video": bool(kling.endpoint),
                        "frames_to_video": bool(kling.endpoint),
                        "references_to_video": bool(kling.endpoint),
                        "video_to_video": bool(kling.endpoint),
                        "extend": bool(kling.endpoint),
                        "method": "Kling-compatible HTTP contract; model availability is not assumed",
                    },
                }
                continue
            result[key] = {
                **template,
                "active": key in self.project.provider_settings.values(),
                "credential_present": bool(os.environ.get(template["credential_env"])),
                "endpoint_present": bool(os.environ.get(endpoint_env)),
                "adapter_ready": bool(os.environ.get(endpoint_env)),
                "fallback_provider": "ffmpeg_image_motion",
                "fallback_available": self.render_engine.health()["status"] == "ready",
                "state": (
                    "http_provider"
                    if os.environ.get(endpoint_env, "").strip()
                    else "dry_run_only"
                ),
            }
        return result

    def export_render(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            resolution = int(data.get("resolution", self.project.export.get("resolution", 1080)))
            if resolution not in {720, 1080, 2160, 4320}:
                raise ValueError("Resolution must be 720, 1080, 2160, or 4320.")
            current = self.project.timeline
            self.project.timeline = Timeline(
                shot_order=current.shot_order,
                audio_cues=current.audio_cues,
                aspect_ratio=data.get("aspect_ratio", current.aspect_ratio),
                fps=int(data.get("fps", current.fps)),
                upscale=data.get("upscale", current.upscale) or None,
            )
            self.project.export["resolution"] = resolution
            output_path = str(
                data.get("output_path")
                or self.project.export.get("output_path")
                or (
                    self.render_engine.output_dir
                    / f"{self.project.project_id}-draft.mp4"
                )
            )
            self.project.export["output_path"] = output_path
            self.project.export["subtitle_path"] = str(
                Path(output_path).with_suffix(".srt")
            )
            self.project.timeline.__post_init__()
            self._save()
            result = self.assembler.render(
                self.project,
                output_path=output_path,
                dry_run=bool(data.get("dry_run", False)),
                scene_id=data.get("scene_id") or None,
                shot_ids=(
                    data["shot_ids"]
                    if isinstance(data.get("shot_ids"), list)
                    else None
                ),
            )
            self.project.export["last_render"] = {
                "status": (
                    "complete"
                    if result["ok"] and not result["dry_run"]
                    else "dry_run"
                    if result["ok"]
                    else result.get("reason", "failed")
                ),
                "output_path": output_path,
                "dry_run": result["dry_run"],
                "ok": result["ok"],
            }
            self._save()
            return result

    def build_scene(self, scene_id: str) -> dict[str, Any]:
        with self.lock:
            report = self.assembler.build(self.project, scene_id=scene_id)
            self._save()
            return {"build": report, "state": self.state()}

    def delete_asset(self, asset_id: str) -> dict[str, Any]:
        with self.lock:
            referenced_by = [
                shot.shot_id
                for shot in self.project.all_shots()
                if asset_id in shot.asset_refs
            ]
            if asset_id in self.project.style.asset_refs:
                referenced_by.append("project style")
            referenced_by.extend(
                cue.cue_id
                for cue in self.project.timeline.audio_cues
                if cue.asset_id == asset_id
            )
            if referenced_by:
                raise ValueError(
                    "Asset is still referenced by: " + ", ".join(referenced_by)
                )
            if not any(asset.asset_id == asset_id for asset in self.project.assets):
                raise KeyError(f"Asset not found: {asset_id}")
            self.project.assets = [
                asset for asset in self.project.assets if asset.asset_id != asset_id
            ]
            for role in list(self.project.asset_bindings):
                self.project.asset_bindings[role] = [
                    item
                    for item in self.project.asset_bindings[role]
                    if item != asset_id
                ]
            self._save()
            return self.state()

    def patch_shot(self, shot_id: str, data: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            changes = dict(data)
            if "asset_refs" in changes:
                if not isinstance(changes["asset_refs"], list):
                    raise ValueError("asset_refs must be an array.")
                known_ids = {asset.asset_id for asset in self.project.assets}
                missing = set(changes["asset_refs"]) - known_ids
                if missing:
                    raise ValueError(f"Unknown assets: {', '.join(sorted(missing))}")
            shot = self.assembler.patch_shot(self.project, shot_id, changes)
            self._save()
            return {"shot": shot.__dict__, "state": self.state()}

    def regenerate(self, shot_id: str) -> dict[str, Any]:
        with self.lock:
            shot = self.project.find_shot(shot_id)
            shot.status = "needs_regen"
            report = self.assembler.build(self.project)
            self._save()
            return {"shot": shot.__dict__, "build": report, "state": self.state()}

    def restore_variant(self, shot_id: str, variant_index: int) -> dict[str, Any]:
        with self.lock:
            shot = self.project.find_shot(shot_id)
            if variant_index < 0 or variant_index >= len(shot.variants):
                raise KeyError("Shot variant not found.")
            snapshot = dict(shot.variants[variant_index])
            audio_snapshot = snapshot.pop("audio_cues", [])
            asset_snapshots = snapshot.pop("asset_snapshots", [])
            snapshot.pop("variants", None)
            snapshot.pop("shot_id", None)
            snapshot.pop("_variant_id", None)
            snapshot.pop("_parent_variant_id", None)
            candidate = type(shot)(shot_id=shot.shot_id, **snapshot)
            candidate.status = "needs_regen"
            candidate.errors = []
            current_snapshot = snapshot_shot_variant(self.project, shot)
            replaced_cue_ids = {
                cue["cue_id"]
                for cue in [*current_snapshot.get("audio_cues", []), *audio_snapshot]
            }
            restored_audio = [AudioCue(**cue) for cue in audio_snapshot]
            conflicting_ids = {
                cue.cue_id
                for cue in restored_audio
                if any(
                    current.cue_id == cue.cue_id
                    and current.cue_id not in replaced_cue_ids
                    for current in self.project.timeline.audio_cues
                )
            }
            if conflicting_ids:
                raise ValueError(
                    "Variant audio cue IDs conflict with current cues: "
                    + ", ".join(sorted(conflicting_ids))
                )
            registry = AssetsRegistry.from_project(self.project)
            for asset_data in asset_snapshots:
                registry.add(AssetRef(**asset_data))
            registry.apply_to_project(self.project)
            shot.variants.append(current_snapshot)
            self.project.timeline.audio_cues = [
                cue
                for cue in self.project.timeline.audio_cues
                if cue.cue_id not in replaced_cue_ids
            ] + restored_audio
            for field_name in (
                "prompt",
                "duration_sec",
                "mode",
                "asset_refs",
                "input_frames",
                "start_frame",
                "end_frame",
                "source_video",
                "generation_params",
                "output_uri",
                "warnings",
                "job_id",
                "batch_id",
                "last_provider",
            ):
                setattr(shot, field_name, getattr(candidate, field_name))
            shot.status = candidate.status
            shot.errors = candidate.errors
            self._save()
            return {"shot": shot.__dict__, "state": self.state()}

    def lock_shot(self, shot_id: str, locked: bool) -> dict[str, Any]:
        with self.lock:
            shot = self.project.find_shot(shot_id)
            shot.status = "locked" if locked else "needs_regen"
            self._save()
            return {"shot": shot.__dict__, "state": self.state()}

    def extend_shot(self, shot_id: str, seconds: float) -> dict[str, Any]:
        with self.lock:
            shot = self.assembler.extend_shot(self.project, shot_id, seconds)
            report = self.assembler.build(self.project)
            self._save()
            return {"shot": shot.__dict__, "build": report, "state": self.state()}

    def generate_shot_variations(
        self, shot_id: str, count: int = 3
    ) -> dict[str, Any]:
        with self.lock:
            variations = self.assembler.generate_variations(
                self.project, shot_id, count
            )
            self._save()
            return {
                "shot_id": shot_id,
                "variations": variations,
                "state": self.state(),
            }

    def add_audio(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            cue = AudioCue(
                cue_id=new_id("audio"),
                kind=str(data.get("kind", "")),
                asset_id=data.get("asset_id") or None,
                start_sec=float(data.get("start_sec", 0)),
                duration_sec=(
                    float(data["duration_sec"])
                    if data.get("duration_sec") is not None
                    else None
                ),
                offset_sec=float(data.get("offset_sec", 0)),
                gain_db=float(data.get("gain_db", 0)),
                text=str(data.get("text", "")).strip() or None,
                shot_id=str(data.get("shot_id", "")).strip() or None,
            )
            if cue.asset_id and not any(
                asset.asset_id == cue.asset_id for asset in self.project.assets
            ):
                raise ValueError(f"Unknown audio asset: {cue.asset_id}")
            self.project.timeline.audio_cues.append(cue)
            self._save()
            return {"cue": cue.__dict__, "state": self.state()}

    def delete_audio(self, cue_id: str) -> dict[str, Any]:
        with self.lock:
            cues = self.project.timeline.audio_cues
            if not any(cue.cue_id == cue_id for cue in cues):
                raise KeyError(f"Audio cue not found: {cue_id}")
            self.project.timeline.audio_cues = [
                cue for cue in cues if cue.cue_id != cue_id
            ]
            self._save()
            return self.state()

    def patch_audio(self, cue_id: str, data: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "kind",
            "asset_id",
            "start_sec",
            "duration_sec",
            "offset_sec",
            "gain_db",
            "text",
            "shot_id",
        }
        unknown = set(data) - allowed
        if unknown:
            raise ValueError(f"Unsupported audio fields: {', '.join(sorted(unknown))}")
        with self.lock:
            try:
                index = next(
                    index
                    for index, cue in enumerate(self.project.timeline.audio_cues)
                    if cue.cue_id == cue_id
                )
            except StopIteration as exc:
                raise KeyError(f"Audio cue not found: {cue_id}") from exc
            current = self.project.timeline.audio_cues[index]
            updated = AudioCue(
                **{**current.__dict__, **data}
            )
            if updated.asset_id and not any(
                asset.asset_id == updated.asset_id for asset in self.project.assets
            ):
                raise ValueError(f"Unknown audio asset: {updated.asset_id}")
            self.project.timeline.audio_cues[index] = updated
            self._save()
            return {"cue": updated.__dict__, "state": self.state()}

    def update_export(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            current = self.project.timeline
            timeline = Timeline(
                shot_order=current.shot_order,
                audio_cues=current.audio_cues,
                aspect_ratio=data.get("aspect_ratio", current.aspect_ratio),
                fps=int(data.get("fps", current.fps)),
                upscale=data.get("upscale", current.upscale) or None,
            )
            if "resolution" in data:
                resolution = int(data["resolution"])
                if resolution not in {720, 1080, 2160, 4320}:
                    raise ValueError("Resolution must be 720, 1080, 2160, or 4320.")
                self.project.export["resolution"] = resolution
            if "output_path" in data:
                self.project.export["output_path"] = str(data["output_path"])
            if "render_profile" in data:
                self.project.export["render_profile"] = str(data["render_profile"])
            self.project.timeline = timeline
            self._save()
            return self.state()

    def _configure_video_provider(self) -> None:
        selected = self.project.provider_settings.get("video", "mock")
        provider_map = {
            "mock": MockVideoProvider(),
            "dry_run": DryRunVideoProvider(),
            "ffmpeg_image_motion": self.provider_registry.get("ffmpeg_image_motion"),
        }
        for key, template in PROVIDER_TEMPLATES.items():
            if key == "audio_local":
                continue
            if key.startswith("comfyui"):
                provider_map[key] = self._comfy_provider(
                    key,
                    on_job_submitted=self._on_comfy_job_submitted,
                )
            elif key == "kling":
                kling = KlingVideoProvider()
                if kling.endpoint:
                    provider_map[key] = kling
                else:
                    provider_map[key] = UnavailableVideoProvider(
                        template["label"], template["credential_env"]
                    )
            else:
                endpoint_env = template["endpoint_env"]
                if os.environ.get(endpoint_env, "").strip():
                    provider_map[key] = HTTPVideoProvider(
                        template["label"],
                        endpoint_env,
                        template["api_key_env"],
                    )
                else:
                    provider_map[key] = UnavailableVideoProvider(
                        template["label"], template["credential_env"]
                    )
            if key in {"comfyui", "comfyui_wan", "comfyui_ltx", "kling", "wan", "veo", "local"}:
                provider_map[key] = FallbackVideoProvider(
                    provider_map[key],
                    self.provider_registry.get("ffmpeg_image_motion"),
                )

        if selected in provider_map:
            default_provider = provider_map[selected]
        else:
            default_provider = UnavailableVideoProvider(
                f"Unknown video provider '{selected}'",
                "provider_settings.video",
            )

        routing = self.project.provider_settings.get("routing")
        if isinstance(routing, dict) and routing:
            per_shot = PerShotProviderRouter(
                providers=provider_map,
                routes=routing,
            )
            per_shot.default_provider = str(routing.get("default", selected))
            self.assembler.router = per_shot
        else:
            self.assembler.router = GenerationRouter(default_provider)

    def _comfy_provider(self, key: str, **kwargs: Any) -> ComfyUIVideoProvider:
        template = PROVIDER_TEMPLATES[key]
        return ComfyUIVideoProvider(
            provider_name=key,
            workflow_env=template.get("workflow_env", "SALMA_COMFYUI_WORKFLOW"),
            input_map_env=template.get("input_map_env", "SALMA_COMFYUI_INPUT_MAP"),
            modes_env=template.get("modes_env", "SALMA_COMFYUI_MODES"),
            on_job_submitted=kwargs.get("on_job_submitted"),
        )

    def _on_comfy_job_submitted(self, job_id: str, request: Any) -> None:
        with self.lock:
            shot = self.project.find_shot(request.shot_id)
            shot.job_id = job_id
            shot.last_provider = "comfyui"
            self._save()

    def _save_image(self, encoded: str, mime_type: str) -> str:
        if mime_type not in IMAGE_SIGNATURES:
            raise ValueError("Only PNG, JPEG, and WebP reference images are accepted.")
        if len(encoded) > 7_000_000:
            raise ValueError("Image exceeds the 5 MB upload limit.")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Invalid base64 image data.") from exc
        signature = IMAGE_SIGNATURES[mime_type]
        if not raw.startswith(signature) or len(raw) > 5_000_000:
            raise ValueError(
                "Image content does not match the declared type or exceeds 5 MB."
            )
        if mime_type == "image/webp" and raw[8:12] != b"WEBP":
            raise ValueError("Invalid WebP image.")
        asset_dir = self.project_path.with_suffix("").parent / (
            self.project_path.stem + "_assets"
        )
        asset_dir.mkdir(parents=True, exist_ok=True)
        extension = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
        }[mime_type]
        target = asset_dir / f"{new_id('reference')}{extension}"
        target.write_bytes(raw)
        return str(target.resolve())

    def _save(self) -> None:
        save_project(self.project, self.project_path)


def _is_forbidden_windows_path(value: str | Path) -> bool:
    return PureWindowsPath(str(value)).drive.lower() in {"c:", "d:"}


def _is_under_workspace(value: str | Path, workspace: str | Path) -> bool:
    requested = PureWindowsPath(str(value))
    root = PureWindowsPath(str(workspace))
    if not requested.drive or requested.drive.lower() != root.drive.lower():
        return False
    try:
        requested.relative_to(root)
    except ValueError:
        return False
    return True


def _storyboard_html(project: ProjectSpec) -> str:
    scenes = []
    for scene_index, scene in enumerate(project.scenes, 1):
        shots = []
        for shot_index, shot in enumerate(scene.shots, 1):
            params = shot.generation_params
            details = " · ".join(
                escape(str(value))
                for value in (
                    params.get("camera_motion", project.style.camera_motion),
                    params.get("lighting", project.style.lighting),
                    params.get("color_grading", project.style.color_grading),
                )
                if value
            )
            shots.append(
                f'<article class="panel"><header>Panel {shot_index:02d} · '
                f'{escape(shot.status.replace("_", " "))} · '
                f'{shot.duration_sec:g}s</header><p>{escape(shot.prompt)}</p>'
                f'<small>{details}</small></article>'
            )
        scenes.append(
            f'<section><h2>Chapter {scene_index:02d} · {escape(scene.title)}</h2>'
            f'<p class="description">{escape(scene.description)}</p>'
            f'<div class="grid">{"".join(shots)}</div></section>'
        )
    style_label = escape(project.style.name)
    title = escape(project.title)
    return (
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
        f"<title>{title} — Storyboard</title><style>"
        "body{font:15px/1.5 system-ui,sans-serif;max-width:1100px;margin:40px auto;"
        "padding:0 24px;color:#191919}h1{font-size:30px}h2{border-bottom:2px solid "
        "#222;padding-bottom:8px}section{margin:34px 0;break-inside:avoid}.description,"
        "small{color:#555}.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}"
        ".panel{min-height:155px;border:2px solid #222;padding:14px;break-inside:avoid}"
        ".panel header{font-size:12px;text-transform:uppercase;letter-spacing:.08em;"
        "border-bottom:1px solid #aaa;padding-bottom:7px}.panel p{font-size:18px}"
        "@media print{body{margin:12mm;max-width:none}.grid{grid-template-columns:repeat(2,1fr)}}"
        "</style><body>"
        f"<h1>{title}</h1><p>Style: {style_label} · "
        f"{project.timeline.aspect_ratio} · {project.timeline.fps} fps</p>"
        f'{"".join(scenes)}</body></html>'
    )


def make_handler(app: StudioApplication) -> type[BaseHTTPRequestHandler]:
    class StudioHandler(BaseHTTPRequestHandler):
        server_version = "SalmaVideoStudio/1.0"

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in {"/health", "/api/health"}:
                self._json(HTTPStatus.OK, app.health_check())
                return
            if path == "/api/bridge/status":
                from urllib.parse import urlsplit
                qs = parse_qs(urlsplit(self.path).query)
                preset_name = (qs.get("preset_name") or ["cinema_1080p"])[0]
                try:
                    fps = int((qs.get("fps") or ["24"])[0])
                except ValueError:
                    fps = 24
                self._json(HTTPStatus.OK, serialize_bridge_status(preset_name=preset_name, fps=fps))
                return
            if path == "/api/providers/status":
                self._json(HTTPStatus.OK, app.providers_status())
                return
            if path == "/api/3d/capabilities":
                self._json(
                    HTTPStatus.OK,
                    {
                        "capabilities": app.three_d_adapters.capabilities(),
                        "health": app.three_d_adapters.health(),
                    },
                )
                return
            if path == "/api/render-modes":
                self._json(HTTPStatus.OK, app.render_modes_status())
                return
            if path == "/api/devtools/status":
                self._json(HTTPStatus.OK, capability_report())
                return
            if path == "/api/state":
                self._json(HTTPStatus.OK, app.state())
                return
            if path == "/api/project/graph":
                graph = SceneGraph.from_project(app.project)
                self._json(
                    HTTPStatus.OK,
                    {"graph": graph.to_dict(), "errors": graph.validate()},
                )
                return
            if path == "/api/project/spec":
                try:
                    self._json(HTTPStatus.OK, app.production_spec())
                except ValueError as exc:
                    self._json(
                        HTTPStatus.UNPROCESSABLE_ENTITY,
                        {"error_code": "PROJECT_SCHEMA_INVALID", "error": str(exc)},
                    )
                return
            if path == "/api/render/validate":
                result = app.validate_render()
                self._json(
                    HTTPStatus.OK if result["valid"] else HTTPStatus.UNPROCESSABLE_ENTITY,
                    {
                        **result,
                        "error_code": "RENDER_READY" if result["valid"] else "RENDER_NOT_READY",
                    },
                )
                return
            if path == "/api/render-jobs":
                self._json(HTTPStatus.OK, {"jobs": app.render_queue.list()})
                return
            if path.startswith("/api/render-jobs/"):
                job_id = unquote(path[len("/api/render-jobs/") :].strip("/"))
                try:
                    self._json(HTTPStatus.OK, app.render_queue.get(job_id))
                except KeyError as exc:
                    self._json(HTTPStatus.NOT_FOUND, {"error_code": "JOB_NOT_FOUND", "error": str(exc)})
                return
            if path == "/api/validate":
                errors = app.project.validate()
                self._json(
                    HTTPStatus.OK,
                    {"valid": not errors, "errors": errors},
                )
                return
            if path == "/api/render-plan":
                self._json(HTTPStatus.OK, app.state()["render_plan"])
                return
            if path.startswith("/api/assets/") and "/view/" in path:
                asset_part, view_name = path[len("/api/assets/") :].split(
                    "/view/", 1
                )
                asset_id = unquote(asset_part.strip("/"))
                view_name = unquote(view_name.strip("/"))
                assets = [
                    asset for asset in app.project.assets if asset.asset_id == asset_id
                ]
                if not assets:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Asset not found."})
                    return
                asset = max(assets, key=lambda item: item.version)
                path_on_disk = Path(asset.views.get(view_name, ""))
                asset_root = (
                    app.project_path.with_suffix("").parent
                    / f"{app.project_path.stem}_assets"
                ).resolve()
                try:
                    path_on_disk.resolve().relative_to(asset_root)
                except ValueError:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Reference view not found."})
                    return
                if not path_on_disk.is_file():
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Reference view not found."})
                    return
                payload = path_on_disk.read_bytes()
                mime_type = asset.metadata.get("view_mime_types", {}).get(
                    view_name, "application/octet-stream"
                )
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", str(mime_type))
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(payload)
                return
            if path.startswith("/api/assets/") and path.endswith("/image"):
                asset_id = unquote(path[len("/api/assets/") : -len("/image")].strip("/"))
                assets = [
                    asset for asset in app.project.assets if asset.asset_id == asset_id
                ]
                if not assets:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Asset not found."})
                    return
                asset = max(assets, key=lambda item: item.version)
                path_on_disk = Path(asset.uri or "")
                asset_root = (
                    app.project_path.with_suffix("").parent
                    / f"{app.project_path.stem}_assets"
                ).resolve()
                try:
                    path_on_disk.resolve().relative_to(asset_root)
                except ValueError:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Uploaded image not found."})
                    return
                if not path_on_disk.is_file():
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Uploaded image not found."})
                    return
                payload = path_on_disk.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header(
                    "Content-Type",
                    str(asset.metadata.get("mime_type", "application/octet-stream")),
                )
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(payload)
                return
            if path.startswith("/api/shots/") and "/variants/" in path and path.endswith("/preview"):
                shot_part, variant_part = path[len("/api/shots/") : -len("/preview")].split("/variants/", 1)
                try:
                    shot = app.project.find_shot(unquote(shot_part))
                    variant = shot.variants[int(variant_part)]
                except (KeyError, IndexError, ValueError):
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Shot variant not found."})
                    return
                uri = variant.get("output_uri")
                if not uri or uri.startswith("mock://"):
                    self._json(
                        HTTPStatus.NOT_FOUND,
                        {"error": "Mock output has no playable video file."},
                    )
                    return
                if uri.startswith(("http://", "https://")):
                    self.send_response(HTTPStatus.FOUND)
                    self.send_header("Location", uri)
                    self.end_headers()
                    return
                media_path = Path(unquote(urlparse(uri).path) if uri.startswith("file://") else uri)
                if not media_path.is_file():
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Shot variant video file not found."})
                    return
                self._video_file(media_path)
                return
            if path.startswith("/api/shots/") and path.endswith("/preview"):
                shot_id = unquote(
                    path[len("/api/shots/") : -len("/preview")].strip("/")
                )
                try:
                    uri = app.project.find_shot(shot_id).output_uri
                except KeyError:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Shot not found."})
                    return
                if not uri or uri.startswith("mock://"):
                    self._json(
                        HTTPStatus.NOT_FOUND,
                        {"error": "Mock output has no playable video file."},
                    )
                    return
                if uri.startswith(("http://", "https://")):
                    self.send_response(HTTPStatus.FOUND)
                    self.send_header("Location", uri)
                    self.end_headers()
                    return
                media_path = Path(unquote(urlparse(uri).path) if uri.startswith("file://") else uri)
                if not media_path.is_file():
                    self._json(HTTPStatus.NOT_FOUND, {"error": "Shot video file not found."})
                    return
                self._video_file(media_path)
                return
            if path == "/api/rendered-video":
                output_path = Path(
                    app.project.export.get(
                        "output_path",
                        app.render_engine.output_dir
                        / f"{app.project.project_id}-draft.mp4",
                    )
                )
                if not output_path.is_file():
                    self._json(
                        HTTPStatus.NOT_FOUND,
                        {"error": "No rendered video is available yet."},
                    )
                    return
                self._video_file(output_path)
                return
            if path == "/api/render-plan/download":
                payload = json.dumps(
                    app.state()["render_plan"], ensure_ascii=False, indent=2
                ).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header(
                    "Content-Disposition",
                    'attachment; filename="salma-render-plan.json"',
                )
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            if path == "/api/storyboard/download":
                payload = _storyboard_html(app.project).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header(
                    "Content-Disposition",
                    'attachment; filename="salma-storyboard.html"',
                )
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            if path == "/api/render-plan/script":
                payload = app.assembler.export_script(app.project).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/x-shellscript; charset=utf-8")
                self.send_header(
                    "Content-Disposition",
                    'attachment; filename="salma-render.sh"',
                )
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            if path.startswith("/api/"):
                self._json(HTTPStatus.NOT_FOUND, {"error": "API route not found."})
                return
            self._static(path)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                data = self._body()
                if path == "/api/project":
                    result = app.create_project(data)
                elif path == "/api/project/spec":
                    result = app.import_production_spec(data)
                elif path == "/api/assets/import-workspace":
                    result = app.import_workspace_assets(data.get("manifest_path"))
                elif path == "/api/render/validate":
                    result = app.render_engine.validate_project(
                        app.project, str(data.get("profile", "draft"))
                    )
                    if not result["valid"]:
                        self._json(
                            HTTPStatus.UNPROCESSABLE_ENTITY,
                            {
                                **result,
                                "error_code": "RENDER_NOT_READY",
                                "error": "; ".join(result["errors"]),
                            },
                        )
                        return
                elif path == "/api/render-jobs":
                    result = app.enqueue_render(data)
                elif path.startswith("/api/render-jobs/") and path.endswith("/cancel"):
                    job_id = unquote(path[len("/api/render-jobs/") : -len("/cancel")].strip("/"))
                    result = app.render_queue.cancel(job_id)
                elif path.startswith("/api/render-jobs/") and path.endswith("/retry"):
                    job_id = unquote(path[len("/api/render-jobs/") : -len("/retry")].strip("/"))
                    result = app.render_queue.retry(job_id)
                elif path == "/api/director/generate":
                    result = app.create_project({**data, "source_type": "ollama"})
                elif path == "/api/project/build":
                    result = app.build_all()
                elif path == "/api/project/produce":
                    result = app.produce_film()
                elif path == "/api/assets":
                    result = app.add_asset(data)
                elif path == "/api/audio":
                    result = app.add_audio(data)
                elif path == "/api/export":
                    result = app.update_export(data)
                elif path == "/api/bridge/generate-film":
                    payload = dict(data or {})
                    if not payload.get("reference_images"):
                        ref_dir = Path(payload.get("workspace_root") or r"E:\Salma_Workspace") / "assets" / "references"
                        if ref_dir.exists():
                            auto_refs = [
                                str(f)
                                for f in sorted(ref_dir.rglob("*"))
                                if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
                            ]
                            if auto_refs:
                                payload["reference_images"] = auto_refs
                    try:
                        result = run_one_click_bridge_for_ui(payload)
                        self._json(HTTPStatus.OK, result)
                    except (RuntimeError, ValueError) as exc:
                        self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return
                elif path == "/api/export/render":
                    result = app.export_render(data)
                elif path == "/api/style":
                    result = app.update_style(data)
                elif path == "/api/providers":
                    result = app.update_provider_settings(data)
                elif path == "/api/3d/blender/scene":
                    result = app.blender_scene_command(data)
                elif path == "/api/3d/blender/room":
                    result = app.blender_room_command(data)
                elif path == "/api/3d/polyhaven/search":
                    result = app.polyhaven_search(data)
                elif path == "/api/3d/polyhaven/download":
                    result = app.polyhaven_download(data)
                elif path == "/api/3d/hunyuan3d/image-to-3d":
                    result = app.hunyuan_image_to_3d(data)
                elif path == "/api/3d/unirig/auto-rig":
                    result = app.unirig_character(data)
                elif path == "/api/3d/map-anything/reconstruct":
                    result = app.map_anything_reconstruct(data)
                elif path.startswith("/api/shots/") and path.endswith("/patch"):
                    shot_id = unquote(path[len("/api/shots/") : -len("/patch")].strip("/"))
                    result = app.patch_shot(shot_id, data)
                elif path.startswith("/api/shots/") and path.endswith("/regenerate"):
                    shot_id = unquote(
                        path[len("/api/shots/") : -len("/regenerate")].strip("/")
                    )
                    result = app.regenerate(shot_id)
                elif path.startswith("/api/shots/") and path.endswith("/variations"):
                    shot_id = unquote(
                        path[len("/api/shots/") : -len("/variations")].strip("/")
                    )
                    result = app.generate_shot_variations(
                        shot_id, int(data.get("count", 3))
                    )
                elif path.startswith("/api/shots/") and path.endswith("/extend"):
                    shot_id = unquote(path[len("/api/shots/") : -len("/extend")].strip("/"))
                    result = app.extend_shot(shot_id, float(data.get("seconds", 0)))
                elif path.startswith("/api/shots/") and path.endswith("/lock"):
                    shot_id = unquote(path[len("/api/shots/") : -len("/lock")].strip("/"))
                    result = app.lock_shot(shot_id, bool(data.get("locked", True)))
                elif path.startswith("/api/shots/") and "/restore/" in path:
                    shot_and_variant = path[len("/api/shots/") :].split("/restore/", 1)
                    shot_id = unquote(shot_and_variant[0])
                    variant_index = int(shot_and_variant[1])
                    result = app.restore_variant(shot_id, variant_index)
                elif path.startswith("/api/scenes/") and path.endswith("/build"):
                    scene_id = unquote(path[len("/api/scenes/") : -len("/build")].strip("/"))
                    result = app.build_scene(scene_id)
                elif path.startswith("/api/audio/") and path.endswith("/patch"):
                    cue_id = unquote(path[len("/api/audio/") : -len("/patch")].strip("/"))
                    result = app.patch_audio(cue_id, data)
                elif path.startswith("/api/audio/") and path.endswith("/generate"):
                    cue_id = unquote(path[len("/api/audio/") : -len("/generate")].strip("/"))
                    result = app.generate_audio(cue_id)
                else:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "API route not found."})
                    return
                self._json(HTTPStatus.OK, result)
            except KeyError as exc:
                self._json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                self._json(
                    HTTPStatus.BAD_REQUEST,
                    {"error_code": "INVALID_REQUEST", "error": str(exc)},
                )
            except LocalServiceError as exc:
                self._json(
                    HTTPStatus.BAD_GATEWAY,
                    {"error_code": "LOCAL_SERVICE_ERROR", "error": str(exc)},
                )
            except RenderError as exc:
                self._json(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    {"error_code": "RENDER_NOT_READY", "error": str(exc)},
                )
            except RuntimeError as exc:
                self._json(
                    HTTPStatus.BAD_GATEWAY,
                    {"error_code": "PROVIDER_UNAVAILABLE", "error": str(exc)},
                )

        def do_DELETE(self) -> None:
            path = urlparse(self.path).path
            try:
                if path.startswith("/api/assets/"):
                    result = app.delete_asset(unquote(path[len("/api/assets/") :]))
                elif path.startswith("/api/audio/"):
                    result = app.delete_audio(unquote(path[len("/api/audio/") :]))
                else:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "API route not found."})
                    return
                self._json(HTTPStatus.OK, result)
            except KeyError as exc:
                self._json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except ValueError as exc:
                self._json(HTTPStatus.CONFLICT, {"error": str(exc)})

        def _body(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ValueError("Invalid Content-Length.") from exc
            if length > 28_000_000:
                raise ValueError("Request body exceeds the 28 MB request limit.")
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Request body must be a JSON object.")
            return data

        def _json(self, status: HTTPStatus, value: Any) -> None:
            payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def _video_file(self, path: Path) -> None:
            size = path.stat().st_size
            start, end = 0, size - 1
            range_header = self.headers.get("Range")
            if range_header:
                try:
                    unit, value = range_header.split("=", 1)
                    first, last = value.split("-", 1)
                    if unit != "bytes":
                        raise ValueError
                    start = int(first) if first else max(0, size - int(last))
                    end = int(last) + start if not first and last else (
                        int(last) if last else size - 1
                    )
                    if start < 0 or end < start or start >= size:
                        raise ValueError
                    end = min(end, size - 1)
                except (ValueError, IndexError):
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
            partial = range_header is not None
            self.send_response(
                HTTPStatus.PARTIAL_CONTENT if partial else HTTPStatus.OK
            )
            self.send_header(
                "Content-Type", mimetypes.guess_type(path.name)[0] or "video/mp4"
            )
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with path.open("rb") as media:
                media.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = media.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

        def _static(self, request_path: str) -> None:
            relative = "index.html" if request_path in {"", "/"} else request_path.lstrip("/")
            target = (WEB_ROOT / relative).resolve()
            if not target.is_relative_to(WEB_ROOT.resolve()) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            payload = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"[salma-video-studio] {self.address_string()} - {format % args}")

    return StudioHandler


def serve(
    project_path: str | Path | None = None,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    app = StudioApplication(project_path or default_project_path())
    server = ThreadingHTTPServer((host, port), make_handler(app))
    url = f"http://{host}:{server.server_port}/"
    print(f"Salma Video Studio is running at {url} (project: {app.project_path})")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Salma Video Studio.")
    finally:
        server.server_close()
