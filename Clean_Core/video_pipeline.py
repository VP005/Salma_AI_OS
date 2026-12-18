from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable


DEFAULT_WORKSPACE = Path(r"E:\Salma_Workspace")
DEFAULT_OUTPUTS = DEFAULT_WORKSPACE / "outputs" / "generated_videos"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


@dataclass
class ValidationReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resolved_ffmpeg: str | None = None
    script_scenes: list[str] = field(default_factory=list)
    valid_images: list[Path] = field(default_factory=list)


def load_workspace_env(clean_core_dir: Path | None = None) -> dict:
    base = clean_core_dir or (DEFAULT_WORKSPACE / "Clean_Core")
    env_path = Path(os.environ.get("SALMA_ENV_JSON", base / "workspace_env.json"))
    if env_path.is_file():
        try:
            return json.loads(env_path.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def resolve_ffmpeg(ffmpeg_exe: str | os.PathLike | None = None) -> str | None:
    if ffmpeg_exe:
        p = Path(ffmpeg_exe)
        if p.is_file():
            return str(p)
    env_cfg = load_workspace_env()
    for key in ("ffmpeg_path", "ffmpeg_exe"):
        val = env_cfg.get(key)
        if val and Path(val).is_file():
            return str(Path(val))
    return shutil.which("ffmpeg")


def _parse_script(script_path: Path) -> tuple[list[str], str | None]:
    raw = script_path.read_text(encoding="utf-8-sig")
    if not raw.strip():
        return [], "السكريبت العربي فارغ."
    if script_path.suffix.lower() == ".json":
        data = json.loads(raw)
        if isinstance(data, dict):
            shots = data.get("shots") or data.get("scenes") or []
            texts = [
                (s.get("arabic_dialogue_or_vo") or s.get("narration") or s.get("text") or "").strip()
                for s in shots
                if isinstance(s, dict)
            ]
            texts = [t for t in texts if t]
            return texts or [json.dumps(data, ensure_ascii=False)], None
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    return lines, None


def validate_inputs(
    script_path: str | os.PathLike,
    image_paths: Iterable[str | os.PathLike],
    output_mp4: str | os.PathLike,
    ffmpeg_exe: str | os.PathLike | None = None,
    require_ai_provider: bool = False,
) -> ValidationReport:
    report = ValidationReport(ok=True)

    ff = resolve_ffmpeg(ffmpeg_exe)
    report.resolved_ffmpeg = ff
    if not ff:
        report.ok = False
        report.errors.append("مفقود ffmpeg: لم يُعثر على ffmpeg.exe في الوسائط أو workspace_env.json أو PATH.")

    sp = Path(script_path)
    if not sp.is_file():
        report.ok = False
        report.errors.append(f"ملف السكريبت غير موجود: {sp}")
    else:
        try:
            scenes, parse_err = _parse_script(sp)
            if parse_err:
                report.ok = False
                report.errors.append(f"ترميز عربي أو محتوى غير صالح: {parse_err}")
            report.script_scenes = scenes
        except UnicodeDecodeError as exc:
            report.ok = False
            report.errors.append(f"فشل ترميز عربي (UTF-8): {exc}")
        except json.JSONDecodeError as exc:
            report.ok = False
            report.errors.append(f"JSON السكريبت تالف: {exc}")

    imgs = [Path(p) for p in image_paths]
    if not imgs:
        report.ok = False
        report.errors.append("لم تُمرَّر أي صور مرجعية.")
    for img in imgs:
        if not img.is_file() or img.suffix.lower() not in IMAGE_EXTS:
            report.errors.append(f"صورة مفقودة أو صيغتها غير مدعومة: {img}")
            continue
        if img.stat().st_size < 64:
            report.errors.append(f"صورة تالفة أو فارغة: {img}")
            continue
        report.valid_images.append(img)

    if not report.valid_images:
        report.ok = False

    out_path = Path(output_mp4)
    out_drive = out_path.anchor.upper()
    if out_drive.startswith("C:\\") or out_drive.startswith("D:\\"):
        report.warnings.append(f"تحذير: الإخراج على {out_drive}؛ يُفضّل E:\\Salma_Workspace\\outputs\\generated_videos.")
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        report.ok = False
        report.errors.append(f"تعذّر إنشاء مجلد الإخراج {out_path.parent}: {exc}")

    if require_ai_provider and not os.environ.get("SALMA_VIDEO_PROVIDER_URL"):
        report.ok = False
        report.errors.append("غياب API/نموذج فيديو خارجي: اضبط SALMA_VIDEO_PROVIDER_URL أو فعّل fallback المحلي.")

    return report


def build_film(
    script_path: str | os.PathLike,
    image_paths: Iterable[str | os.PathLike],
    output_mp4: str | os.PathLike | None = None,
    ffmpeg_exe: str | os.PathLike | None = None,
    seconds_per_image: float = 5.0,
    audio_path: str | os.PathLike | None = None,
    ai_clip_generator: Callable[[Path, str, Path], Path] | None = None,
) -> dict:
    env_cfg = load_workspace_env()
    out_dir = Path(env_cfg.get("outputs_dir", DEFAULT_OUTPUTS))
    final_out = Path(output_mp4) if output_mp4 else (out_dir / "salma_film.mp4")

    report = validate_inputs(script_path, image_paths, final_out, ffmpeg_exe=ffmpeg_exe)
    if not report.ok:
        raise RuntimeError("فشل التحقق قبل التوليد:\n- " + "\n- ".join(report.errors))

    assert report.resolved_ffmpeg is not None
    clips_dir = final_out.parent / "_clips_tmp"
    clips_dir.mkdir(parents=True, exist_ok=True)

    clip_paths: list[Path] = []
    mode_used = "fallback_ken_burns"

    for idx, img in enumerate(report.valid_images):
        scene_text = report.script_scenes[idx % len(report.script_scenes)] if report.script_scenes else ""
        clip_out = clips_dir / f"shot_{idx:03d}.mp4"

        if ai_clip_generator is not None:
            try:
                generated = ai_clip_generator(img, scene_text, clip_out)
                if generated and Path(generated).is_file():
                    clip_paths.append(Path(generated))
                    mode_used = "ai_provider"
                    continue
            except Exception as exc:
                report.warnings.append(f"تعذّر توليد اللقطة {idx} بالذكاء الاصطناعي ({exc})؛ التحويل إلى Ken Burns.")

        frames = max(1, int(seconds_per_image * 24))
        vf = (
            f"scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,"
            f"zoompan=z='min(zoom+0.0015,1.15)':d={frames}:s=1920x1080:fps=24,"
            f"format=yuv420p"
        )
        cmd = [
            report.resolved_ffmpeg,
            "-y",
            "-loop", "1",
            "-i", str(img),
            "-t", str(seconds_per_image),
            "-vf", vf,
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            str(clip_out),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        clip_paths.append(clip_out)

    concat_list = clips_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in clip_paths),
        encoding="utf-8",
    )

    concat_cmd = [
        report.resolved_ffmpeg,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_list),
    ]
    if audio_path and Path(audio_path).is_file():
        concat_cmd.extend(["-i", str(audio_path), "-c:v", "copy", "-c:a", "aac", "-shortest"])
    else:
        concat_cmd.extend(["-c:v", "copy"])
    concat_cmd.append(str(final_out))

    subprocess.run(concat_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    return {
        "output_mp4": str(final_out),
        "mode": mode_used,
        "shots_count": len(clip_paths),
        "warnings": report.warnings,
    }