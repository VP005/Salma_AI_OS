import glob, json, math, os, random, re, shutil, subprocess, sys

BASE_DIR = r"E:\Salma_AI_OS"
DOWNLOADS_DIR = os.path.join(BASE_DIR, "vp0_media", "downloads")
INCOMING_DIR = os.path.join(BASE_DIR, "incoming_clips")
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")
PLAN_PATH = os.path.join(BASE_DIR, "publish_plan.json")

for d in (DOWNLOADS_DIR, INCOMING_DIR, READY_DIR):
    os.makedirs(d, exist_ok=True)

GTA6_LORE_PACKS = [
    {
        "hook": "GTA 6 ACTION & MYSTERY!",
        "info": "Leonida & Vice City Streets - High Speed Cars & Secret Spots",
        "puzzle": "RIDDLE: Which state & coastal city lead GTA 6? (L _ _ _ _ _ A / V _ _ _  C _ _ _)",
        "code_tip": "PRO / SECRET TIP: Scan neon rooftops, police pursuit routes & hidden map landmarks!",
        "title": "GTA 6 Epic Action, Cars & Mystery Riddle #GTA6 #ViceCity #Gaming",
        "desc": "High-action GTA 6 9x16 highlights with cars, locations, mysteries & riddle challenge! Can you solve it? #GTA6 #GrandTheftAuto6 #ViceCity #Leonida #Gaming #TikTok",
    },
    {
        "hook": "GTA 6 CARS, LOCATIONS & SECRETS!",
        "info": "Supercars, Highway Chases & Hidden Mysteries Across Leonida",
        "puzzle": "MYSTERY CHALLENGE: Spot the fastest getaway car & secret coastal hideout!",
        "code_tip": "SECRET / CODE HUNT: Watch traffic patterns, stunt ramps & night neon zones!",
        "title": "GTA 6 Fast Cars, Secret Locations & Mystery #GTA6 #Gaming #Shorts",
        "desc": "Action-packed GTA 6 vertical highlight with cars, places, secrets & puzzle vibe! #GTA6 #Cars #Gaming #TikTok",
    },
]

def get_ffmpeg() -> str | None:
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

def ensure_yt_dlp() -> bool:
    try:
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            return True
    except Exception:
        pass
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "yt-dlp"], capture_output=True, text=True, timeout=180)
    return r.returncode == 0

def download_action_gta6(query_or_url: str = "") -> str | None:
    if not ensure_yt_dlp():
        print("yt-dlp is not available.")
        return None
    raw = (query_or_url or "").strip()
    queries = (
        [raw]
        if raw.startswith("http://") or raw.startswith("https://") or raw.startswith("ytsearch")
        else [
            f"ytsearch2:{raw}" if raw else "ytsearch2:GTA 6 action gameplay chase stunts",
            "ytsearch2:GTA 6 official trailer gameplay cars vice city",
        ]
    )
    out_tpl = os.path.join(DOWNLOADS_DIR, "%(title).55s_%(id)s.%(ext)s")
    for q in queries:
        cmd = [
            sys.executable, "-m", "yt_dlp", "--no-playlist",
            "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format", "mp4", "-o", out_tpl, q,
        ]
        print("Searching & downloading via yt-dlp:", q)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode == 0:
            break
    files = sorted(
        [f for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov") for f in glob.glob(os.path.join(DOWNLOADS_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 1_500_000],
        key=os.path.getmtime, reverse=True,
    )
    if not files:
        print("No suitable video downloaded.")
        return None
    newest = files[0]
    shutil.copy2(newest, os.path.join(INCOMING_DIR, os.path.basename(newest)))
    print("Action video ready in incoming_clips:", newest)
    return newest

def _probe_duration_sec(ffmpeg: str, path: str) -> float:
    p = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True)
    txt = (p.stderr or "") + chr(10) + (p.stdout or "")
    m = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)").search(txt)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 45.0

def _escape_drawtext(s: str) -> str:
    return (s or "").replace("\\", "/").replace(":", "\\:").replace("'", "").replace("%", " pct")

def build_exciting_gta6_short(target_duration_sec: int = 32) -> str | None:
    ffmpeg = get_ffmpeg()
    if not ffmpeg:
        print("ffmpeg not found.")
        return None

    sources = sorted(
        [f for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov") for f in glob.glob(os.path.join(INCOMING_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 1_500_000],
        key=os.path.getmtime, reverse=True,
    )
    if not sources:
        print("No source video in incoming_clips.")
        return None

    src = sources[0]
    dur = _probe_duration_sec(ffmpeg, src)
    pack = random.choice(GTA6_LORE_PACKS)

    # Pick two high-action segments (e.g., 16s + 16s = 32s total) to avoid slow/empty 8s clips
    seg_len = max(12.0, min(18.0, float(target_duration_sec) / 2.0))
    usable = max(1.0, dur - seg_len)
    s1 = min(usable, max(2.0, dur * 0.22))
    s2 = min(usable, max(s1 + seg_len * 0.5, dur * 0.62))

    tmp1 = os.path.join(READY_DIR, "_tmp_seg1.mp4")
    tmp2 = os.path.join(READY_DIR, "_tmp_seg2.mp4")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", os.path.splitext(os.path.basename(src))[0])[:28]
    final_out = os.path.join(READY_DIR, f"{stem}_GTA6_Action_9x16.mp4")

    vf_base = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"

    for idx, (ss, out_seg) in enumerate([(s1, tmp1), (s2, tmp2)], start=1):
        cmd = [
            ffmpeg, "-y", "-ss", f"{ss:.2f}", "-t", f"{seg_len:.2f}", "-i", src,
            "-vf", vf_base,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            out_seg,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not os.path.isfile(out_seg):
            print(f"Segment {idx} failed:", (res.stderr or "")[-300:])
            return None

    concat_list = os.path.join(READY_DIR, "_concat_gta6.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for p_seg in (tmp1, tmp2):
            f.write(f"file '{p_seg.replace(chr(92), '/')}'\n")

    merged_raw = os.path.join(READY_DIR, "_merged_gta6.mp4")
    r_cat = subprocess.run(
        [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", merged_raw],
        capture_output=True, text=True,
    )
    if r_cat.returncode != 0 or not os.path.isfile(merged_raw):
        print("Concat failed:", (r_cat.stderr or "")[-300:])
        return None

    total_merged = max(10.0, _probe_duration_sec(ffmpeg, merged_raw))
    h_txt = _escape_drawtext(pack["hook"])
    i_txt = _escape_drawtext(pack["info"])
    p_txt = _escape_drawtext(pack["puzzle"])
    c_txt = _escape_drawtext(pack["code_tip"])

    # Add dynamic text overlays + subtle energetic pulse audio mixed with original audio
    filter_complex = (
        f"[0:v]drawbox=x=40:y=120:w=1000:h=86:color=black@0.65:t=fill,"
        f"drawtext=text='{h_txt}':fontcolor=yellow:fontsize=44:x=(w-text_w)/2:y=140,"
        f"drawbox=x=40:y=1540:w=1000:h=130:color=black@0.70:t=fill,"
        f"drawtext=text='{i_txt}':fontcolor=white:fontsize=30:x=(w-text_w)/2:y=1562:enable='lt(t,{total_merged*0.5:.1f})',"
        f"drawtext=text='{p_txt}':fontcolor=cyan:fontsize=28:x=(w-text_w)/2:y=1562:enable='gte(t,{total_merged*0.5:.1f})',"
        f"drawtext=text='{c_txt}':fontcolor=lime:fontsize=26:x=(w-text_w)/2:y=1615[vout];"
        f"[0:a]volume=1.35,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
        f"anoisesrc=color=pink:amplitude=0.04:duration={total_merged:.1f},highpass=f=180,lowpass=f=2400,tremolo=f=4:d=0.6,aformat=sample_fmts=fltp:channel_layouts=stereo[a1];"
        f"[a0][a1]amix=inputs=2:duration=first:weights=1.0 0.45[aout]"
    )

    cmd_final = [
        ffmpeg, "-y", "-i", merged_raw,
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        final_out,
    ]
    r_fin = subprocess.run(cmd_final, capture_output=True, text=True)

    for tmp_f in (tmp1, tmp2, concat_list, merged_raw):
        try:
            if os.path.exists(tmp_f):
                os.remove(tmp_f)
        except Exception:
            pass

    if r_fin.returncode != 0 or not os.path.isfile(final_out) or os.path.getsize(final_out) < 200_000:
        # Fallback if drawtext/fontconfig is unavailable in minimal Windows ffmpeg build
        fallback_cmd = [
            ffmpeg, "-y", "-i", src,
            "-ss", f"{s1:.2f}", "-t", f"{min(dur, float(target_duration_sec)):.2f}",
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            final_out,
        ]
        r_fb = subprocess.run(fallback_cmd, capture_output=True, text=True)
        if r_fb.returncode != 0 or not os.path.isfile(final_out):
            print("Final build error:", (r_fin.stderr or r_fb.stderr or "")[-400:])
            return None

    print("Built high-quality GTA 6 9x16 clip with audio:", final_out)
    return final_out

def prepare_full_publish_plan(video_path: str):
    if not video_path or not os.path.isfile(video_path):
        return
    pack = random.choice(GTA6_LORE_PACKS)
    plan = {"items": [{}]}
    if os.path.exists(PLAN_PATH):
        try:
            loaded = json.load(open(PLAN_PATH, "r", encoding="utf-8"))
            if isinstance(loaded, dict):
                plan = loaded
        except Exception:
            pass
    items = plan.get("items") if isinstance(plan.get("items"), list) and plan["items"] else [{}]
    item = items[0] if isinstance(items[0], dict) else {}
    item["video"] = video_path
    item["topic"] = "GTA 6 Action, Cars, Locations, Mysteries & Riddle"
    item["tiktok"] = {
        "title": pack["title"],
        "description": pack["desc"],
        "riddle_or_info": pack["puzzle"],
        "status": "ready",
    }
    plan["items"] = [item] + items[1:]
    json.dump(plan, open(PLAN_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Completed full TikTok publish_plan.json ->", video_path)

if __name__ == "__main__":
    arg = " ".join(sys.argv[1:]).strip()
    dl = download_action_gta6(arg)
    if dl:
        out_clip = build_exciting_gta6_short(target_duration_sec=32)
        if out_clip:
            prepare_full_publish_plan(out_clip)
