from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlparse

from .models import ProjectSpec, Shot
from .motion import MotionEngine
from .providers import GenerationRequest, GenerationResult
from .timeline import TimelineAssembler, _subtitle_text


class RenderError(RuntimeError):
    pass


class RenderCancelled(RenderError):
    pass


class FFmpegRenderEngine:
    """Local video assembly from generated clips and explicitly supplied stills."""

    def __init__(
        self,
        project_path: str | Path | None = None,
        workspace_env_path: str | Path | None = None,
        workspace_root: str | Path | None = None,
        ffmpeg_path: str | Path | None = None,
        minimum_free_bytes: int | None = None,
        runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    ) -> None:
        self.project_path = Path(project_path).resolve() if project_path else None
        self.workspace_config = self._load_workspace_config(workspace_env_path)
        configured_root = (
            workspace_root
            or os.environ.get("SALMA_WORKSPACE_ROOT")
            or self.workspace_config.get("workspace_root")
        )
        if os.name != "nt" and _has_windows_drive(configured_root):
            configured_root = None
        self.workspace_root = Path(configured_root).expanduser() if configured_root else _default_workspace()
        generated_dir = (
            self.workspace_config.get("generated_video_dir")
            or self.workspace_config.get("outputs_dir")
            or os.environ.get("SALMA_GENERATED_VIDEO_DIR")
        )
        if os.name != "nt" and _has_windows_drive(generated_dir):
            generated_dir = None
        self.output_dir = (
            Path(generated_dir).expanduser()
            if generated_dir
            else self.workspace_root / "outputs" / "generated_videos"
        )
        configured_ffmpeg = (
            ffmpeg_path
            or os.environ.get("SALMA_FFMPEG_PATH")
            or self.workspace_config.get("ffmpeg_path")
        )
        if configured_ffmpeg:
            configured_path = Path(configured_ffmpeg).expanduser()
            self.ffmpeg_path = (
                str(configured_path.resolve())
                if configured_path.is_file()
                else shutil.which(str(configured_ffmpeg))
            )
        else:
            self.ffmpeg_path = _discover_ffmpeg()
        self.minimum_free_bytes = (
            minimum_free_bytes
            if minimum_free_bytes is not None
            else int(os.environ.get("SALMA_MIN_FREE_DISK_BYTES", 1_000_000_000))
        )
        self.runner = runner

    @staticmethod
    def _load_workspace_config(path: str | Path | None) -> dict[str, Any]:
        config_path = Path(
            path or os.environ.get("SALMA_WORKSPACE_ENV", "workspace_env.json")
        ).expanduser()
        if not config_path.is_file():
            return {}
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RenderError(f"Unable to read workspace config {config_path}: {exc}") from exc
        if not isinstance(data, dict):
            raise RenderError("workspace_env.json must contain a JSON object.")
        return data

    def health(self) -> dict[str, Any]:
        root = str(self.workspace_root)
        available = shutil.disk_usage(_existing_parent(self.workspace_root)).free
        return {
            "status": "ready" if self.ffmpeg_path else "offline",
            "ffmpeg_path": self.ffmpeg_path,
            "workspace_root": root,
            "output_dir": str(self.output_dir),
            "free_bytes": available,
            "required_free_bytes": self.minimum_free_bytes,
            "output_writable": _is_writable_directory(self.output_dir),
        }

    def resolve_media_path(self, value: str | None) -> Path | None:
        if not value:
            return None
        parsed = urlparse(value)
        if parsed.scheme in {"http", "https"}:
            return None
        if parsed.scheme == "file":
            path = Path(unquote(parsed.path))
        elif parsed.scheme:
            return None
        else:
            path = Path(value).expanduser()
            if not path.is_absolute():
                base = self.project_path.parent if self.project_path else Path.cwd()
                path = base / path
        return path.resolve()

    def validate_project(
        self,
        project: ProjectSpec,
        profile: str = "draft",
    ) -> dict[str, Any]:
        errors: list[str] = []
        omni_profiles = {
            "draft_720p", "cinema_1080p", "cinema_4k",
            "master_8k", "ai_provider", "hybrid_fallback",
            "offline_ken_burns",
        }
        if profile not in {"draft", "final"} | omni_profiles:
            errors.append("Render profile is unsupported.")
        if not project.all_shots():
            errors.append("Project has no shots.")
        errors.extend(project.validate())
        try:
            project.title.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            errors.append("Project title is not valid UTF-8.")
        if not self.ffmpeg_path or not Path(self.ffmpeg_path).is_file():
            errors.append("FFmpeg is unavailable; install it or configure ffmpeg_path.")
        if not _is_writable_directory(self.output_dir):
            errors.append(f"Output directory is not writable: {self.output_dir}")
        still_missing: list[str] = []
        latest_assets = {
            asset.asset_id: asset
            for asset in sorted(project.assets, key=lambda item: item.version)
        }
        for shot in project.all_shots():
            try:
                shot.prompt.encode("utf-8", errors="strict")
            except UnicodeEncodeError:
                errors.append(f"Shot {shot.shot_id} prompt is not valid UTF-8.")
            if shot.output_uri and not shot.output_uri.startswith("mock://"):
                media = self.resolve_media_path(shot.output_uri)
                if media is None and shot.output_uri.startswith(("http://", "https://")):
                    continue
                if media is not None and media.is_file():
                    continue
            image = self._reference_image(project, shot, latest_assets)
            if image is None:
                still_missing.append(shot.shot_id)
        for cue in project.timeline.audio_cues:
            if cue.text:
                try:
                    cue.text.encode("utf-8", errors="strict")
                except UnicodeEncodeError:
                    errors.append(f"Audio cue {cue.cue_id} text is not valid UTF-8.")
            if not cue.asset_id:
                continue
            asset = latest_assets.get(cue.asset_id)
            if asset and asset.uri and asset.uri.startswith(("http://", "https://")):
                continue
            audio_path = self.resolve_media_path(asset.uri if asset else None)
            if audio_path is None or not audio_path.is_file():
                errors.append(
                    f"Audio cue {cue.cue_id} has no readable local audio source."
                )
        if still_missing:
            errors.append(
                "Shots need a real generated clip or local reference image: "
                + ", ".join(still_missing)
                + "."
            )
        disk_root = _existing_parent(self.workspace_root)
        try:
            free_bytes = shutil.disk_usage(disk_root).free
        except OSError as exc:
            free_bytes = 0
            errors.append(f"Cannot inspect workspace disk space: {exc}")
        if free_bytes < self.minimum_free_bytes:
            errors.append(
                f"Insufficient free disk space: {free_bytes} bytes available; "
                f"{self.minimum_free_bytes} required."
            )
        return {
            "valid": not errors,
            "errors": errors,
            "profile": profile,
            "ffmpeg_path": self.ffmpeg_path,
            "workspace_root": str(self.workspace_root),
            "output_dir": str(self.output_dir),
            "free_bytes": free_bytes,
        }

    def render_project(
        self,
        project: ProjectSpec,
        output_path: str | Path | None = None,
        profile: str = "draft",
        progress: Callable[[float, str], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
        chunk_size: int = 4,
        burn_subtitles: bool = True,
        fps_override: int | None = None,
    ) -> dict[str, Any]:
        profile_config = {
            "draft": (1080, 24),
            "final": (2160, 24),
            "draft_720p": (720, 24),
            "cinema_1080p": (1080, 24),
            "cinema_4k": (2160, 24),
            "master_8k": (4320, 24),
            "ai_provider": (1080, 24),
            "hybrid_fallback": (1080, 24),
            "offline_ken_burns": (1080, 24),
        }
        if profile not in profile_config:
            raise ValueError("Render profile is unsupported.")
        if fps_override is not None and fps_override not in {24, 30, 60}:
            raise ValueError("FPS must be 24, 30, or 60.")
        validation = self.validate_project(project, profile)
        if not validation["valid"]:
            raise RenderError("; ".join(validation["errors"]))
        resolution, fps = profile_config[profile]
        fps = fps_override or fps
        self.output_dir.mkdir(parents=True, exist_ok=True)
        destination = Path(output_path) if output_path else self.output_dir / (
            f"{_safe_stem(project.title)}-{profile}.mp4"
        )
        _validate_destination(destination, self.workspace_root)
        destination.parent.mkdir(parents=True, exist_ok=True)
        scratch = self.output_dir / "work" / project.project_id / profile
        scratch.mkdir(parents=True, exist_ok=True)
        working = ProjectSpec.from_dict(project.to_dict())
        latest_assets = {
            asset.asset_id: asset
            for asset in sorted(working.assets, key=lambda item: item.version)
        }
        ordered = [working.find_shot(shot_id) for shot_id in working.timeline.shot_order]
        chunk_size = max(1, int(chunk_size))
        for offset in range(0, len(ordered), chunk_size):
            batch = ordered[offset : offset + chunk_size]
            for shot in batch:
                if cancelled and cancelled():
                    raise RenderCancelled("Render job was cancelled.")
                clip_path = scratch / f"{_safe_stem(shot.shot_id)}.mp4"
                original = self._existing_clip(shot)
                if clip_path.is_file() and clip_path.stat().st_size > 0:
                    shot.output_uri = str(clip_path)
                elif original:
                    shot.output_uri = str(original)
                else:
                    try:
                        still = self._reference_image(working, shot, latest_assets)
                        if still is None:
                            raise RenderError(
                                f"Shot {shot.shot_id} has no renderable clip or local image reference."
                            )
                        self._render_still(
                            still,
                            clip_path,
                            shot.duration_sec,
                            resolution,
                            working.timeline.aspect_ratio,
                            fps,
                            shot.generation_params.get(
                                "camera_motion", working.style.camera_motion
                            ),
                            cancelled,
                            motion_seed=MotionEngine().parameters(working, shot)["seed"],
                            camera_shake=float(
                                shot.generation_params.get(
                                    "camera_shake", working.style.camera_shake
                                )
                            ),
                            easing=str(shot.generation_params.get("easing", "smoothstep")),
                        )
                        shot.output_uri = str(clip_path)
                    except Exception as exc:
                        shot.errors.append(
                            {"type": type(exc).__name__, "message": str(exc)}
                        )
                        raise
                completed = ordered.index(shot) + 1
                if progress:
                    progress(
                        completed / (len(ordered) + 1) * 100,
                        f"Prepared shot {completed}/{len(ordered)} ({shot.shot_id})",
                    )
            # The scratch clips are durable between queue retries; project data stays unchanged.

        if cancelled and cancelled():
            raise RenderCancelled("Render job was cancelled.")
        working.export["resolution"] = resolution
        working.timeline.fps = fps
        working.export["output_path"] = str(destination)
        working.export["subtitle_path"] = str(destination.with_suffix(".srt"))
        from .providers import GenerationRouter, MockVideoProvider

        assembler = TimelineAssembler(GenerationRouter(MockVideoProvider()))
        render_plan = assembler.export_plan(working, skip_text_only_audio=True)
        unresolved = list(render_plan["unresolved_inputs"])
        if unresolved:
            raise RenderError("Render inputs are unresolved: " + ", ".join(unresolved))
        command = list(render_plan["ffmpeg_argv"])
        command[0] = self.ffmpeg_path
        if render_plan["subtitle_cues"]:
            subtitle_path = Path(render_plan["subtitle_path"])
            subtitle_path.parent.mkdir(parents=True, exist_ok=True)
            subtitle_path.write_text(
                _subtitle_text(render_plan["subtitle_cues"]),
                encoding="utf-8",
                newline="\n",
            )
            subtitle_text = "\n".join(
                str(cue.get("text", "")) for cue in render_plan["subtitle_cues"]
            )
            has_arabic = any("\u0600" <= char <= "\u06ff" for char in subtitle_text)
            font_path = _discover_arabic_font() if has_arabic else None
            burn_available = not has_arabic or font_path is not None
            if burn_subtitles and burn_available:
                command = _burn_subtitle_filter(command, subtitle_path, font_path)
                command = [arg for arg in command if arg not in {"-c:s", "mov_text"}]
        if cancelled and cancelled():
            raise RenderCancelled("Render job was cancelled.")
        temporary_output = destination.with_name(
            destination.stem + ".partial" + destination.suffix
        )
        command[-1] = str(temporary_output)
        result = self._run(
            command,
            cancelled=cancelled,
            timeout=1800,
        )
        if result.returncode:
            raise RenderError(
                f"FFmpeg failed with exit code {result.returncode}: "
                f"{(result.stderr or '')[-2000:]}"
            )
        if not temporary_output.is_file() or temporary_output.stat().st_size == 0:
            raise RenderError("FFmpeg returned success but did not produce an output file.")
        temporary_output.replace(destination)
        if progress:
            progress(100.0, "Final mux and render complete.")
        return {
            "ok": True,
            "profile": profile,
            "output_path": str(destination),
            "resolution": resolution,
            "fps": fps,
            "ffmpeg_path": self.ffmpeg_path,
            "command": command,
            "bytes_written": destination.stat().st_size,
            "subtitle_diagnostics": {
                "arabic_detected": bool(render_plan["subtitle_cues"]) and has_arabic,
                "font_path": font_path,
                "burned_in": bool(render_plan["subtitle_cues"]) and burn_subtitles and burn_available,
                "fallback": (
                    "UTF-8 SRT sidecar retained because no Arabic-capable font was found."
                    if has_arabic and not font_path
                    else None
                ),
            } if render_plan["subtitle_cues"] else {"burned_in": False},
        }

    def generate_still_motion(
        self,
        request: GenerationRequest,
        output_path: str | Path | None = None,
    ) -> GenerationResult:
        image = next(
            (
                path
                for value in [request.start_frame, *request.input_frames, *request.asset_uris]
                if (path := self.resolve_media_path(value)) is not None and path.is_file()
            ),
            None,
        )
        if image is None:
            raise RenderError(
                "Local image-motion provider requires a readable reference image."
            )
        self._require_ffmpeg()
        motion_plan = request.parameters.get("motion_plan", {})
        if not isinstance(motion_plan, dict):
            motion_plan = {}
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output = Path(output_path) if output_path else self.output_dir / (
            f"{_safe_stem(request.shot_id)}-motion.mp4"
        )
        self._render_still(
            image,
            output,
            request.duration_sec,
            int(request.parameters.get("height", 1080)),
            str(request.parameters.get("aspect_ratio", "16:9")),
            int(request.parameters.get("fps", 24)),
            str(request.parameters.get("camera_motion", "dolly")),
            motion_seed=int(motion_plan.get("seed", 0)),
            camera_shake=float(request.parameters.get("camera_shake", 0)),
            easing=str(motion_plan.get("easing", "smoothstep")),
        )
        return GenerationResult(
            output_uri=str(output),
            provider="ffmpeg-image-motion",
            metadata={"generation_type": "ken_burns", "real_video": "true"},
        )

    def _render_still(
        self,
        image: Path,
        output: Path,
        duration: float,
        height: int,
        aspect_ratio: str,
        fps: int,
        camera_motion: str,
        cancelled: Callable[[], bool] | None = None,
        motion_seed: int = 0,
        camera_shake: float = 0.0,
        easing: str = "smoothstep",
    ) -> None:
        self._require_ffmpeg()
        if cancelled and cancelled():
            raise RenderCancelled("Render job was cancelled.")
        width, target_height = _dimensions(aspect_ratio, height)
        frames = max(1, round(duration * fps))
        camera = camera_motion if camera_motion in {"pan", "zoom", "dolly", "static"} else "dolly"
        if camera == "static":
            zoom = "1"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        elif camera == "pan":
            zoom = "1.08"
            progress = _ffmpeg_ease_expr(frames, easing)
            x_expr = f"(iw-iw/zoom)*({progress})"
            y_expr = "ih/2-(ih/zoom/2)"
        else:
            zoom = f"min(1+0.08*on/{frames},1.08)"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        if camera_shake > 0 and camera != "static":
            phase = int(motion_seed % 10000)
            amplitude = min(0.02, camera_shake * 0.02)
            x_expr += f"+iw*{amplitude:.5f}*sin(on*1.71+{phase})"
            y_expr += f"+ih*{amplitude:.5f}*sin(on*1.31+{phase * 2})"
        vf = (
            f"scale={width * 2}:{target_height * 2}:force_original_aspect_ratio=increase,"
            f"crop={width * 2}:{target_height * 2},"
            f"zoompan=z='{zoom}':x='{x_expr}':y='{y_expr}':d=1:"
            f"s={width}x{target_height}:fps={fps},format=yuv420p"
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        command = [
            self.ffmpeg_path or "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-framerate",
            str(fps),
            "-i",
            str(image),
            "-vf",
            vf,
            "-t",
            f"{duration:.3f}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(output),
        ]
        result = self._run(
            command,
            cancelled=cancelled,
            timeout=max(120, int(duration * fps / 2)),
        )
        if result.returncode:
            raise RenderError(
                f"FFmpeg could not animate reference {image}: "
                f"{(result.stderr or '')[-1500:]}"
            )
        if not output.is_file() or output.stat().st_size == 0:
            raise RenderError(f"FFmpeg did not create shot clip {output}.")

    def _existing_clip(self, shot: Shot) -> Path | None:
        if not shot.output_uri or shot.output_uri.startswith("mock://"):
            return None
        path = self.resolve_media_path(shot.output_uri)
        return path if path is not None and path.is_file() else None

    def _reference_image(
        self,
        project: ProjectSpec,
        shot: Shot,
        latest_assets: dict[str, Any],
    ) -> Path | None:
        candidates = [shot.start_frame, *shot.input_frames]
        for asset_id in shot.asset_refs:
            asset = latest_assets.get(asset_id)
            if asset is not None:
                candidates.extend(
                    [asset.views.get("front"), asset.uri, *asset.views.values()]
                )
        for candidate in candidates:
            path = self.resolve_media_path(candidate)
            if path and path.is_file() and path.suffix.casefold() in {
                ".jpg",
                ".jpeg",
                ".png",
                ".webp",
                ".bmp",
            }:
                return path
        return None

    def _require_ffmpeg(self) -> None:
        if not self.ffmpeg_path or not Path(self.ffmpeg_path).is_file():
            raise RenderError("FFmpeg is not installed or configured.")

    def _run(
        self,
        command: list[str],
        cancelled: Callable[[], bool] | None,
        timeout: int,
    ) -> subprocess.CompletedProcess[str]:
        if self.runner is not subprocess.run:
            result = self.runner(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
            if cancelled and cancelled():
                raise RenderCancelled("Render job was cancelled.")
            return result
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        deadline = time.monotonic() + timeout
        while True:
            if cancelled and cancelled():
                process.terminate()
                try:
                    stdout, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    stdout, stderr = process.communicate()
                raise RenderCancelled("Render job was cancelled.")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                process.kill()
                process.communicate()
                raise RenderError(f"FFmpeg exceeded its {timeout}s timeout.")
            try:
                stdout, stderr = process.communicate(timeout=min(1, remaining))
                break
            except subprocess.TimeoutExpired:
                continue
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


class MediaGenProvider:
    """Explicit local image-motion provider; it does not claim AI video synthesis."""

    name = "ffmpeg-image-motion"
    capabilities = {
        "text_to_video": False,
        "frames_to_video": True,
        "references_to_video": True,
        "video_to_video": False,
        "extend": False,
        "generates_real_video": True,
        "method": "ken_burns_from_reference_image",
    }

    def __init__(self, engine: FFmpegRenderEngine) -> None:
        self.engine = engine

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.mode not in {"frames_to_video", "references_to_video"}:
            raise RenderError(
                "FFmpeg image-motion supports frames_to_video and references_to_video only."
            )
        return self.engine.generate_still_motion(request)


def _default_workspace() -> Path:
    if os.name == "nt":
        return Path("E:/Salma_Workspace")
    return Path.home() / ".local" / "share" / "salma-video-studio"


def _discover_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        candidate = imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError, OSError):
        return None
    return candidate if Path(candidate).is_file() else None


def _is_writable_directory(path: Path) -> bool:
    parent = path
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    return parent.exists() and os.access(parent, os.W_OK)


def _existing_parent(path: Path) -> Path:
    parent = path
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    return parent


def _dimensions(aspect_ratio: str, height: int) -> tuple[int, int]:
    ratios = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1)}
    if aspect_ratio not in ratios:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")
    horizontal, vertical = ratios[aspect_ratio]
    target_height = height - height % 2
    width = round(target_height * horizontal / vertical)
    return width - width % 2, target_height


def _ffmpeg_ease_expr(frames: int, curve: str) -> str:
    progress = f"on/max(1,{frames - 1})"
    if curve == "linear":
        return progress
    if curve == "ease_in":
        return f"({progress})*({progress})"
    if curve == "ease_out":
        return f"1-(1-({progress}))*(1-({progress}))"
    if curve == "smoothstep":
        return f"({progress})*({progress})*(3-2*({progress}))"
    raise ValueError(f"Unsupported motion easing curve: {curve}")


def _safe_stem(value: str) -> str:
    normalized = "".join(
        char if char.isalnum() or char in "-_" else "-"
        for char in value
    ).strip("-")
    return normalized[:80] or "salma-film"


def _burn_subtitle_filter(
    command: list[str],
    subtitle_path: Path,
    font_path: str | None = None,
) -> list[str]:
    if "-filter_complex" not in command:
        return command
    index = command.index("-filter_complex") + 1
    graph = command[index]
    path = subtitle_path.as_posix().replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    if "[vout]" not in graph:
        raise RenderError("FFmpeg render graph has no video output for subtitles.")
    font_directory = Path(font_path).parent.as_posix().replace(":", "\\:")
    fontsdir = f":fontsdir='{font_directory}'" if font_path else ""
    graph = graph.replace(
        "[vout]",
        f"subtitles=filename='{path}':charenc=UTF-8{fontsdir}[vburn]",
    )
    command[index] = graph
    video_map = command.index("-map")
    command[video_map + 1] = "[vburn]"
    for map_index in range(len(command) - 1, 0, -1):
        if command[map_index - 1] == "-map" and ":s:0" in command[map_index]:
            del command[map_index]
            del command[map_index - 1]
    for arg_index in range(len(command) - 1, 0, -1):
        if command[arg_index - 1] == "-i" and command[arg_index] == str(subtitle_path):
            del command[arg_index]
            del command[arg_index - 1]
    command = [
        value
        for index, value in enumerate(command)
        if value not in {"-c:s", "mov_text"}
    ]
    return command


def _has_windows_drive(value: Any) -> bool:
    return isinstance(value, str) and len(value) > 1 and value[1] == ":"


def _validate_destination(destination: Path, workspace_root: Path) -> None:
    from pathlib import PureWindowsPath

    requested = PureWindowsPath(str(destination))
    if requested.drive.lower() in {"c:", "d:"}:
        raise RenderError("Output on C: or D: is forbidden; configure E:\\Salma_Workspace.")
    if os.name == "nt":
        workspace = PureWindowsPath(str(workspace_root))
        if not requested.drive or requested.drive.lower() != workspace.drive.lower():
            raise RenderError(f"Output must stay on workspace drive {workspace.drive}.")
        try:
            requested.relative_to(workspace)
        except ValueError as exc:
            raise RenderError(f"Output must stay under {workspace_root}.") from exc


def _discover_arabic_font() -> str | None:
    try:
        from core.arabic_media import find_font

        return find_font()
    except (ImportError, OSError, subprocess.SubprocessError):
        return None
