import glob, json, os, re, shutil, subprocess, sys

BASE_DIR = r"E:\Salma_AI_OS"
DOWNLOADS_DIR = os.path.join(BASE_DIR, "vp0_media", "downloads")
INCOMING_DIR = os.path.join(BASE_DIR, "incoming_clips")
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")
PLAN_PATH = os.path.join(BASE_DIR, "publish_plan.json")
KIT_PATH = os.path.join(BASE_DIR, "gta6_publish_kit.txt")
MEM_PATH = os.path.join(BASE_DIR, "gta6_engine_memory.json")

for d in (DOWNLOADS_DIR, INCOMING_DIR, READY_DIR):
    os.makedirs(d, exist_ok=True)

ACTION_QUERIES = [
    "ytsearch3:GTA 6 combat shootout skydiving action gameplay",
    "ytsearch3:GTA 6 police chase explosion stunts action",
    "ytsearch3:GTA 6 secrets glitches leaks gameplay breakdown",
    "ytsearch3:GTA 6 high speed chase combat action trailer",
]
AVOID_WORDS = ("surf", "surfing", "wave", "waves", "relax", "chill", "lofi", "ambient")

NARRATION_PACKS = [
    {
        "hook": "SKYDROP, COMBAT & HIGH-STAKES ACTION!",
        "narration_1": "EXPLANATION: High-altitude drop into heavy action & engine roar.",
        "narration_2": "BREAKDOWN: Watch combat positioning, secret routes & quick escapes.",
        "riddle": "RIDDLE: Which state & city anchor this action? (L _ _ _ _ _ A / V _ _ _  C _ _ _)",
        "code_tip": "INSIGHT / SECRET: Check rooftops, chase alleys & hidden map spots!",
        "title": "GTA 6 Sky Combat, Chases, Secrets & Riddle #GTA6 #Action #Gaming #ViceCity",
    },
    {
        "hook": "COMBAT, ENGINE ROAR & HIDDEN SECRETS!",
        "narration_1": "EXPLANATION: Intense firefight & street pursuit with full scene audio.",
        "narration_2": "BREAKDOWN: Spot tactical cover, speed boosts & map mysteries.",
        "riddle": "RIDDLE: Name the iconic city in GTA 6! (V _ _ _  C _ _ _)",
        "code_tip": "INSIGHT / SECRET: Scan alleyways, night lights & stunt ramps!",
        "title": "GTA 6 Combat, Stunts, Secrets & Riddle #GTA6 #Gaming #Leonida #TikTok",
    },
]

def load_memory():
    mem = {"runs": 0, "best_query_index": 0, "pack_index": 0, "orig_gain": 2.2, "music_gain": 0.22, "pulse_gain": 0.16, "history": []}
    if os.path.exists(MEM_PATH):
        try:
            d = json.load(open(MEM_PATH, "r", encoding="utf-8"))
            if isinstance(d, dict):
                mem.update(d)
        except Exception:
            pass
    return mem

def save_memory(mem):
    try:
        json.dump(mem, open(MEM_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except Exception:
        pass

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

def probe_dur(ffmpeg, path):
    p = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True)
    txt = (p.stderr or "") + "\n" + (p.stdout or "")
    m = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)").search(txt)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 45.0

def has_audio(ffmpeg, path):
    p = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True)
    txt = (p.stderr or "") + "\n" + (p.stdout or "")
    return "Audio:" in txt

def score_motion_window(ffmpeg, src, start_sec, win_sec=8.0):
    cmd = [ffmpeg, "-ss", f"{start_sec:.2f}", "-t", f"{win_sec:.2f}", "-i", src, "-vf", "fps=2,scale=160:90,select='gt(scene,0.08)',metadata=print", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return len(re.findall(r"lavfi\.scene_score", (r.stderr or "") + "\n" + (r.stdout or "")))

def pick_best_action_segments(ffmpeg, src, dur, total_target=30.0):
    seg_len = max(10.0, min(15.0, total_target / 2.0))
    usable_end = max(seg_len + 2.0, dur - seg_len - 1.0)
    scored = []
    for i in range(6):
        s = min(usable_end, max(1.0, dur * (0.12 + 0.76 * i / 5.0)))
        scored.append((score_motion_window(ffmpeg, src, s, min(8.0, seg_len)), s))
    scored.sort(key=lambda x: x[0], reverse=True)
    s1 = scored[0][1] if scored else 2.0
    s2 = next((s for _, s in scored[1:] if abs(s - s1) >= seg_len * 0.8), None)
    if s2 is None:
        s2 = min(usable_end, s1 + seg_len + 2.0) if (s1 + seg_len + 2.0) <= usable_end else max(1.0, s1 - seg_len - 2.0)
    return sorted([s1, s2]), seg_len

def ensure_yt_dlp():
    try:
        if subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, timeout=15).returncode == 0:
            return True
    except Exception:
        pass
    return subprocess.run([sys.executable, "-m", "pip", "install", "-q", "yt-dlp"], capture_output=True, text=True, timeout=180).returncode == 0

def fetch_fresh_action_clip(mem):
    if not ensure_yt_dlp():
        return None
    q_idx = int(mem.get("best_query_index", 0)) % len(ACTION_QUERIES)
    ordered = [ACTION_QUERIES[q_idx]] + [q for idx, q in enumerate(ACTION_QUERIES) if idx != q_idx]
    tpl = os.path.join(DOWNLOADS_DIR, "%(title).55s_%(id)s.%(ext)s")
    for q in ordered:
        print("Fetching action footage:", q)
        subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best", "--merge-output-format", "mp4", "-o", tpl, q], capture_output=True, text=True, timeout=600)
        vids = sorted(
            [f for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov") for f in glob.glob(os.path.join(DOWNLOADS_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 2_000_000 and not any(b in os.path.basename(f).lower() for b in AVOID_WORDS)],
            key=os.path.getmtime, reverse=True,
        )
        if vids:
            dst = os.path.join(INCOMING_DIR, os.path.basename(vids[0]))
            shutil.copy2(vids[0], dst)
            return dst
    return None

def esc_txt(s):
    return (s or "").replace("\\", "/").replace(":", "\\:").replace("'", "").replace("%", " pct")

def build_action_short(mem):
    ffmpeg = get_ffmpeg()
    if not ffmpeg:
        print("ffmpeg not found.")
        return None
    src = fetch_fresh_action_clip(mem)
    if not src:
        cands = sorted(
            [f for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov") for f in glob.glob(os.path.join(INCOMING_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 1_500_000 and not any(b in os.path.basename(f).lower() for b in AVOID_WORDS)],
            key=os.path.getmtime, reverse=True,
        )
        src = cands[0] if cands else None
    if not src:
        print("No suitable action source clip.")
        return None

    dur = probe_dur(ffmpeg, src)
    (s1, s2), seg_len = pick_best_action_segments(ffmpeg, src, dur, 30.0)
    print(f"Selected segments: {s1:.1f}s & {s2:.1f}s ({seg_len:.1f}s each)")

    t1, t2 = os.path.join(READY_DIR, "_act_s1.mp4"), os.path.join(READY_DIR, "_act_s2.mp4")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", os.path.splitext(os.path.basename(src))[0])[:24]
    run_num = int(mem.get("runs", 0)) + 1
    out_mp4 = os.path.join(READY_DIR, f"{stem}_GTA6_ACTION_R{run_num}_9x16_SOUND.mp4")

    vf_9x16 = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=contrast=1.12:saturation=1.20"
    for ss, seg_out in ((s1, t1), (s2, t2)):
        r = subprocess.run([ffmpeg, "-y", "-ss", f"{ss:.2f}", "-t", f"{seg_len:.2f}", "-i", src, "-vf", vf_9x16, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", seg_out], capture_output=True, text=True)
        if r.returncode != 0 or not os.path.isfile(seg_out):
            return None

    lst = os.path.join(READY_DIR, "_act_list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for p in (t1, t2):
            f.write(f"file '{p.replace(chr(92), '/')}'\n")
    merged = os.path.join(READY_DIR, "_act_merged.mp4")
    if subprocess.run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", merged], capture_output=True, text=True).returncode != 0:
        return None

    tot = max(10.0, probe_dur(ffmpeg, merged))
    t1_c, t2_c = tot / 3.0, (2.0 * tot) / 3.0
    q_idx = int(mem.get("best_query_index", 0)) % len(ACTION_QUERIES)
    p_idx = int(mem.get("pack_index", 0)) % len(NARRATION_PACKS)
    pack = NARRATION_PACKS[p_idx]

    orig_gain = float(mem.get("orig_gain", 2.2))
    music_gain = float(mem.get("music_gain", 0.22))
    pulse_gain = float(mem.get("pulse_gain", 0.16))

    soft_music = (
        f"sine=frequency=146.83:duration={tot:.1f},volume=0.08,aformat=sample_fmts=fltp:channel_layouts=stereo[m1];"
        f"sine=frequency=220.00:duration={tot:.1f},volume=0.06,aformat=sample_fmts=fltp:channel_layouts=stereo[m2];"
        f"[m1][m2]amix=inputs=2:duration=first,lowpass=f=900,volume={music_gain:.3f},aformat=sample_fmts=fltp:channel_layouts=stereo[music];"
        f"
    )
    overlays = (
        f"[0:v]drawbox=x=36:y=105:w=1008:h=86:color=black@0.70:t=fill,"
        f"drawtext=text='{esc_txt(pack['hook'])}':fontcolor=yellow:fontsize=38:x=(w-text_w)/2:y=128,"
        f"drawbox=x=36:y=1475:w=1008:h=225:color=black@0.76:t=fill,"
        f"drawtext=text='{esc_txt(pack['narration_1'])}':fontcolor=white:fontsize=27:x=(w-text_w)/2:y=1498:enable='lt(t,{t1_c:.1f})',"
        f"drawtext=text='{esc_txt(pack['narration_2'])}':fontcolor=white:fontsize=27:x=(w-text_w)/2:y=1498:enable='between(t,{t1_c:.1f},{t2_c:.1f})',"
        f"drawtext=text='{esc_txt(pack['riddle'])}':fontcolor=cyan:fontsize=26:x=(w-text_w)/2:y=1498:enable='gte(t,{t2_c:.1f})',"
        f"drawtext=text='{esc_txt(pack['code_tip'])}':fontcolor=lime:fontsize=24:x=(w-text_w)/2:y=1565,"
        f"drawtext=text='RUN #{run_num} | SCENE + SOFT MUSIC + NARRATION':fontcolor=silver:fontsize=20:x=(w-text_w)/2:y=1630[vout]"
    )

    if has_audio(ffmpeg, merged):
        fc = f"{overlays};{soft_music};[0:a]highpass=f=70,volume={orig_gain:.2f},aformat=sample_fmts=fltp:channel_layouts=stereo[scene];[scene][music][pulse]amix=inputs=3:duration=first:weights=1.0 0.65 0.55[aout]"
    else:
        fc = f"{overlays};{soft_music};[music][pulse]amix=inputs=2:duration=first:weights=0.75 0.65[aout]"

    rf = subprocess.run([ffmpeg, "-y", "-i", merged, "-filter_complex", fc, "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_mp4], capture_output=True, text=True)

    for tmp in (t1, t2, lst, merged):
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass

    if rf.returncode != 0 or not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) < 200_000:
        print("Render error:", (rf.stderr or "")[-300:])
        return None

    desc = f"{pack['narration_1']} {pack['narration_2']} {pack['riddle']} {pack['code_tip']} #GTA6 #GrandTheftAuto6 #ViceCity #Leonida #Gaming #Action #TikTok"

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
    item["video"] = out_mp4
    item["folder"] = READY_DIR
    item["filename"] = os.path.basename(out_mp4)
    item["topic"] = "GTA 6 Sky Combat, Chases, Secrets & Riddle"
    item["tiktok"] = {"title": pack["title"], "description": desc, "riddle_and_code": f"{pack['riddle']} | {pack['code_tip']}", "status": "ready"}
    plan["items"] = [item] + items[1:]
    json.dump(plan, open(PLAN_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(KIT_PATH, "w", encoding="utf-8").write(f"=== READY GTA 6 ACTION VIDEO (RUN #{run_num}) ===\n{out_mp4}\n\n=== TIKTOK DESCRIPTION (PLAIN TEXT) ===\n{desc}\n")

    mem["runs"] = run_num
    mem["best_query_index"] = (q_idx + 1) % len(ACTION_QUERIES)
    mem["pack_index"] = (p_idx + 1) % len(NARRATION_PACKS)
    mem["orig_gain"] = round(min(3.0, orig_gain + 0.1), 2)
    mem["history"].append({"run": run_num, "video": out_mp4, "segments": [round(s1, 1), round(s2, 1)], "orig_gain": mem["orig_gain"]})
    mem["history"] = mem["history"][-15:]
    save_memory(mem)

    print("ACTION VIDEO READY:", out_mp4)
    return out_mp4

if __name__ == "__main__":
    m = load_memory()
    v = build_action_short(m)
    if v:
        print("DONE:", v)
