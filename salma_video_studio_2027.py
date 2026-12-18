import json, pathlib, shutil, subprocess, time, uuid
from salma_guard_2027 import verify_agents_lock

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
BATTLES_ROOT = ROOT / "exports_2027" / "anime_battles"
OUT_ROOT = ROOT / "exports_2027" / "video_studio"
INDEX_FILE = ROOT / "exports_2027" / "video_studio_index.json"

PRESETS = {
    "tiktok_9x16": (1080, 1920),
    "reels_9x16": (1080, 1920),
    "youtube_16x9": (1920, 1080),
    "square_1x1": (1080, 1080),
}

def check_agents_status() -> dict:
    lock = verify_agents_lock()
    agents_path = ROOT / "spider_learning" / "agents.json"
    count = 0
    if agents_path.exists():
        try:
            raw = json.loads(agents_path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, list):
                count = len(raw)
            elif isinstance(raw, dict):
                count = len(raw.get("agents", raw))
        except Exception:
            count = -1
    return {
        "lock_ok": bool(lock.get("ok")),
        "sha256": lock.get("sha256"),
        "agents_count": count,
        "ffmpeg_available": bool(shutil.which("ffmpeg")),
        "publish_policy": "manual_confirmation_required",
    }

def _build_manga_svg(manifest: dict, page_idx: int, shot: dict) -> str:
    fa = manifest["fighter_a"]["name"]
    fb = manifest["fighter_b"]["name"]
    ca = manifest["fighter_a"]["palette"]["primary"]
    cb = manifest["fighter_b"]["palette"]["primary"]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440">
  <rect width="1080" height="1440" fill="#0b0f19"/>
  <rect x="36" y="36" width="1008" height="410" fill="#111827" stroke="#f8fafc" stroke-width="5"/>
  <circle cx="290" cy="240" r="95" fill="{ca}" fill-opacity="0.45" stroke="#fff" stroke-width="4"/>
  <text x="290" y="255" text-anchor="middle" fill="#fff" font-size="42" font-family="Arial" font-weight="bold">{fa}</text>
  <text x="690" y="250" fill="#facc15" font-size="36" font-family="Arial" font-weight="bold">SHOT #{shot['shot']} ({shot['duration_sec']}s)</text>
  <rect x="36" y="480" width="1008" height="520" fill="#0f172a" stroke="#38bdf8" stroke-width="5"/>
  <circle cx="780" cy="740" r="115" fill="{cb}" fill-opacity="0.45" stroke="#38bdf8" stroke-width="4"/>
  <text x="780" y="755" text-anchor="middle" fill="#fff" font-size="42" font-family="Arial" font-weight="bold">{fb}</text>
  <text x="75" y="560" fill="#e2e8f0" font-size="30" font-family="Arial">{shot['attacker']} VS {shot['defender']}</text>
  <rect x="36" y="1034" width="1008" height="370" fill="#111827" stroke="#f8fafc" stroke-width="5"/>
  <text x="70" y="1125" fill="#fef08a" font-size="28" font-family="Arial">Phase: {shot['phase']}</text>
  <text x="70" y="1185" fill="#cbd5e1" font-size="24" font-family="Arial">{shot['prompt'][:88]}</text>
</svg>"""

def build_manga_and_video(
    battle_id: str | None = None,
    preset: str = "reels_9x16",
    speed: float = 1.0,
    contrast: float = 1.15,
    saturation: float = 1.25,
    custom_width: int | None = None,
    custom_height: int | None = None,
) -> dict:
    status = check_agents_status()
    if not status["lock_ok"]:
        raise RuntimeError(f"Agents lock failed: {status}")

    if battle_id:
        battle_dir = BATTLES_ROOT / battle_id
    else:
        dirs = sorted([d for d in BATTLES_ROOT.iterdir() if d.is_dir()], key=lambda x: x.stat().st_mtime, reverse=True)
        if not dirs:
            raise FileNotFoundError("No battle folders found in exports_2027/anime_battles")
        battle_dir = dirs[0]

    manifest = json.loads((battle_dir / "battle_manifest.json").read_text(encoding="utf-8"))
    job_id = f"vid_{manifest['battle_id']}_{uuid.uuid4().hex[:6]}"
    job_dir = OUT_ROOT / job_id
    manga_dir = job_dir / "manga_pages"
    manga_dir.mkdir(parents=True, exist_ok=True)

    page_paths = []
    for i, shot in enumerate(manifest["shots"], start=1):
        svg_path = manga_dir / f"page_{i:02d}.svg"
        svg_path.write_text(_build_manga_svg(manifest, i, shot), encoding="utf-8")
        page_paths.append(str(svg_path))

    w, h = PRESETS.get(preset, (1080, 1920))
    if custom_width and custom_height:
        w, h = int(custom_width), int(custom_height)

    total_dur = max(5, float(manifest.get("duration_sec", 24)) / max(0.5, float(speed)))
    mp4_path = job_dir / f"{job_id}_{preset}.mp4"
    ffmpeg_cmd = None
    rendered_mp4 = False

    if status["ffmpeg_available"]:
        ca = manifest["fighter_a"]["palette"]["primary"].lstrip("#") or "facc15"
        cb = manifest["fighter_b"]["palette"]["primary"].lstrip("#") or "38bdf8"
        vf = (
            f"eq=contrast={contrast}:saturation={saturation},"
            f"drawbox=x=0:y=0:w=iw:h=ih/6:color=0x{ca}@0.35:t=fill,"
            f"drawbox=x=0:y=ih-ih/6:w=iw:h=ih/6:color=0x{cb}@0.35:t=fill"
        )
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"color=c=#090d16:s={w}x{h}:d={total_dur}:r=24",
            "-f", "lavfi", "-i", f"sine=frequency=220:duration={total_dur}",
            "-vf", vf,
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(mp4_path),
        ]
        proc = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        rendered_mp4 = (proc.returncode == 0 and mp4_path.exists())

    player_html = job_dir / "player.html"
    pages_cards = "\n".join(
        f"<div class='pcard'><object data='manga_pages/{pathlib.Path(p).name}' type='image/svg+xml'></object><div>{pathlib.Path(p).name}</div></div>"
        for p in page_paths
    )
    video_block = (
        f"<video controls autoplay loop src='{mp4_path.name}' style='width:100%;max-height:72vh;background:#000;border-radius:12px;'></video>"
        if rendered_mp4
        else "<div class='warn'>لم يتم إنشاء MP4 لأن ffmpeg غير مثبت في PATH. راجع صفحات المانغا والـ manifest أدناه.</div>"
    )
    player_html.write_text(f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"/><title>{job_id}</title>
<style>body{{background:#070b14;color:#e2e8f0;font-family:system-ui;padding:20px;max-width:1100px;margin:auto}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;margin-top:16px}}
.pcard{{background:#0f172a;padding:8px;border-radius:10px;border:1px solid #1e293b}}
.pcard object{{width:100%;height:260px}}
.warn{{background:#451a03;border:1px solid #f59e0b;padding:16px;border-radius:10px}}</style></head>
<body><h2>{manifest['fighter_a']['name']} VS {manifest['fighter_b']['name']} — {preset}</h2>
{video_block}
<h3>صفحات المانغا المولّدة</h3><div class="grid">{pages_cards}</div></body></html>""", encoding="utf-8")

    record = {
        "job_id": job_id,
        "battle_id": manifest["battle_id"],
        "preset": preset,
        "resolution": f"{w}x{h}",
        "rendered_mp4": rendered_mp4,
        "mp4_path": str(mp4_path) if rendered_mp4 else None,
        "player_html": str(player_html),
        "manga_pages_count": len(page_paths),
        "agents_status": status,
        "created_at": int(time.time()),
    }
    idx = []
    if INDEX_FILE.exists():
        try:
            idx = json.loads(INDEX_FILE.read_text(encoding="utf-8-sig"))
        except Exception:
            idx = []
    idx.append(record)
    INDEX_FILE.write_text(json.dumps(idx[-200:], ensure_ascii=False, indent=2), encoding="utf-8")
    return record
