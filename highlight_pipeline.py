import glob, json, os, re, subprocess, sys

base = r"E:\Salma_AI_OS"
if base not in sys.path:
    sys.path.insert(0, base)

incoming_dir = os.path.join(base, "incoming_clips")
videos_dir = os.path.join(base, "videos")
ready_dir = os.path.join(base, "videos", "ready_shorts")
packs_dir = os.path.join(base, "studio_packs")
plan_path = os.path.join(base, "publish_plan.json")
os.makedirs(incoming_dir, exist_ok=True)
os.makedirs(ready_dir, exist_ok=True)
os.makedirs(packs_dir, exist_ok=True)

def find_ffmpeg():
    # 1) Check common & project locations
    for c in [
        os.path.join(base, "ffmpeg.exe"),
        os.path.join(base, "bin", "ffmpeg.exe"),
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\ffmpeg\ffmpeg.exe",
    ]:
        if os.path.exists(c):
            return c
    # 2) Search inside E:\Salma_AI_OS and local user tools
    for root_dir in [base, os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages")]:
        if root_dir and os.path.isdir(root_dir):
            for hit in glob.glob(os.path.join(root_dir, "**", "ffmpeg.exe"), recursive=True):
                if os.path.isfile(hit):
                    return hit
    # 3) Try imageio_ffmpeg if installed
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    # 4) Try vp0_master _resolve_ffmpeg
    try:
        import vp0_master
        for obj in vars(vp0_master).values():
            if isinstance(obj, type) and hasattr(obj, "_resolve_ffmpeg"):
                inst = object.__new__(obj)
                inst.work_dir = base
                ff_cand = inst._resolve_ffmpeg()
                if ff_cand and os.path.exists(ff_cand):
                    return ff_cand
    except Exception:
        pass
    return "ffmpeg"

def get_video_duration(ff, path):
    try:
        r = subprocess.run([ff, "-i", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        for ln in r.stderr.splitlines():
            if "Duration:" in ln:
                h, m, s = ln.split("Duration:")[1].split(",")[0].strip().split(":")
                return float(h) * 3600 + float(m) * 60 + float(s)
    except Exception:
        pass
    return 0.0

def detect_highlight_windows(ff, path, clip_len=15.0, top_k=4):
    dur = get_video_duration(ff, path)
    if dur <= 4.0:
        return [(0.0, max(3.0, dur), 0.5)]
    candidates = []
    try:
        # Detect visual scene changes as candidate action timestamps
        r = subprocess.run(
            [ff, "-i", path, "-vf", "select='gt(scene,0.22)',showinfo", "-vsync", "vfr", "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=45
        )
        for ln in r.stderr.splitlines():
            m = re.search(r"pts_time:([0-9]+(?:\.[0-9]+)?)", ln)
            if m:
                t = float(m.group(1))
                candidates.append(t)
    except Exception:
        pass

    if not candidates:
        step = max(4.0, dur / (top_k + 1))
        candidates = [round(step * (i + 1), 2) for i in range(top_k)]

    # Score candidate windows by spacing and spread across video
    windows = []
    for t in candidates:
        st = max(0.0, min(t - 2.0, max(0.0, dur - clip_len)))
        score = round(0.6 + (t / max(1.0, dur)) * 0.4, 3)
        if all(abs(st - w[0]) >= max(5.0, clip_len * 0.6) for w in windows):
            windows.append((round(st, 2), round(min(clip_len, max(10.0, min(20.0, dur - st))), 2), score))
        if len(windows) >= top_k:
            break

    if not windows:
        windows.append((0.0, min(clip_len, dur), 0.5))
    return windows

def extract_subclip(ff, src_path, start_sec, dur_sec, out_path):
    cmd = [
        ff, "-y", "-ss", str(start_sec), "-t", str(dur_sec), "-i", src_path,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-af", "acompressor=threshold=-18dB:ratio=3:attack=10:release=150,loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "128k", out_path
    ]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    return r.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 100_000

ff = find_ffmpeg()

# Collect real/source clips from incoming_clips first, then non-generated videos
source_pool = []
for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov"):
    source_pool.extend(glob.glob(os.path.join(incoming_dir, ext)))

if not source_pool:
    for ext in ("*.mp4", "*.mkv", "*.webm"):
        for p in glob.glob(os.path.join(videos_dir, ext)):
            bn = os.path.basename(p).lower()
            if not bn.startswith(("_seg_", "_tmp_", "_mrg_")):
                source_pool.append(p)

source_pool = sorted(set(source_pool), key=lambda p: os.path.getmtime(p), reverse=True)
print(f"Source pool count: {len(source_pool)}")
for p in source_pool:
    print("  Source:", p, f"({round(os.path.getsize(p)/(1024*1024), 2)} MB)")

if not source_pool:
    print("No source video found in incoming_clips or videos.")
    raise SystemExit(1)

chosen_src = source_pool[0]
wins = detect_highlight_windows(ff, chosen_src, clip_len=15.0, top_k=4)
print("Detected highlight windows (start_s, dur_s, score):", wins)

cats = ["best_clips", "missions", "traps", "secret_spots"]
extracted_clips = []
tmp_dir = os.path.join(base, "videos", "highlights_raw")
os.makedirs(tmp_dir, exist_ok=True)

for idx, (st, dl, sc) in enumerate(wins):
    cat = cats[idx % len(cats)]
    raw_out = os.path.join(tmp_dir, f"hl_{idx+1}_{cat}.mp4")
    if extract_subclip(ff, chosen_src, st, dl, raw_out):
        extracted_clips.append((cat, raw_out, st, dl, sc))
        print(f"  Extracted [{cat}] {st}s..{round(st+dl,2)}s -> {raw_out}")

# Load studio_engine if present to render 9:16 studio clips
rendered_items = []
try:
    import studio_engine
    class DummyRunner:
        work_dir = base
        def _resolve_ffmpeg(self):
            return ff
    dr = DummyRunner()
    for idx, (cat, raw_v, st, dl, sc) in enumerate(extracted_clips, start=1):
        final_v = studio_engine.render_studio_clip(dr, raw_v, category=cat, duration_sec=int(dl))
        scr_path = os.path.join(packs_dir, f"{cat}_script.txt")
        scr_txt = open(scr_path, "r", encoding="utf-8").read().strip() if os.path.exists(scr_path) else f"GTA 6 {cat} highlight clip."
        rendered_items.append({
            "slot": idx,
            "video": final_v,
            "category": cat,
            "window": {"start_sec": st, "duration_sec": dl, "score": sc},
            "script": scr_txt,
            "youtube": {"title": f"GTA 6 {cat.replace('_',' ').title()} Highlight #{idx}", "description": scr_txt, "status": "ready"},
            "tiktok": {"title": f"GTA 6 {cat.replace('_',' ').title()} #{idx}", "description": scr_txt, "status": "ready"},
        })
        print(f"  Rendered studio clip [{cat}] -> {final_v}")
except Exception as e:
    print("Studio engine render note:", e)

if rendered_items and os.path.exists(plan_path):
    try:
        plan = json.load(open(plan_path, "r", encoding="utf-8"))
        if not isinstance(plan, dict):
            plan = {}
    except Exception:
        plan = {}
    existing = plan.get("items", [])
    if not isinstance(existing, list):
        existing = []
    # Prepend fresh highlight items at top so slot 1 is the best detected highlight
    plan["items"] = rendered_items + existing
    for i, it in enumerate(plan["items"], start=1):
        it["slot"] = i
    json.dump(plan, open(plan_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"Updated publish_plan.json with {len(rendered_items)} new highlight slot(s) at top.")
