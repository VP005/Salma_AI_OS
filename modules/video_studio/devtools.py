from __future__ import annotations

import ast
import importlib.util
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path, PureWindowsPath
from typing import Any

from .models import ProjectSpec
from .motion import MotionEngine
from .project_io import load_project
from .schemas import validate_project_document
from .services.providers.optional import optional_component_status
from .workspace import generated_videos_path, workspace_root


def check_python(paths: list[str | Path]) -> dict[str, Any]:
    checked: list[str] = []
    errors: list[str] = []
    for raw_path in paths:
        path = Path(raw_path)
        candidates = sorted(path.rglob("*.py")) if path.is_dir() else [path]
        for candidate in candidates:
            if candidate.suffix != ".py":
                errors.append(f"Not a Python source file: {candidate}")
                continue
            try:
                ast.parse(candidate.read_text(encoding="utf-8"), filename=str(candidate))
            except (OSError, UnicodeError, SyntaxError) as exc:
                errors.append(f"{candidate}: {exc}")
            else:
                checked.append(str(candidate))
    return {"ok": not errors, "checked": checked, "errors": errors}


def check_workspace_paths(config_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(config_path or os.environ.get("SALMA_WORKSPACE_ENV", "workspace_env.json"))
    if not path.is_file():
        return {
            "ok": True,
            "config": None,
            "workspace_root": str(workspace_root()),
            "outputs_dir": str(generated_videos_path()),
            "errors": [],
        }
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "config": str(path), "errors": [str(exc)]}
    if not isinstance(config, dict):
        return {"ok": False, "config": str(path), "errors": ["Config must be a JSON object."]}
    candidates = {
        key: value
        for key, value in config.items()
        if key in {"workspace_root", "outputs_dir", "generated_video_dir", "project_dir"}
        and isinstance(value, str)
    }
    errors = [
        f"{key} must not use {PureWindowsPath(value).drive}."
        for key, value in candidates.items()
        if PureWindowsPath(value).drive.lower() in {"c:", "d:"}
    ]
    return {
        "ok": not errors,
        "config": str(path),
        "workspace_root": str(config.get("workspace_root") or workspace_root()),
        "outputs_dir": str(
            config.get("generated_video_dir")
            or config.get("outputs_dir")
            or generated_videos_path()
        ),
        "errors": errors,
    }


def validate_project_file(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        if "schema_version" in data:
            errors = validate_project_document(data)
        else:
            errors = ProjectSpec.from_dict(data).validate()
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        errors = [str(exc)]
    return {"ok": not errors, "path": str(source), "errors": errors}


def arabic_text_status(text: str) -> dict[str, Any]:
    contains_arabic = bool(re.search(r"[\u0600-\u06ff]", text))
    packages = {
        "arabic_reshaper": importlib.util.find_spec("arabic_reshaper") is not None,
        "python_bidi": importlib.util.find_spec("bidi") is not None,
    }
    return {
        "contains_arabic": contains_arabic,
        "utf8_encodable": _is_utf8(text),
        "reshaping_available": packages["arabic_reshaper"],
        "bidi_available": packages["python_bidi"],
        "note": "FFmpeg subtitle rendering uses UTF-8 SRT; shaping depends on installed fonts and FFmpeg build.",
    }


def motion_curve(project_path: str | Path, shot_id: str, samples: int = 21) -> dict[str, Any]:
    if samples < 2 or samples > 1001:
        raise ValueError("samples must be between 2 and 1001.")
    project = load_project(project_path)
    shot = project.find_shot(shot_id)
    if shot is None:
        raise KeyError(f"Shot not found: {shot_id}")
    engine = MotionEngine()
    points = [
        engine.sample(project, shot, shot.duration_sec * index / (samples - 1)).__dict__
        for index in range(samples)
    ]
    return {"shot_id": shot_id, "samples": points}


def ffmpeg_media_diagnostic(path: str | Path, operation: str = "integrity") -> dict[str, Any]:
    media = Path(path)
    if not media.is_file():
        return {"ok": False, "path": str(media), "error": "Media file does not exist."}
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if operation == "integrity":
        if not ffprobe:
            return {"ok": False, "path": str(media), "error": "ffprobe is unavailable."}
        command = [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(media)]
    elif operation == "loudness":
        if not ffmpeg:
            return {"ok": False, "path": str(media), "error": "ffmpeg is unavailable."}
        command = [ffmpeg, "-hide_banner", "-i", str(media), "-af", "ebur128=framelog=verbose", "-f", "null", "-"]
    else:
        raise ValueError("operation must be integrity or loudness.")
    result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    output = result.stdout if operation == "integrity" else result.stderr
    details: Any = output
    if operation == "integrity" and result.returncode == 0:
        try:
            details = json.loads(output)
        except json.JSONDecodeError:
            details = output
    return {
        "ok": result.returncode == 0,
        "path": str(media),
        "operation": operation,
        "details": details,
        "error": output[-2000:] if result.returncode else None,
    }


def extract_keyframes(
    media_path: str | Path,
    output_dir: str | Path,
    every_seconds: float = 2,
) -> dict[str, Any]:
    if every_seconds <= 0:
        raise ValueError("every_seconds must be positive.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"ok": False, "error": "ffmpeg is unavailable."}
    source = Path(media_path)
    if not source.is_file():
        return {"ok": False, "error": f"Media file does not exist: {source}"}
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    pattern = destination / "keyframe-%05d.jpg"
    command = [
        ffmpeg, "-hide_banner", "-y", "-i", str(source),
        "-vf", f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{every_seconds})'",
        "-vsync", "vfr", str(pattern),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=300, check=False)
    frames = sorted(destination.glob("keyframe-*.jpg"))
    return {
        "ok": result.returncode == 0,
        "frames": [str(frame) for frame in frames],
        "error": result.stderr[-2000:] if result.returncode else None,
    }


def ffmpeg_smoke_test(output_path: str | Path | None = None) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"ok": False, "error": "ffmpeg is unavailable."}
    output = Path(output_path) if output_path else generated_videos_path() / "diagnostics" / "smoke-test-5s.mp4"
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg, "-hide_banner", "-y", "-f", "lavfi", "-i",
        "testsrc=size=320x180:rate=24", "-t", "5", "-an",
        "-c:v", "mpeg4", "-q:v", "5", str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=90, check=False)
    valid = result.returncode == 0 and output.is_file() and output.stat().st_size > 0
    return {
        "ok": valid,
        "path": str(output) if valid else None,
        "bytes": output.stat().st_size if valid else 0,
        "error": result.stderr[-2000:] if not valid else None,
    }


def capability_report() -> dict[str, Any]:
    return {
        "optional_components": optional_component_status(),
        "executables": {
            "python": sys.executable,
            "ffmpeg": shutil.which("ffmpeg"),
            "ffprobe": shutil.which("ffprobe"),
            "blender": shutil.which("blender"),
            "gh": shutil.which("gh"),
        },
        "tools": {
            "ast_check": {"available": True, "mode": "local"},
            "project_validator": {"available": True, "mode": "local"},
            "arabic_utf8_check": {"available": True, "mode": "local"},
            "motion_curve_generator": {"available": True, "mode": "local"},
            "fallback_simulator": {"available": True, "mode": "local"},
            "patch_export": {"available": bool(shutil.which("git")), "mode": "local"},
            "safe_branch_sync": {"available": bool(shutil.which("git")), "mode": "preview_only"},
            "ffmpeg_smoke_test": {"available": bool(shutil.which("ffmpeg")), "mode": "local"},
            "keyframe_extractor": {"available": bool(shutil.which("ffmpeg")), "mode": "local"},
            "loudness_meter": {"available": bool(shutil.which("ffmpeg")), "mode": "local"},
            "media_integrity": {"available": bool(shutil.which("ffprobe")), "mode": "local"},
            "contact_sheet": {"available": importlib.util.find_spec("PIL") is not None, "mode": "optional"},
            "editor_bridge": {
                "available": bool(os.environ.get("SALMA_EDITOR") or os.environ.get("VISUAL") or os.environ.get("EDITOR")),
                "mode": "local",
            },
            "issue_pr_draft": {"available": True, "mode": "artifact_only"},
            "release_bundle": {"available": True, "mode": "local"},
            "seed_vault": {"available": True, "mode": "local"},
        },
    }


def export_git_patch(destination: str | Path, repository: str | Path = ".") -> dict[str, Any]:
    root = Path(repository).resolve()
    result = subprocess.run(
        ["git", "-C", str(root), "diff", "--binary", "HEAD"],
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
    patch_data = bytearray(result.stdout)
    untracked = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--others", "--exclude-standard"],
        capture_output=True,
        check=False,
    )
    if untracked.returncode:
        raise RuntimeError(untracked.stderr.decode("utf-8", errors="replace"))
    for relative_path in untracked.stdout.decode("utf-8", errors="replace").splitlines():
        added = subprocess.run(
            ["git", "-C", str(root), "diff", "--binary", "--no-index", "--", "/dev/null", str(root / relative_path)],
            capture_output=True,
            check=False,
        )
        if added.returncode not in {0, 1}:
            raise RuntimeError(added.stderr.decode("utf-8", errors="replace"))
        patch_data.extend(added.stdout)
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(patch_data)
    return {
        "ok": True,
        "path": str(path),
        "bytes": len(patch_data),
        "untracked_files_included": len(untracked.stdout.decode("utf-8", errors="replace").splitlines()),
    }


def safe_branch_sync(repository: str | Path = ".", patch_path: str | Path | None = None) -> dict[str, Any]:
    result = subprocess.run(
        ["git", "-C", str(repository), "status", "--short", "--branch"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    patch = export_git_patch(patch_path, repository) if patch_path else None
    return {
        "mode": "preview_only",
        "status": result.stdout.splitlines(),
        "patch": patch,
        "note": "No checkout, commit, push, merge, issue, or pull request was created.",
    }


def build_release_bundle(
    project_path: str | Path,
    destination: str | Path,
    readme_path: str | Path | None = None,
) -> dict[str, Any]:
    project = Path(project_path)
    if not project.is_file():
        raise FileNotFoundError(project)
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    files = [project]
    if readme_path and Path(readme_path).is_file():
        files.append(Path(readme_path))
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for item in files:
            if item.stat().st_size > 10_000_000:
                raise ValueError(f"Refusing to bundle file larger than 10 MB: {item}")
            bundle.write(item, arcname=item.name)
    return {"ok": True, "path": str(output), "files": [item.name for item in files]}


def issue_pr_draft(title: str, summary: str, tests: list[str]) -> str:
    checks = "\n".join(f"- [ ] {item}" for item in tests) or "- [ ] Add validation results"
    return (
        f"## {title}\n\n{summary.strip()}\n\n"
        f"## Validation\n{checks}\n\n"
        "## Scope / limitations\n"
        "- Draft only: no issue or pull request was created by this command.\n"
        "- External services and local model files remain user-configured.\n"
    )


def open_in_editor(path: str | Path) -> dict[str, Any]:
    editor = (
        os.environ.get("SALMA_EDITOR")
        or os.environ.get("VISUAL")
        or os.environ.get("EDITOR")
    )
    if not editor:
        return {"ok": False, "error": "Set SALMA_EDITOR, VISUAL, or EDITOR to enable the editor bridge."}
    command = [*shlex.split(editor), str(Path(path).resolve())]
    try:
        process = subprocess.Popen(command, shell=False)
    except OSError as exc:
        return {"ok": False, "error": f"Unable to launch editor: {exc}"}
    return {"ok": True, "pid": process.pid, "editor": command[0]}


def simulate_fallback(reference_available: bool) -> dict[str, Any]:
    ffmpeg_ready = bool(shutil.which("ffmpeg"))
    if reference_available and ffmpeg_ready:
        return {
            "selected": "ffmpeg_image_motion",
            "capability": "real local image-motion clip, not AI synthesis",
            "fallback_used": True,
            "reason": "A reference image and FFmpeg are available.",
        }
    return {
        "selected": "dry_run",
        "capability": "plan only; no video file",
        "fallback_used": True,
        "reason": (
            "FFmpeg reference motion requires both a local image and FFmpeg."
            if not reference_available or not ffmpeg_ready
            else ""
        ),
    }


def seed_vault(
    project_path: str | Path,
    shot_id: str | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    project = load_project(project_path)
    path = workspace_root() / "state" / "seed_vault.json"
    vault: dict[str, Any] = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to read seed vault {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Seed vault must contain a JSON object.")
        vault = data
    project_seeds = vault.setdefault(project.project_id, {})
    if shot_id is None:
        return {"path": str(path), "project_id": project.project_id, "seeds": project_seeds}
    shot = project.find_shot(shot_id)
    chosen = int(seed if seed is not None else shot.generation_params.get("seed", random_seed(shot_id)))
    project_seeds[shot_id] = chosen
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(vault, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(path), "project_id": project.project_id, "shot_id": shot_id, "seed": chosen}


def create_contact_sheet(project_path: str | Path, destination: str | Path) -> dict[str, Any]:
    if importlib.util.find_spec("PIL") is None:
        return {"ok": False, "available": False, "error": "Pillow is not installed."}
    from PIL import Image, ImageDraw, ImageFont

    project = load_project(project_path)
    assets = {asset.asset_id: asset for asset in project.assets}
    tiles = []
    for shot in project.all_shots():
        candidates = [
            uri
            for asset_id in shot.asset_refs
            if asset_id in assets
            for uri in [
                assets[asset_id].uri,
                *assets[asset_id].views.values(),
            ]
            if uri
        ]
        image_path = next((Path(uri) for uri in candidates if Path(uri).is_file()), None)
        if image_path:
            with Image.open(image_path) as source:
                thumb = source.convert("RGB")
                thumb.thumbnail((320, 180))
                tiles.append((shot.shot_id, shot.prompt, thumb.copy()))
    if not tiles:
        return {"ok": False, "available": True, "error": "No local shot reference images are available."}
    columns = 3
    tile_width, tile_height = 360, 250
    rows = (len(tiles) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * tile_width, rows * tile_height), "#17181f")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for index, (shot_id, prompt, thumb) in enumerate(tiles):
        x = (index % columns) * tile_width + 12
        y = (index // columns) * tile_height + 12
        sheet.paste(thumb, (x, y))
        draw.text((x, y + 185), shot_id, fill="#ffffff", font=font)
        draw.text((x, y + 202), prompt[:58], fill="#c9baff", font=font)
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output)
    return {"ok": True, "path": str(output), "tiles": len(tiles)}


def random_seed(shot_id: str) -> int:
    return random.Random(shot_id).randrange(1, 2**30)


def _is_utf8(value: str) -> bool:
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        return False
    return True
