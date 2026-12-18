import glob, os, subprocess

def pick_sfx(work_dir):
    d = os.path.join(work_dir, "sfx")
    if not os.path.isdir(d):
        return None
    fs = []
    for ext in ("*.mp3", "*.wav", "*.m4a", "*.ogg"):
        fs.extend(glob.glob(os.path.join(d, ext)))
    fs = [x for x in fs if os.path.isfile(x) and os.path.getsize(x) > 5000]
    fs.sort(key=lambda z: os.path.getsize(z))
    return fs[0] if fs else None

def pick_music(work_dir):
    for sub in ("music", "assets/music", "assets"):
        d = os.path.join(work_dir, sub)
        if os.path.isdir(d):
            fs = []
            for ext in ("*.mp3", "*.wav", "*.m4a", "*.aac"):
                fs.extend(glob.glob(os.path.join(d, ext)))
            fs = [x for x in fs if os.path.isfile(x) and os.path.getsize(x) > 20000]
            fs.sort(key=lambda z: os.path.getsize(z), reverse=True)
            if fs:
                return fs[0]
    return None

def get_duration(ff, path):
    try:
        r = subprocess.run([ff, "-i", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        for ln in r.stderr.splitlines():
            if "Duration:" in ln:
                h, m, s = ln.split("Duration:")[1].split(",")[0].strip().split(":")
                return float(h)*3600 + float(m)*60 + float(s)
    except Exception:
        pass
    return 24.0

def render_studio_clip(runner, input_video, category="best_clips", duration_sec=24, w=1080, h=1920):
    base = getattr(runner, "work_dir", r"E:\Salma_AI_OS")
    ready = os.path.join(base, "videos", "ready_shorts")
    assets = os.path.join(base, "assets")
    os.makedirs(ready, exist_ok=True)
    os.makedirs(assets, exist_ok=True)
    if not input_video or not os.path.exists(input_video):
        return input_video
    ff = runner._resolve_ffmpeg()
    dur = max(6.0, get_duration(ff, input_video))
    stem = os.path.splitext(os.path.basename(input_video))[0]
    out_path = os.path.join(ready, f"{stem}_{category}_studio_9x16.mp4")
    cover_path = os.path.join(assets, f"{stem}_{category}_cover.png")
    n_cuts = 4
    cut_len = max(3.0, min(6.0, float(duration_sec) / n_cuts))
    max_st = max(0.0, dur - cut_len - 0.5)
    starts = [0.0]*n_cuts if max_st <= 0.5 else [round(max_st*(i/(n_cuts-1)), 2) for i in range(n_cuts)]
    grades = {
        "best_clips": "eq=contrast=1.14:brightness=0.02:saturation=1.22,vignette=PI/6,unsharp=5:5:0.8:3:3:0.4",
        "missions": "eq=contrast=1.12:brightness=0.01:saturation=1.15,vignette=PI/7,unsharp=5:5:0.75:3:3:0.35",
        "traps": "eq=contrast=1.18:brightness=-0.01:saturation=1.20,vignette=PI/5,unsharp=5:5:0.85:3:3:0.45",
        "secret_spots": "eq=contrast=1.10:brightness=0.04:saturation=1.25,vignette=PI/8,unsharp=5:5:0.7:3:3:0.35",
    }
    grade = grades.get(category, grades["best_clips"])
    q = chr(39)
    segs = []
    for i, st in enumerate(starts):
        s_out = os.path.join(ready, f"_seg_{stem}_{category}_{i}.mp4")
        z_expr = f"1.02+0.05*(on/120)"
        vf = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=24:6[bg];"
            f"[0:v]scale={int(w*1.12)}:{int(h*1.12)}:force_original_aspect_ratio=decrease,"
            f"zoompan=z={q}{z_expr}{q}:d=1:x={q}iw/2-(iw/zoom/2){q}:y={q}ih/2-(ih/zoom/2){q}:s={w}x{h}:fps=30,"
            f"{grade},fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.5, cut_len-0.25)}:d=0.25[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[vout]"
        )
        cmd = [
            ff, "-y", "-ss", str(st), "-t", str(cut_len), "-i", input_video,
            "-filter_complex", vf + ";[0:a?]acompressor=threshold=-18dB:ratio=3:attack=10:release=120,loudnorm=I=-15:TP=-1.5:LRA=11[aout]",
            "-map", "[vout]", "-map", "[aout]?", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", s_out
        ]
        try:
            r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            if r.returncode == 0 and os.path.exists(s_out) and os.path.getsize(s_out) > 50000:
                segs.append(s_out)
        except Exception:
            pass
    if not segs:
        return runner.edit_clip_creator_grade(input_video, duration_sec=duration_sec, target_w=w, target_h=h)
    lst = os.path.join(ready, f"_lst_{stem}_{category}.txt")
    with open(lst, "w", encoding="utf-8") as lf:
        for s in segs:
            lf.write("file " + q + s.replace(chr(92), "/") + q + chr(10))
    merged = os.path.join(ready, f"_mrg_{stem}_{category}.mp4")
    subprocess.run([ff, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", merged], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    src_m = merged if (os.path.exists(merged) and os.path.getsize(merged) > 100000) else segs[0]
    mus = pick_music(base)
    sfx = pick_sfx(base)
    cmd_f = [ff, "-y", "-i", src_m]
    parts, lbls, idx = ["[0:a?]volume=1.0[ba]"], ["[ba]"], 1
    if mus and os.path.exists(mus):
        cmd_f += ["-stream_loop", "-1", "-i", mus]
        parts.append(f"[{idx}:a]loudnorm=I=-24:TP=-2:LRA=11,volume=0.32[ma]")
        lbls.append("[ma]"); idx += 1
    if sfx and os.path.exists(sfx):
        cmd_f += ["-stream_loop", "-1", "-i", sfx]
        parts.append(f"[{idx}:a]volume=0.22[sa]")
        lbls.append("[sa]"); idx += 1
    if len(lbls) > 1:
        fc = ";".join(parts) + ";" + "".join(lbls) + f"amix=inputs={len(lbls)}:duration=first:dropout_transition=2,loudnorm=I=-14:TP=-1.2:LRA=11[aout]"
        cmd_f += ["-filter_complex", fc, "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out_path]
    else:
        cmd_f += ["-c", "copy", out_path]
    ok = False
    try:
        res = subprocess.run(cmd_f, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
        ok = res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 200000
    except Exception:
        ok = False
    for t in segs + [lst, merged]:
        try:
            if os.path.exists(t): os.remove(t)
        except Exception: pass
    final_v = out_path if ok else src_m
    subprocess.run([ff, "-y", "-ss", "2", "-i", final_v, "-vframes", "1", "-q:v", "2", cover_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
    return final_v

def build_four_packs(runner, source_video):
    base = getattr(runner, "work_dir", r"E:\Salma_AI_OS")
    packs = os.path.join(base, "studio_packs")
    os.makedirs(packs, exist_ok=True)
    nl = chr(10)
    cats = {
        "best_clips": ("GTA 6 Best Moments & Studio Highlights", f"GTA 6 Best Moments & Studio Highlights{nl}Top gameplay action, smooth cuts, and reactions.{nl}#GTA6 #GrandTheftAutoVI #Gaming #Shorts #TikTok"),
        "missions": ("GTA 6 Mission Types & Action Breakdown", f"GTA 6 Mission Types & Action Breakdown{nl}Mission setups, fast pacing, and intense highlights.{nl}#GTA6 #GTA6Missions #ViceCity #Gaming #Shorts"),
        "traps": ("GTA 6 Traps, Setups & Wild Escapes", f"GTA 6 Traps, Setups & Wild Escapes{nl}Clever traps, setups, and close escapes.{nl}#GTA6 #GTA6Traps #GamingClips #Shorts #TikTok"),
        "secret_spots": ("GTA 6 Secret Spots & Hidden Details", f"GTA 6 Secret Spots & Hidden Details{nl}Hidden spots, secrets, and map details.{nl}#GTA6 #SecretSpots #EasterEggs #Gaming #Shorts"),
    }
    res = {}
    for k, (ttl, scr) in cats.items():
        v = render_studio_clip(runner, source_video, category=k, duration_sec=24)
        sf = os.path.join(packs, f"{k}_script.txt")
        with open(sf, "w", encoding="utf-8") as fh:
            fh.write(scr)
        res[k] = {"video": v, "script": sf, "title": ttl}
    return res
