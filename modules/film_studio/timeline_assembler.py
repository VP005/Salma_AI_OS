from dataclasses import dataclass, field
from pathlib import Path
import shutil
import subprocess

@dataclass
class ClipSpec:
    path: str
    speed: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0

@dataclass
class TimelineSpec:
    clips: list[ClipSpec] = field(default_factory=list)
    audio_path: str | None = None
    output_path: str = r"E:\Salma_Film_Test\assembled_output.mp4"
    width: int = 1080
    height: int = 1920
    fps: int = 30

def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg")

def _atempo_chain(speed: float) -> list[str]:
    if abs(speed - 1.0) < 1e-3:
        return []
    factors: list[float] = []
    remaining = float(speed)
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(remaining)
    return [f"atempo={f:.3f}" for f in factors]

def build_ffmpeg_command(spec: TimelineSpec, ffmpeg_exe: str = "ffmpeg") -> list[str]:
    if not spec.clips:
        raise ValueError("TimelineSpec requires at least one clip.")

    cmd: list[str] = [ffmpeg_exe, "-y"]
    for clip in spec.clips:
        cmd.extend(["-i", str(Path(clip.path))])

    audio_idx: int | None = None
    if spec.audio_path:
        audio_idx = len(spec.clips)
        cmd.extend(["-i", str(Path(spec.audio_path))])

    filters: list[str] = []
    v_labels: list[str] = []

    for i, clip in enumerate(spec.clips):
        speed = max(0.25, min(4.0, float(clip.speed)))
        v_chain = [
            f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=decrease",
            f"pad={spec.width}:{spec.height}:(ow-iw)/2:(oh-ih)/2",
            f"fps={spec.fps}",
            f"setpts=PTS/{speed:.3f}",
        ]
        if clip.fade_in > 0:
            v_chain.append(f"fade=t=in:st=0:d={clip.fade_in:.2f}")
        if clip.fade_out > 0:
            v_chain.append(f"fade=t=out:d={clip.fade_out:.2f}")
        label = f"v{i}"
        filters.append(f"[{i}:v]" + ",".join(v_chain) + f"[{label}]")
        v_labels.append(f"[{label}]")

    concat_v = "".join(v_labels) + f"concat=n={len(spec.clips)}:v=1:a=0[vout]"
    filters.append(concat_v)

    map_audio: list[str] = []
    if audio_idx is not None:
        filters.append(f"[{audio_idx}:a]aresample=48000[aout]")
        map_audio = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-shortest"]

    out_path = Path(spec.output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        *map_audio,
        str(out_path),
    ])
    return cmd

def assemble_timeline(spec: TimelineSpec, dry_run: bool = True, timeout: int = 300) -> dict:
    ffmpeg_exe = find_ffmpeg() or "ffmpeg"
    cmd = build_ffmpeg_command(spec, ffmpeg_exe=ffmpeg_exe)
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "ffmpeg_found": shutil.which("ffmpeg") is not None,
            "command": cmd,
        }
    if not shutil.which("ffmpeg"):
        return {"ok": False, "reason": "ffmpeg_not_found", "command": cmd}
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "output_path": spec.output_path,
        "stderr_tail": (proc.stderr or "")[-600:],
    }
