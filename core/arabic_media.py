from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
from pathlib import Path
from typing import Iterable


ARABIC_RANGE = re.compile(r"[\u0600-\u06ff\u0750-\u077f]")


def text_status(text: str) -> dict:
    try:
        text.encode("utf-8", errors="strict")
        utf8 = True
    except UnicodeEncodeError:
        utf8 = False
    return {
        "utf8": utf8,
        "contains_arabic": bool(ARABIC_RANGE.search(text)),
        "reshaper_available": importlib.util.find_spec("arabic_reshaper") is not None,
        "bidi_available": importlib.util.find_spec("bidi") is not None,
    }


def find_font(font_name: str = "Noto Sans Arabic") -> str | None:
    fc_match = shutil.which("fc-match")
    if fc_match:
        result = subprocess.run(
            [fc_match, "-f", "%{file}", font_name],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    for directory in (Path("/usr/share/fonts"), Path("C:/Windows/Fonts"), Path("E:/Salma_Workspace/fonts")):
        if directory.is_dir():
            matches = list(directory.rglob("*Arabic*.ttf")) + list(directory.rglob("Noto*.ttf"))
            if matches:
                return str(matches[0])
    return None


def escape_srt(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("-->", "-\\->")


def escape_ass(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("\n", "\\N")
    )


def write_srt(cues: Iterable[dict], destination: str | Path) -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks = []
    for index, cue in enumerate(cues, start=1):
        start = float(cue.get("start_sec", 0))
        duration = float(cue.get("duration_sec") or 3)
        blocks.append(
            f"{index}\n{_timestamp(start)} --> {_timestamp(start + duration)}\n"
            f"{escape_srt(str(cue.get('text', '')).strip())}\n"
        )
    path.write_text("\n".join(blocks), encoding="utf-8", newline="\n")
    return path


def write_ass(cues: Iterable[dict], destination: str | Path, font_name: str = "Noto Sans Arabic") -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n"
        "WrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,"
        "OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
        "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
        "Alignment,MarginL,MarginR,MarginV,Encoding\n"
        f"Style: Arabic,{font_name},64,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H80000000,0,0,0,0,100,100,0,0,1,3,1,2,80,80,50,1\n\n"
        "[Events]\nFormat: Start,End,Text\n"
    )
    events = []
    for cue in cues:
        start = float(cue.get("start_sec", 0))
        duration = float(cue.get("duration_sec") or 3)
        events.append(
            f"Dialogue: 0,{_ass_timestamp(start)},{_ass_timestamp(start + duration)},"
            f"Arabic,,0,0,0,,{escape_ass(str(cue.get('text', '')).strip())}"
        )
    path.write_text(header + "\n".join(events) + "\n", encoding="utf-8", newline="\n")
    return path


def mix_stems(
    stems: Iterable[str | Path],
    destination: str | Path,
    ffmpeg_exe: str | None = None,
) -> dict:
    ffmpeg = ffmpeg_exe or shutil.which("ffmpeg")
    paths = [Path(stem) for stem in stems]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        return {"ok": False, "reason": "missing_stems", "missing": missing}
    if not ffmpeg:
        return {"ok": False, "reason": "ffmpeg_not_found"}
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg, "-y"]
    for path in paths:
        command.extend(["-i", str(path)])
    inputs = "".join(f"[{index}:a]" for index in range(len(paths)))
    command.extend([
        "-filter_complex",
        f"{inputs}amix=inputs={len(paths)}:normalize=1[aout]",
        "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(output),
    ])
    result = subprocess.run(command, capture_output=True, text=True, timeout=1800)
    return {
        "ok": result.returncode == 0,
        "reason": None if result.returncode == 0 else "ffmpeg_failed",
        "output": str(output) if result.returncode == 0 else None,
        "stderr": (result.stderr or "")[-2000:],
    }


def loudness_lufs(media_path: str | Path, ffmpeg_exe: str | None = None) -> dict:
    ffmpeg = ffmpeg_exe or shutil.which("ffmpeg")
    media = Path(media_path)
    if not media.is_file():
        return {"ok": False, "reason": "missing_media"}
    if not ffmpeg:
        return {"ok": False, "reason": "ffmpeg_not_found"}
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(media), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=300,
    )
    match = re.search(r"I:\s*(-?[\d.]+)\s*LUFS", result.stderr or "")
    return {
        "ok": result.returncode == 0,
        "lufs": float(match.group(1)) if match else None,
        "reason": None if result.returncode == 0 else "ffmpeg_failed",
        "stderr": (result.stderr or "")[-4000:],
    }


def _timestamp(seconds: float) -> str:
    millis = max(0, round(seconds * 1000))
    hours, remainder = divmod(millis, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"


def _ass_timestamp(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100))
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    secs, centis = divmod(remainder, 100)
    return f"{hours}:{minutes:02}:{secs:02}.{centis:02}"
