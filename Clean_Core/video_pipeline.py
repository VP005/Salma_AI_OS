from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Iterable


def validate_inputs(
    script_path: str | Path,
    image_paths: Iterable[str | Path],
    output_mp4: str | Path,
) -> dict:
    script = Path(script_path)
    images = [Path(path) for path in image_paths]
    missing = [str(path) for path in [script, *images] if not path.is_file()]
    output = Path(output_mp4)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        writable = output.parent.is_dir()
    except OSError:
        writable = False
    return {
        "valid": not missing and writable,
        "missing": missing,
        "script_utf8": _utf8_file(script),
        "images": [str(path) for path in images],
        "output_parent_writable": writable,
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
    runner=subprocess.run,
) -> dict:
    """Backward-compatible entry point for local Ken Burns/FFmpeg assembly."""
    ffmpeg = ffmpeg_exe or shutil.which("ffmpeg")
    script = Path(script_path)
    images = [Path(path) for path in image_paths]
    output = Path(output_mp4)
    validation = validate_inputs(script, images, output)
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
    if not images:
        return {
            "ok": False,
            "reason": "no_reference_images",
            "render_mode": render_mode,
            "diagnostics": validation,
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
            f"[{index}:v]scale={profile.width}:{profile.height}:"
            "force_original_aspect_ratio=decrease,"
            f"pad={profile.width}:{profile.height}:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1,fps={profile.fps},format=yuv420p[v{index}]"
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
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            video_map,
        ]
    )
    if audio_stems:
        stem_labels = "".join(
            f"[{len(images) + index}:a]" for index, _ in enumerate(audio_stems)
        )
        filters.append(
            f"{stem_labels}amix=inputs={len(audio_stems)}:"
            "normalize=1:dropout_transition=0[aout]"
        )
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
        "profile": {"width": profile.width, "height": profile.height, "fps": profile.fps},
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
