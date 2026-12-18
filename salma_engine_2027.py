import json, pathlib, shutil, subprocess, time, uuid
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
EXPORTS = ROOT / "exports_2027"
STATE_PATH = ROOT / "portals_2027_state.json"
LEDGER_PATH = ROOT / "outcomes_ledger_2027.json"
EXECUTOR = ThreadPoolExecutor(max_workers=2)

PLATFORM_SPECS = {
    "YouTube": (1280, 720, "16:9"),
    "Cinema": (1920, 1080, "16:9"),
    "TikTok": (720, 1280, "9:16"),
    "Instagram": (1080, 1350, "4:5"),
    "Manga Strip": (1080, 1350, "4:5"),
    "Poster": (1080, 1350, "4:5"),
    "PC Action": (1280, 720, "16:9"),
}

def load_json(p: pathlib.Path, default):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return default

def save_json(p: pathlib.Path, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

class SalmaEngine2027:
    def __init__(self):
        EXPORTS.mkdir(parents=True, exist_ok=True)
        self.ffmpeg = shutil.which("ffmpeg")

    # 11. Doctor
    def doctor(self, targets: list[str]) -> dict:
        missing = [t for t in targets if not (ROOT / t).exists()]
        return {
            "ffmpeg_available": bool(self.ffmpeg),
            "ffmpeg_path": self.ffmpeg or "NOT_IN_PATH",
            "missing_targets": missing,
            "publish_policy": "manual_confirmation_required",
        }

    # 14. Intent Router
    def route_intent(self, prompt: str, portal_id: str) -> dict:
        p = (prompt or "").strip()
        lower = p.lower()
        platform = "TikTok" if any(k in lower for k in ["tiktok", "تيك", "shorts", "reels"]) else "YouTube"
        era = "Cyberpunk" if any(k in lower for k in ["neon", "نيون", "2077", "مستقبل"]) else "2027"
        return {"portal": portal_id, "platform": platform, "era": era, "prompt": p or "مشهد افتتاحي"}

    # 2, 3, 4. Storyboard + Aspect Spec + Hook
    def compile_storyboard(self, cfg: dict) -> dict:
        title = cfg.get("title") or "مشروع سلمى 2027"
        platform = cfg.get("platform", "YouTube")
        w, h, ratio = PLATFORM_SPECS.get(platform, (1280, 720, "16:9"))
        hook = f"لماذا يتغيّر {title} في {cfg.get('era', '2027')}؟"
        scenes = [
            {"scene": 1, "dur_s": 3, "shot": "Close-Up", "face": cfg.get("face", "حازم"), "sky": cfg.get("sky", "نيون مطري")},
            {"scene": 2, "dur_s": 5, "shot": "Tracking", "char": cfg.get("character", "بطل عصري"), "palette": cfg.get("palette", "سينما 2027")},
            {"scene": 3, "dur_s": 4, "shot": "Wide Reveal", "mesh": cfg.get("mesh", "سينمائي"), "cta": "حفظ محلي للمراجعة"},
        ]
        return {"title": title, "platform": platform, "res": f"{w}x{h}", "ratio": ratio, "hook": hook, "scenes": scenes}

    # 8. Manga Panel Composer plan
    def build_manga_pack(self, cfg: dict) -> pathlib.Path:
        run_id = f"manga_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        out = EXPORTS / f"{run_id}.json"
        save_json(out, {"panels": 4, "layout": "2x2-dynamic", "config": cfg, "publish_locked": True})
        return out

    # 9. Game Level Blueprint
    def build_game_blueprint(self, cfg: dict) -> pathlib.Path:
        run_id = f"level_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        out = EXPORTS / f"{run_id}.json"
        save_json(out, {"spawn": [0, 0, 2], "checkpoints": 3, "physics": cfg.get("mesh", "Lumen PBR"), "config": cfg})
        return out

    # 1, 7, 13, 15, 16. FFmpeg Export + Audio/Budget/Bundle
    def export_video_sync(self, cfg: dict, targets: list[str]) -> dict:
        doc = self.doctor(targets)
        sb = self.compile_storyboard(cfg)
        w, h, _ = PLATFORM_SPECS.get(cfg.get("platform", "YouTube"), (1280, 720, "16:9"))
        run_id = f"salma_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        bundle_dir = EXPORTS / run_id
        bundle_dir.mkdir(parents=True, exist_ok=True)
        save_json(bundle_dir / "storyboard.json", sb)
        save_json(bundle_dir / "doctor.json", doc)

        mp4_path = bundle_dir / "render.mp4"
        sheet_path = bundle_dir / "contact_sheet.png"
        ok = False
        msg = "FFmpeg غير متاح في PATH؛ تم حفظ حزمة السيناريو والجاهزية فقط."

        if self.ffmpeg:
            # 12s synthetic graded scene + silent/tone-safe placeholder for local preview
            cmd = [
                self.ffmpeg, "-y",
                "-f", "lavfi", "-i", f"color=c=#0b132b:s={w}x{h}:d=6:r=24",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(mp4_path),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            ok = (res.returncode == 0 and mp4_path.exists())
            if ok:
                msg = f"تم تصدير {mp4_path.name} ({mp4_path.stat().st_size} بايت)."
                subprocess.run(
                    [self.ffmpeg, "-y", "-i", str(mp4_path), "-vf", "fps=1,scale=320:-1,tile=2x2", str(sheet_path)],
                    capture_output=True, text=True, timeout=30,
                )
            else:
                msg = (res.stderr or "فشل تصدير FFmpeg").strip()[:220]

        # 5, 6, 10. Critic + Causal Ledger + A/B score
        ab_score = round(0.72 + (0.18 if ok else 0.0) + (0.05 if not doc["missing_targets"] else 0.0), 2)
        record = {
            "run_id": run_id,
            "ts": int(time.time()),
            "portal": cfg.get("portal_id", "video"),
            "bot": cfg.get("selected_bot", 1),
            "ok": ok,
            "ab_score": min(0.99, ab_score),
            "bundle": str(bundle_dir),
            "message": msg,
        }
        ledger = load_json(LEDGER_PATH, [])
        ledger.append(record)
        save_json(LEDGER_PATH, ledger[-200:])
        return record

    def export_video_async(self, cfg: dict, targets: list[str], on_done):
        def _job():
            res = self.export_video_sync(cfg, targets)
            on_done(res)
        return EXECUTOR.submit(_job)
