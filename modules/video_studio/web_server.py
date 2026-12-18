from __future__ import annotations

import base64
import binascii
import json
import mimetypes
import os
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .assets import AssetsRegistry
from .director import DirectorAgent
from .models import AssetRef, AudioCue, ProjectSpec, StyleSpec, Timeline, new_id
from .project_io import load_project, save_project
from .providers import (
    DryRunVideoProvider,
    GenerationRouter,
    HTTPVideoProvider,
    MockVideoProvider,
    PerShotProviderRouter,
    UnavailableVideoProvider,
)
from .continuity import ContinuityGuard
from .style_engine import STYLE_PRESETS, style_spec
from .timeline import TimelineAssembler, shot_variant_tree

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
        self._configure_video_provider()
        self.director = DirectorAgent()

    def state(self) -> dict[str, Any]:
        with self.lock:
            latest_assets = AssetsRegistry.from_project(self.project).latest_assets()
            shots = self.project.all_shots()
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
            }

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
                raise ValueError("source_type must be markdown, json, or image.")
            if not project.all_shots():
                raise ValueError("Scenario must contain at least one shot.")
            project.provider_settings = dict(self.project.provider_settings)
            self.project = project
            self._configure_video_provider()
            report = self.assembler.build(self.project)
            self._save()
            return {"state": self.state(), "build": report}

    def build_all(self) -> dict[str, Any]:
        with self.lock:
            report = self.assembler.build(self.project)
            self._save()
            return {"build": report, "state": self.state()}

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
            if data.get("mime_type"):
                metadata["mime_type"] = data["mime_type"]
            if data.get("data_base64"):
                if role not in {"character", "location", "style"}:
                    raise ValueError("Reference image uploads require a visual asset type.")
                uri = self._save_image(
                    data["data_base64"], str(data.get("mime_type", ""))
                )
                metadata["uploaded"] = True
            asset = AssetRef(
                asset_id=asset_id,
                kind=role,
                uri=uri,
                metadata=metadata,
                tags=[str(tag) for tag in data.get("tags", [])],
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
            "video": {"mock", "dry_run", "kling", "wan", "veo", "local"},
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
        }
        for key, template in PROVIDER_TEMPLATES.items():
            endpoint_env = template["endpoint_env"]
            result[key] = {
                **template,
                "active": key in self.project.provider_settings.values(),
                "credential_present": bool(os.environ.get(template["credential_env"])),
                "endpoint_present": bool(os.environ.get(endpoint_env)),
                "adapter_ready": bool(os.environ.get(endpoint_env)),
            }
        return result

    def export_render(self, data: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            resolution = int(data.get("resolution", self.project.export.get("resolution", 1080)))
            if resolution not in {720, 1080, 2160}:
                raise ValueError("Resolution must be 720, 1080, or 2160.")
            current = self.project.timeline
            self.project.timeline = Timeline(
                shot_order=current.shot_order,
                audio_cues=current.audio_cues,
                aspect_ratio=data.get("aspect_ratio", current.aspect_ratio),
                fps=int(data.get("fps", current.fps)),
                upscale=data.get("upscale", current.upscale) or None,
            )
            self.project.export["resolution"] = resolution
            output_path = str(data.get("output_path", "salma_video_output.mp4"))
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
            snapshot.pop("variants", None)
            snapshot.pop("shot_id", None)
            snapshot.pop("_variant_id", None)
            snapshot.pop("_parent_variant_id", None)
            candidate = type(shot)(shot_id=shot.shot_id, **snapshot)
            candidate.status = "needs_regen"
            candidate.errors = []
            shot.variants.append(
                {
                    key: value
                    for key, value in shot.__dict__.items()
                    if key != "variants"
                }
            )
            shot.prompt = candidate.prompt
            shot.duration_sec = candidate.duration_sec
            shot.status = candidate.status
            shot.mode = candidate.mode
            shot.asset_refs = candidate.asset_refs
            shot.input_frames = candidate.input_frames
            shot.start_frame = candidate.start_frame
            shot.end_frame = candidate.end_frame
            shot.source_video = candidate.source_video
            shot.generation_params = candidate.generation_params
            shot.output_uri = candidate.output_uri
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
                if resolution not in {720, 1080, 2160}:
                    raise ValueError("Resolution must be 720, 1080, or 2160.")
                self.project.export["resolution"] = resolution
            if "output_path" in data:
                self.project.export["output_path"] = str(data["output_path"])
            self.project.timeline = timeline
            self._save()
            return self.state()

    def _configure_video_provider(self) -> None:
        selected = self.project.provider_settings.get("video", "mock")
        provider_map = {
            "mock": MockVideoProvider(),
            "dry_run": DryRunVideoProvider(),
        }
        for key, template in PROVIDER_TEMPLATES.items():
            if key == "audio_local":
                continue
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

        if selected in provider_map:
            default_provider = provider_map[selected]
        else:
            default_provider = MockVideoProvider()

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


def make_handler(app: StudioApplication) -> type[BaseHTTPRequestHandler]:
    class StudioHandler(BaseHTTPRequestHandler):
        server_version = "SalmaVideoStudio/1.0"

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/state":
                self._json(HTTPStatus.OK, app.state())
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
                    app.project.export.get("output_path", "salma_video_output.mp4")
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
                elif path == "/api/project/build":
                    result = app.build_all()
                elif path == "/api/assets":
                    result = app.add_asset(data)
                elif path == "/api/audio":
                    result = app.add_audio(data)
                elif path == "/api/export":
                    result = app.update_export(data)
                elif path == "/api/export/render":
                    result = app.export_render(data)
                elif path == "/api/style":
                    result = app.update_style(data)
                elif path == "/api/providers":
                    result = app.update_provider_settings(data)
                elif path.startswith("/api/shots/") and path.endswith("/patch"):
                    shot_id = unquote(path[len("/api/shots/") : -len("/patch")].strip("/"))
                    result = app.patch_shot(shot_id, data)
                elif path.startswith("/api/shots/") and path.endswith("/regenerate"):
                    shot_id = unquote(
                        path[len("/api/shots/") : -len("/regenerate")].strip("/")
                    )
                    result = app.regenerate(shot_id)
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
                else:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "API route not found."})
                    return
                self._json(HTTPStatus.OK, result)
            except KeyError as exc:
                self._json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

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
            if length > 7_000_000:
                raise ValueError("Request body exceeds the 7 MB request limit.")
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
    project_path: str | Path = "salma_video_project.json",
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    app = StudioApplication(project_path)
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
