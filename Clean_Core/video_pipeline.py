from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from pathlib import PureWindowsPath
from typing import Iterable


def validate_inputs(
    script_path: str | Path,
    image_paths: Iterable[str | Path],
    output_mp4: str | Path,
    *,
    workspace_root: str | Path | None = None,
) -> dict:
    script = Path(script_path)
    images = [Path(path) for path in image_paths]
    missing = [str(path) for path in [script, *images] if not path.is_file()]
    output = Path(output_mp4)
    script_utf8 = _utf8_file(script)
    if not script_utf8 and script.is_file():
        missing.append(f"Script is not valid UTF-8: {script}")
    unsafe_output = _is_forbidden_windows_drive(output)
    if unsafe_output:
        missing.append(f"Unsafe output drive is forbidden: {output}")
    expected_root = PureWindowsPath(str(workspace_root)) if workspace_root else None
    requested = PureWindowsPath(str(output))
    outside_workspace = bool(
        expected_root
        and expected_root.drive
        and requested.drive
        and requested.drive.lower() != expected_root.drive.lower()
    )
    if outside_workspace:
        missing.append(
            f"Output drive {requested.drive} differs from workspace drive {expected_root.drive}."
        )
    try:
        if not unsafe_output and not outside_workspace:
            output.parent.mkdir(parents=True, exist_ok=True)
        writable = not unsafe_output and not outside_workspace and output.parent.is_dir()
    except OSError:
        writable = False
    return {
        "valid": not missing and writable and script_utf8,
        "missing": missing,
        "script_utf8": script_utf8,
        "images": [str(path) for path in images],
        "output_parent_writable": writable,
        "forbidden_drive": unsafe_output,
        "workspace_root": str(workspace_root) if workspace_root else None,
        "diagnostics": [] if not missing and writable else ["invalid_inputs"],
    }


def build_film(
    script_path: str | Path,
    image_paths: Iterable[str | Path],
    output_mp4: str | Path,
    ffmpeg_exe: str | None = None,
    *,
    render_mode: str = "cinema_1080p",
    subtitle_srt: str | Path | None = None,
    character_refs: dict | None = None,
    audio_stems: Iterable[str | Path] | None = None,
    project_spec: dict | None = None,
    fps: int | None = None,
    progress=None,
    cancelled=None,
    workspace_config: str | Path | None = None,
    runner=subprocess.run,
) -> dict:
    """Backward-compatible entry point for local Ken Burns/FFmpeg assembly."""
    config_path = Path(workspace_config or Path(__file__).with_name("workspace_env.json"))
    config = _load_config(config_path)
    ffmpeg = ffmpeg_exe or _resolve_ffmpeg(config, config_path)
    workspace_root = config.get("workspace_root") if os.name == "nt" else None
    render_mode = {"draft": "draft_720p", "final": "cinema_4k"}.get(
        render_mode, render_mode
    )
    script = Path(script_path)
    images = [Path(path) for path in image_paths]
    output = Path(output_mp4)
    validation = validate_inputs(
        script, images, output, workspace_root=workspace_root
    )
    if not ffmpeg:
        return {
            "ok": False,
            "reason": "ffmpeg_not_found",
            "render_mode": render_mode,
            "diagnostics": validation,
        }
    if not validation["valid"]:
        return {
            "ok": False,
            "reason": "invalid_inputs",
            "render_mode": render_mode,
            "diagnostics": validation,
        }
    missing_stems = [
        str(path)
        for path in (audio_stems or [])
        if not Path(path).is_file()
    ]
    if missing_stems:
        return {
            "ok": False,
            "reason": "missing_audio_stems",
            "diagnostics": {"missing_audio_stems": missing_stems},
        }
    if subtitle_srt and not Path(subtitle_srt).is_file():
        return {
            "ok": False,
            "reason": "subtitle_file_missing",
            "diagnostics": {"subtitle_srt": str(subtitle_srt)},
        }
    if not images and project_spec is None:
        return {
            "ok": False,
            "reason": "no_reference_images",
            "render_mode": render_mode,
            "diagnostics": validation,
        }
    if fps is not None and fps not in {24, 30, 60}:
        return {
            "ok": False,
            "reason": "invalid_fps",
            "diagnostics": {"allowed_fps": [24, 30, 60], "received_fps": fps},
        }
    from core.render_modes import RenderModeProfile, validate_render_guards

    mode_profile = RenderModeProfile.get(render_mode)
    if project_spec is None:
        guard = validate_render_guards(
            render_mode,
            workspace_root or output.parent,
        )
        if not guard["valid"]:
            return {"ok": False, "reason": "resource_guard_failed", "diagnostics": guard}
    if project_spec is not None:
        from modules.video_studio.models import ProjectSpec
        from modules.video_studio.render_engine import (
            FFmpegRenderEngine,
            RenderCancelled,
            RenderError,
        )

        try:
            project = (
                project_spec
                if isinstance(project_spec, ProjectSpec)
                else ProjectSpec.from_dict(project_spec)
            )
            root = config.get("workspace_root") if os.name == "nt" else None
            guard = validate_render_guards(
                render_mode,
                root or output.parent,
                free_bytes_override=(
                    shutil.disk_usage(_existing_parent(Path(root or output.parent))).free
                ),
                vram_gb_override=_vram_for_mode(render_mode),
            )
            if not guard["valid"]:
                return {
                    "ok": False,
                    "reason": "resource_guard_failed",
                    "diagnostics": guard,
                }
            engine = FFmpegRenderEngine(
                project_path=script,
                workspace_env_path=config_path,
                workspace_root=root,
                ffmpeg_path=ffmpeg,
            )
            result = engine.render_project(
                project,
                output_path=output,
                profile=render_mode,
                fps_override=fps,
                progress=progress,
                cancelled=cancelled,
            )
        except RenderCancelled:
            raise
        except (ValueError, RenderError, OSError) as exc:
            return {
                "ok": False,
                "reason": "render_failed",
                "render_mode": render_mode,
                "diagnostics": {"error": str(exc), "type": type(exc).__name__},
            }
        if result.get("ok") is False:
            return {
                **result,
                "ok": False,
                "render_mode": render_mode,
                "diagnostics": result.get("diagnostics", {}),
            }
        return {
            **result,
            "ok": True,
            "diagnostics": {
                "mode": render_mode,
                "fallback_ken_burns": render_mode == "offline_ken_burns",
                "message": (
                    "FFmpeg Ken Burns from supplied still references; not AI video synthesis."
                    if render_mode == "offline_ken_burns"
                    else "Project rendered through the local FFmpeg engine."
                ),
            },
        }
    return _render_images(
        ffmpeg,
        script,
        images,
        output,
        render_mode,
        subtitle_srt,
        character_refs,
        list(audio_stems or []),
        fps or mode_profile.fps,
        runner,
    )


def _render_images(
    ffmpeg: str,
    script: Path,
    images: list[Path],
    output: Path,
    render_mode: str,
    subtitle_srt: str | Path | None,
    character_refs: dict | None,
    audio_stems: list[str | Path],
    fps: int,
    runner,
) -> dict:
    from core.render_modes import RenderModeProfile

    profile = RenderModeProfile.get(render_mode)
    output.parent.mkdir(parents=True, exist_ok=True)
    duration = max(5.0, script.stat().st_size / 150.0)
    command = [ffmpeg, "-y"]
    for image in images:
        command.extend(["-loop", "1", "-t", f"{duration:.3f}", "-i", str(image)])
    for stem in audio_stems:
        command.extend(["-i", str(stem)])
    filters = []
    labels = []
    for index, _ in enumerate(images):
        filters.append(
            f"[{index}:v]scale={profile.width * 2}:{profile.height * 2}:"
            "force_original_aspect_ratio=increase,"
            f"crop={profile.width * 2}:{profile.height * 2},"
            f"zoompan=z='min(zoom+0.0015,1.08)':d=1:"
            f"s={profile.width}x{profile.height}:fps={fps},"
            f"setsar=1,format=yuv420p[v{index}]"
        )
        labels.append(f"[v{index}]")
    filters.append(
        "".join(labels)
        + f"concat=n={len(images)}:v=1:a=0[vout]"
    )
    if subtitle_srt:
        srt = str(subtitle_srt).replace("\\", "\\\\").replace(":", "\\:")
        filters[-1] = filters[-1] + (
            f";[vout]subtitles='{srt}'[vsub]"
        )
        video_map = "[vsub]"
    else:
        video_map = "[vout]"
    if audio_stems:
        stem_labels = "".join(
            f"[{len(images) + index}:a]" for index, _ in enumerate(audio_stems)
        )
        filters.append(
            f"{stem_labels}amix=inputs={len(audio_stems)}:"
            "normalize=1:dropout_transition=0[aout]"
        )
    command.extend(["-filter_complex", ";".join(filters), "-map", video_map])
    if audio_stems:
        command.extend(["-map", "[aout]", "-c:a", "aac"])
    command.extend(["-c:v", "libx264", "-shortest", str(output)])
    result = runner(command, capture_output=True, text=True, timeout=1800)
    if result.returncode:
        return {
            "ok": False,
            "reason": "ffmpeg_failed",
            "diagnostics": {
                "render_mode": render_mode,
                "stderr": (result.stderr or "")[-2000:],
            },
        }
    if not output.is_file() or output.stat().st_size == 0:
        return {"ok": False, "reason": "empty_output", "render_mode": render_mode}
    return {
        "ok": True,
        "output_mp4": str(output),
        "render_mode": render_mode,
        "profile": {"width": profile.width, "height": profile.height, "fps": fps},
        "character_refs": character_refs or {},
        "audio_stems": [str(path) for path in audio_stems],
        "command": command,
    }


def _utf8_file(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        path.read_text(encoding="utf-8")
        return True
    except (OSError, UnicodeDecodeError):
        return False


def _load_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to read workspace config {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("workspace_env.json must contain a JSON object.")
    return data


def _resolve_ffmpeg(config: dict, config_path: Path) -> str | None:
    configured = config.get("ffmpeg_path")
    if configured and Path(configured).is_file():
        return str(Path(configured).resolve())
    from core.render_modes import resolve_ffmpeg

    return resolve_ffmpeg(config_path)


def _is_forbidden_windows_drive(path: Path) -> bool:
    drive = PureWindowsPath(str(path)).drive.lower()
    return drive in {"c:", "d:"}


def _existing_parent(path: Path) -> Path:
    current = path
    while not current.exists() and current != current.parent:
        current = current.parent
    return current


def _vram_for_mode(mode: str) -> float | None:
    configured = os.environ.get("SALMA_VRAM_GB")
    if configured:
        try:
            return float(configured)
        except ValueError as exc:
            raise ValueError("SALMA_VRAM_GB must be numeric.") from exc
    return 0 if mode in {"draft_720p", "cinema_1080p", "offline_ken_burns"} else None
