import glob, json, os, random, re, shutil, subprocess, sys

BASE_DIR = r"E:\Salma_AI_OS"
DOWNLOADS_DIR = os.path.join(BASE_DIR, "vp0_media", "downloads")
INCOMING_DIR = os.path.join(BASE_DIR, "incoming_clips")
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")
PLAN_PATH = os.path.join(BASE_DIR, "publish_plan.json")

for d in (DOWNLOADS_DIR, INCOMING_DIR, READY_DIR):
    os.makedirs(d, exist_ok=True)

PACKS = [
    {
        "hook": "GTA 6 ACTION & MYSTERY!",
        "caption": "High-Speed Chases, Supercars & Secret Spots in Leonida",
        "riddle": "RIDDLE: Which state & city lead GTA 6? (L _ _ _ _ _ A / V _ _ _  C _ _ _)",
        "code": "SECRET / CODE TIP: Check neon rooftops, pursuit alleys & hidden map spots!",
        "title": "GTA 6 Action, Supercars, Secret Spots & Riddle #GTA6 #ViceCity #Gaming",
        "desc": "Exciting GTA 6 9x16 action short with music, captions, cars, locations, codes/secrets & riddle! #GTA6 #GrandTheftAuto6 #ViceCity #Leonida #Gaming #TikTok",
    },
    {
        "hook": "GTA 6 CARS, PLACES & RIDDLE!",
        "caption": "Vice City Nights, Stunts & Hidden Mysteries Unlocked",
        "riddle": "CHALLENGE: Spot the getaway car & secret coastal hideout!",
        "code": "CODE / SECRET HUNT: Watch traffic routes, stunt ramps & night neon zones!",
        "title": "GTA 6 Fast Cars, Places, Secrets & Riddle #GTA6 #Gaming #Shorts",
        "desc": "High-energy GTA 6 vertical highlight with sound, captions, cars, places & riddle! #GTA6 #Cars #Gaming #TikTok",
    },
]

def get_ffmpeg():
    ff = shutil.which("ffmpeg")
    if ff and os.path.isfile(ff):
        return ff
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    return None

def ensure_yt_dlp():
    try:
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            return True
    except Exception:
        pass
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "yt-dlp"], capture_output=True, text=True, timeout=180)
    return r.returncode == 0

def fetch_gta6_action(query=""):
    if not ensure_yt_dlp():
        print("yt-dlp unavailable.")
        return None
    q = (query or "").strip()
    queries = (
        [q] if q.startswith(("http://", "https://", "ytsearch"))
        else [f"ytsearch2:{q}" if q else "ytsearch2:GTA 6 action gameplay chase stunts cars", "ytsearch2:GTA 6 official trailer gameplay vice city"]
    )
    tpl = os.path.join(DOWNLOADS_DIR, "%(title).50s_%(id)s.%(ext)s")
    for item_q in queries:
        cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best", "--merge-output-format", "mp4", "-o", tpl, item_q]
        print("Searching & downloading:", item_q)
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if res.returncode == 0:
            break
    vids = sorted(
        [f for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov") for f in glob.glob(os.path.join(DOWNLOADS_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 1_500_000],
        key=os.path.getmtime, reverse=True,
    )
    if not vids:
        print("No downloaded video found.")
        return None
    dst = os.path.join(INCOMING_DIR, os.path.basename(vids[0]))
    shutil.copy2(vids[0], dst)
    print("Saved source clip:", dst)
    return dst

def probe_dur(ffmpeg, path):
    p = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True)
    txt = (p.stderr or "") + chr(10) + (p.stdout or "")
    m = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)").search(txt)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 40.0

def esc_txt(s):
    return (s or "").replace("\\", "/").replace(":", "\\:").replace("'", "").replace("%", " pct")

def build_ultimate_short(duration_sec=32):
    ffmpeg = get_ffmpeg()
    if not ffmpeg:
        print("ffmpeg not available.")
        return None
    srcs = sorted(
        [f for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov") for f in glob.glob(os.path.join(INCOMING_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 1_500_000],
        key=os.path.getmtime, reverse=True,
    )
    if not srcs:
        print("No clip in incoming_clips.")
        return None

    src = srcs[0]
    dur = probe_dur(ffmpeg, src)
    pack = random.choice(PACKS)

    seg_len = max(12.0, min(18.0, float(duration_sec) / 2.0))
    max_s = max(0.0, dur - seg_len)
    s1 = min(max_s, max(2.0, dur * 0.20))
    s2 = min(max_s, max(s1 + seg_len * 0.5, dur * 0.58))

    t1 = os.path.join(READY_DIR, "_g6_s1.mp4")
    t2 = os.path.join(READY_DIR, "_g6_s2.mp4")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", os.path.splitext(os.path.basename(src))[0])[:26]
    out_mp4 = os.path.join(READY_DIR, f"{stem}_GTA6_9x16_PRO.mp4")

    vf_9x16 = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=contrast=1.08:saturation=1.15"
    for ss, seg_out in ((s1, t1), (s2, t2)):
        cmd = [ffmpeg, "-y", "-ss", f"{ss:.2f}", "-t", f"{seg_len:.2f}", "-i", src, "-vf", vf_9x16, "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", seg_out]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or not os.path.isfile(seg_out):
            print("Segment error:", (r.stderr or "")[-250:])
            return None

    lst = os.path.join(READY_DIR, "_g6_list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for seg_p in (t1, t2):
            f.write(f"file '{seg_p.replace(chr(92), '/')}'\n")

    merged = os.path.join(READY_DIR, "_g6_merged.mp4")
    rc = subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", merged], capture_output=True, text=True)
    if rc.returncode != 0 or not os.path.isfile(merged):
        print("Merge error:", (rc.stderr or "")[-250:])
        return None

    tot = max(10.0, probe_dur(ffmpeg, merged))
    half = tot * 0.5
    fc = (
        f"[0:v]drawbox=x=40:y=115:w=1000:h=86:color=black@0.65:t=fill,"
        f"drawtext=text='{esc_txt(pack['hook'])}':fontcolor=yellow:fontsize=42:x=(w-text_w)/2:y=136,"
        f"drawbox=x=40:y=1525:w=1000:h=150:color=black@0.72:t=fill,"
        f"drawtext=text='{esc_txt(pack['caption'])}':fontcolor=white:fontsize=30:x=(w-text_w)/2:y=1545:enable='lt(t,{half:.1f})',"
        f"drawtext=text='{esc_txt(pack['riddle'])}':fontcolor=cyan:fontsize=27:x=(w-text_w)/2:y=1545:enable='gte(t,{half:.1f})',"
        f"drawtext=text='{esc_txt(pack['code'])}':fontcolor=lime:fontsize=25:x=(w-text_w)/2:y=1608[vout];"
        f"[0:a]volume=1.35,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
        f"anoisesrc=color=pink:amplitude=0.045:duration={tot:.1f},highpass=f=180,lowpass=f=2400,tremolo=f=4:d=0.65,aformat=sample_fmts=fltp:channel_layouts=stereo[a1];"
        f"[a0][a1]amix=inputs=2:duration=first:weights=1.0 0.45[aout]"
    )
    rf = subprocess.run(
        [ffmpeg, "-y", "-i", merged, "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_mp4],
        capture_output=True, text=True,
    )
    for tmp in (t1, t2, lst, merged):
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass

    if rf.returncode != 0 or not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) < 200_000:
        fb = subprocess.run(
            [ffmpeg, "-y", "-i", src, "-ss", f"{s1:.2f}", "-t", f"{min(dur, float(duration_sec)):.2f}", "-vf", vf_9x16, "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_mp4],
            capture_output=True, text=True,
        )
        if fb.returncode != 0 or not os.path.isfile(out_mp4):
            print("Build failed:", (rf.stderr or fb.stderr or "")[-300:])
            return None

    print("Ready GTA 6 9x16 video with sound & captions:", out_mp4)
    return out_mp4

def update_plan(video_path):
    if not video_path or not os.path.isfile(video_path):
        return
    pack = random.choice(PACKS)
    plan = {"items": [{}]}
    if os.path.exists(PLAN_PATH):
        try:
            d = json.load(open(PLAN_PATH, "r", encoding="utf-8"))
            if isinstance(d, dict):
                plan = d
        except Exception:
            pass
    items = plan.get("items") if isinstance(plan.get("items"), list) and plan["items"] else [{}]
    item = items[0] if isinstance(items[0], dict) else {}
    item["video"] = video_path
    item["topic"] = "GTA 6 Action, Cars, Places, Codes/Secrets & Riddle"
    item["tiktok"] = {
        "title": pack["title"],
        "description": pack["desc"],
        "caption_and_riddle": f"{pack['caption']} | {pack['riddle']} | {pack['code']}",
        "status": "ready",
    }
    plan["items"] = [item] + items[1:]
    json.dump(plan, open(PLAN_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Updated publish_plan.json ->", video_path)

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]).strip()
    dl = fetch_gta6_action(q)
    if dl:
        v = build_ultimate_short(32)
        if v:
            update_plan(v)
