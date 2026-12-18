from __future__ import annotations

import importlib.util
import json
import math
import os
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

RESOLUTION_PRESETS: dict[str, tuple[int, int, float]] = {
    "draft_720p": (1280, 720, 0.5),
    "cinema_1080p": (1920, 1080, 1.0),
    "cinema_4k": (3840, 2160, 3.0),
    "master_8k": (7680, 4320, 9.0),
}
ALLOWED_FPS: tuple[int, ...] = (24, 30, 60)

@dataclass(frozen=True)
class BridgePreset:
    name: str
    width: int
    height: int
    fps: int
    estimated_mb_per_min: float

@dataclass
class ShotErrorRecord:
    shot_index: int
    chapter_index: int
    job_id: str
    stage: str
    message: str

@dataclass
class ValidationReport:
    ok: bool
    capability_state: str
    workspace_root: Path
    outputs_dir: Path
    free_bytes: int
    required_bytes: int
    ffmpeg_path: str | None
    pipeline_found: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

@dataclass
class BridgeRunResult:
    job_id: str
    preset: BridgePreset
    mode: str
    output_mp4: Path | None
    manifest_path: Path
    chapters_completed: list[int]
    chapters_remaining: list[int]
    shot_errors: list[ShotErrorRecord]
    validation: ValidationReport

def resolve_preset(preset_name: str, fps: int = 24) -> BridgePreset:
    key = preset_name.strip().lower()
    if key not in RESOLUTION_PRESETS:
        raise ValueError(f"Unsupported preset '{preset_name}'.")
    if fps not in ALLOWED_FPS:
        raise ValueError(f"Unsupported FPS '{fps}'.")
    width, height, base_mb = RESOLUTION_PRESETS[key]
    return BridgePreset(key, width, height, fps, round(base_mb * (fps / 24.0), 2))

def check_workspace_space(
    workspace_root: Path,
    outputs_dir: Path,
    preset: BridgePreset,
    shots_count: int,
    seconds_per_shot: float = 3.0,
    safety_margin_bytes: int = 512 * 1024 * 1024,
    disk_usage_fn: Callable[[Path], Any] = shutil.disk_usage,
) -> ValidationReport:
    ffmpeg_path = shutil.which("ffmpeg")
    pipeline_found = (workspace_root / "Clean_Core" / "video_pipeline.py").is_file()
    target = workspace_root if workspace_root.exists() else outputs_dir.parent
    free_bytes = int(getattr(disk_usage_fn(target), "free", 0))
    total_minutes = max((shots_count * seconds_per_shot) / 60.0, 0.1)
    required_bytes = int(math.ceil(total_minutes * preset.estimated_mb_per_min * 1024 * 1024)) + safety_margin_bytes
    errors = [] if free_bytes >= required_bytes else [f"Insufficient disk space on {workspace_root}."]
    warnings = []
    if not pipeline_found:
        warnings.append("Clean_Core/video_pipeline.py not found.")
    if ffmpeg_path is None:
        warnings.append("ffmpeg not found in PATH.")
        capability_state = "dry_run_only"
    elif pipeline_found:
        capability_state = "local_ready"
    else:
        capability_state = "http_provider"
    return ValidationReport(
        ok=len(errors) == 0,
        capability_state=capability_state,
        workspace_root=workspace_root,
        outputs_dir=outputs_dir,
        free_bytes=free_bytes,
        required_bytes=required_bytes,
        ffmpeg_path=ffmpeg_path,
        pipeline_found=pipeline_found,
        errors=errors,
        warnings=warnings,
    )

def _load_clean_pipeline(pipeline_path: Path) -> Any | None:
    if not pipeline_path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("salma_clean_video_pipeline", str(pipeline_path))
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def chunk_shots(shots: Iterable[dict[str, Any]], shots_per_chapter: int = 4) -> list[list[dict[str, Any]]]:
    if shots_per_chapter < 1:
        raise ValueError("shots_per_chapter must be >= 1")
    items = list(shots)
    return [items[i : i + shots_per_chapter] for i in range(0, len(items), shots_per_chapter)] if items else []

def run_one_click_bridge(
    *,
    script_text: str,
    reference_images: list[str],
    shots: list[dict[str, Any]],
    preset_name: str = "cinema_1080p",
    fps: int = 24,
    shots_per_chapter: int = 4,
    workspace_root: Path = Path(r"E:\Salma_Workspace"),
    outputs_dir: Path = Path(r"E:\Salma_Workspace\outputs\generated_videos"),
    resume_manifest_path: Path | None = None,
    ai_clip_generator: Callable[[dict[str, Any], BridgePreset, str], Path] | None = None,
    build_film_fn: Callable[..., Any] | None = None,
    disk_usage_fn: Callable[[Path], Any] = shutil.disk_usage,
    job_id: str | None = None,
) -> BridgeRunResult:
    preset = resolve_preset(preset_name, fps)
    workspace_root, outputs_dir = Path(workspace_root), Path(outputs_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    run_job_id = job_id or f"job_{uuid.uuid4().hex[:12]}"
    seconds_per_shot = sum(float(s.get("duration", 3.0)) for s in shots) / max(len(shots), 1) if shots else 3.0
    validation = check_workspace_space(workspace_root, outputs_dir, preset, max(len(shots), 1), seconds_per_shot, disk_usage_fn=disk_usage_fn)
    completed_chapters: set[int] = set()
    shot_errors: list[ShotErrorRecord] = []
    if resume_manifest_path and Path(resume_manifest_path).is_file():
        prior = json.loads(Path(resume_manifest_path).read_text(encoding="utf-8"))
        completed_chapters.update(int(x) for x in prior.get("chapters_completed", []))
        run_job_id = str(prior.get("job_id") or run_job_id)
    chapters = chunk_shots(shots, shots_per_chapter)
    chapters_remaining: list[int] = []
    for chap_idx, chap_shots in enumerate(chapters):
        if chap_idx in completed_chapters:
            continue
        chap_failed = False
        for local_idx, shot in enumerate(chap_shots):
            if ai_clip_generator is not None:
                try:
                    ai_clip_generator(shot, preset, run_job_id)
                except Exception as exc:
                    chap_failed = True
                    shot_errors.append(ShotErrorRecord(chap_idx * shots_per_chapter + local_idx, chap_idx, run_job_id, "ai_clip_generator", str(exc)))
        (chapters_remaining if chap_failed else completed_chapters).append(chap_idx) if chap_failed else completed_chapters.add(chap_idx)
    script_file = outputs_dir / f"{run_job_id}_script.txt"
    script_file.write_text(script_text, encoding="utf-8")
    output_mp4: Path | None = None
    mode = "dry_run_plan"
    if validation.ok and validation.ffmpeg_path:
        if build_film_fn is None:
            mod = _load_clean_pipeline(workspace_root / "Clean_Core" / "video_pipeline.py")
            build_film_fn = getattr(mod, "build_film", None) if mod else None
        if callable(build_film_fn):
            candidate_mp4 = outputs_dir / f"{run_job_id}_{preset.name}.mp4"
            res = build_film_fn(str(script_file), list(reference_images), str(candidate_mp4), validation.ffmpeg_path, seconds_per_image=seconds_per_shot)
            output_mp4 = Path(res["output_mp4"]) if isinstance(res, dict) and "output_mp4" in res else candidate_mp4
            mode = str(res.get("mode", "clean_core_build_film")) if isinstance(res, dict) else "clean_core_build_film"
        else:
            mode = "fallback_ken_burns"
    manifest_path = outputs_dir / f"{run_job_id}_manifest.json"
    manifest_path.write_text(json.dumps({
        "job_id": run_job_id,
        "preset": preset.__dict__,
        "capability_state": validation.capability_state,
        "mode": mode,
        "output_mp4": str(output_mp4) if output_mp4 else None,
        "chapters_completed": sorted(completed_chapters),
        "chapters_remaining": chapters_remaining,
        "shot_errors": [e.__dict__ for e in shot_errors],
        "env_ffmpeg_hint": os.environ.get("SALMA_FFMPEG_PATH") or validation.ffmpeg_path,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return BridgeRunResult(run_job_id, preset, mode, output_mp4, manifest_path, sorted(completed_chapters), chapters_remaining, shot_errors, validation)
def serialize_bridge_status(
    *,
    workspace_root: Path = Path(r"E:\Salma_Workspace"),
    outputs_dir: Path = Path(r"E:\Salma_Workspace\outputs\generated_videos"),
    preset_name: str = "cinema_1080p",
    fps: int = 24,
    shots_count: int = 1,
) -> dict[str, Any]:
    preset = resolve_preset(preset_name=preset_name, fps=fps)
    report = check_workspace_space(
        workspace_root=Path(workspace_root),
        outputs_dir=Path(outputs_dir),
        preset=preset,
        shots_count=max(shots_count, 1),
    )
    return {
        "ok": report.ok,
        "capability_state": report.capability_state,
        "label": "local_ready" if (report.ok and report.capability_state == "local_ready") else "dry_run_only",
        "preset": preset.__dict__,
        "workspace_root": str(report.workspace_root),
        "outputs_dir": str(report.outputs_dir),
        "free_bytes": report.free_bytes,
        "required_bytes": report.required_bytes,
        "ffmpeg_path": report.ffmpeg_path,
        "pipeline_found": report.pipeline_found,
        "errors": report.errors,
        "warnings": report.warnings,
    }


def run_one_click_bridge_for_ui(payload: dict[str, Any]) -> dict[str, Any]:
    workspace_root = Path(payload.get("workspace_root") or r"E:\Salma_Workspace")
    outputs_dir = Path(payload.get("outputs_dir") or r"E:\Salma_Workspace\outputs\generated_videos")
    preset_name = str(payload.get("preset_name") or payload.get("size_preset") or "cinema_1080p")
    fps = int(payload.get("fps") or 24)
    shots = list(payload.get("shots") or [])
    references = list(payload.get("reference_images") or [])
    script_text = str(payload.get("script_text") or "")
    shots_per_chapter = int(payload.get("shots_per_chapter") or 4)
    resume_raw = payload.get("resume_manifest_path")
    resume_path = Path(resume_raw) if resume_raw else None

    result = run_one_click_bridge(
        script_text=script_text,
        reference_images=references,
        shots=shots,
        preset_name=preset_name,
        fps=fps,
        shots_per_chapter=shots_per_chapter,
        workspace_root=workspace_root,
        outputs_dir=outputs_dir,
        resume_manifest_path=resume_path,
    )

    return {
        "ok": result.validation.ok and len(result.chapters_remaining) == 0,
        "job_id": result.job_id,
        "capability_state": result.validation.capability_state,
        "mode": result.mode,
        "output_mp4": str(result.output_mp4) if result.output_mp4 else None,
        "manifest_path": str(result.manifest_path),
        "chapters_completed": result.chapters_completed,
        "chapters_remaining": result.chapters_remaining,
        "shot_errors": [err.__dict__ for err in result.shot_errors],
        "validation_errors": result.validation.errors,
        "validation_warnings": result.validation.warnings,
    }