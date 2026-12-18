import glob, json, os, re, shutil, subprocess, sys, time

BASE_DIR = r"E:\Salma_AI_OS"
DL_DIR = os.path.join(BASE_DIR, "vp0_media", "downloads")
INC_DIR = os.path.join(BASE_DIR, "incoming_clips")
SFX_DIR = os.path.join(BASE_DIR, "vp0_media", "gta_sfx")
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")
PLAN_PATH = os.path.join(BASE_DIR, "publish_plan.json")
KIT_PATH = os.path.join(BASE_DIR, "gta6_publish_kit.txt")
PLAYBOOK_JSON = os.path.join(BASE_DIR, "pro_creator_playbook.json")
PLAYBOOK_TXT = os.path.join(BASE_DIR, "pro_creator_playbook.txt")

os.makedirs(READY_DIR, exist_ok=True)

HYPE_EN_LINES = [
    "No way! Pure GTA 6 madness! Police sirens blazing, engines screaming!",
    "Watch the drift! Every second counts in Leonida and Vice City!",
    "Wait till the end! Can you crack the French riddle before time runs out?"
]

FR_OVERLAYS = {
    "hook": "FOLIE GTA 6 : POURSUITE & ADRENALINE !",
    "b1": "ACTION : Moteurs a fond & sirenes de police !",
    "b2": "TACTIQUE : Coupez les virages, visez la sortie !",
    "b3": "ENIGME : Quel est l etat de GTA 6 ? (L _ _ _ _ _ A)",
    "tip": "PRO TIP : Hook fort 3s + rythme rapide + commentaire.",
    "title": "GTA 6 Poursuite Extreme, Sirenes & Enigme #GTA6 #ViceCity #Leonida #Gaming #TikTok",
}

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
    return 24.0

def esc_txt(s):
    return (s or "").replace("\\", "/").replace(":", "\\:").replace("'", "").replace("%", " pct")

def synth_hype_voice(out_wav):
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'en*' } | Select-Object -First 1; "
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
        "$s.Rate = 4; $s.Volume = 100; "
        "$s.SetOutputToWaveFile('" + out_wav.replace("'", "''") + "'); "
        "$s.Speak('" + " ".join(HYPE_EN_LINES).replace("'", "''") + "'); "
        "$s.Dispose()"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=45)
        if os.path.isfile(out_wav) and os.path.getsize(out_wav) > 8000:
            return out_wav
    except Exception:
        pass
    return None

def pick_best_clip():
    cands = []
    for folder in (INC_DIR, DL_DIR):
        for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov"):
            for f in glob.glob(os.path.join(folder, ext)):
                if os.path.isfile(f) and os.path.getsize(f) > 1_500_000:
                    cands.append(f)
    cands.sort(key=os.path.getmtime, reverse=True)
    return cands[0] if cands else None

def pick_sfx():
    files = sorted(
        [f for f in glob.glob(os.path.join(SFX_DIR, "*.*")) if os.path.isfile(f) and os.path.getsize(f) > 100_000],
        key=os.path.getmtime, reverse=True,
    )
    return files[0] if files else None

def write_pro_playbook(video_path, dur):
    desc = (
        f"{FR_OVERLAYS['b1']} {FR_OVERLAYS['b2']} {FR_OVERLAYS['b3']} "
        "Commente ta reponse et abonne-toi pour plus de clips GTA 6 ! "
        "#GTA6 #GrandTheftAuto6 #ViceCity #Leonida #GamingFR #TikTokGaming"
    )
    playbook = {
        "worker": "Autonomous Pro Video & Growth Worker",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "video": video_path,
        "duration_sec": round(dur, 1),
        "best_posting_windows": ["12:00 - 13:30", "18:00 - 20:30", "21:30 - 23:30"],
        "ready_fr_description": desc,
    }
    json.dump(playbook, open(PLAYBOOK_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    txt = (
        "=== PRO CREATOR PLAYBOOK ===\n"
        f"Video: {video_path}\nDuration: {round(dur, 1)}s\n"
        "Best posting times (FR/EU): 12:00-13:30 | 18:00-20:30 | 21:30-23:30\n"
        f"Description: {desc}\n"
    )
    open(PLAYBOOK_TXT, "w", encoding="utf-8").write(txt)
    return desc

def run_worker():
    ffmpeg = get_ffmpeg()
    src = pick_best_clip()
    if not ffmpeg or not src:
        print("Missing ffmpeg or source video.")
        return

    dur = max(12.0, min(26.0, probe_dur(ffmpeg, src)))
    s1, s2 = dur / 3.0, (2.0 * dur) / 3.0
    sfx = pick_sfx()
    voice_wav = synth_hype_voice(os.path.join(READY_DIR, "_hype_en.wav"))
    out_mp4 = os.path.join(READY_DIR, "GTA6_PRO_HYPE_EN_FR.mp4")

    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,"
        "eq=contrast=1.15:saturation=1.22:brightness=0.02,"
        f"drawbox=x=32:y=100:w=1016:h=88:color=black@0.75:t=fill,"
        f"drawtext=text='{esc_txt(FR_OVERLAYS['hook'])}':fontcolor=yellow:fontsize=34:x=(w-text_w)/2:y=126,"
        f"drawbox=x=32:y=1465:w=1016:h=245:color=black@0.80:t=fill,"
        f"drawtext=text='{esc_txt(FR_OVERLAYS['b1'])}':fontcolor=white:fontsize=26:x=(w-text_w)/2:y=1492:enable='lt(t,{s1:.1f})',"
        f"drawtext=text='{esc_txt(FR_OVERLAYS['b2'])}':fontcolor=white:fontsize=26:x=(w-text_w)/2:y=1492:enable='between(t,{s1:.1f},{s2:.1f})',"
        f"drawtext=text='{esc_txt(FR_OVERLAYS['b3'])}':fontcolor=cyan:fontsize=26:x=(w-text_w)/2:y=1492:enable='gte(t,{s2:.1f})',"
        f"drawtext=text='{esc_txt(FR_OVERLAYS['tip'])}':fontcolor=lime:fontsize=22:x=(w-text_w)/2:y=1565,"
        f"drawtext=text='HYPE EN VOICE + FR EXPLICATION + GTA SFX':fontcolor=silver:fontsize=19:x=(w-text_w)/2:y=1635"
    )

    inputs = ["-i", src]
    f_parts = []
    mix_labels = []
    idx = 1

    if sfx:
        inputs += ["-stream_loop", "-1", "-i", sfx]
        f_parts.append(f"[{idx}:a]highpass=f=65,lowpass=f=12500,volume=0.38,aformat=sample_fmts=fltp:channel_layouts=stereo[sfx]")
        mix_labels.append("[sfx]")
        idx += 1

    if voice_wav:
        inputs += ["-i", voice_wav]
        f_parts.append(f"[{idx}:a]highpass=f=110,lowpass=f=11500,volume=2.1,aformat=sample_fmts=fltp:channel_layouts=stereo[en]")
        mix_labels.append("[en]")
        idx += 1

    if mix_labels:
        f_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=1.5,loudnorm=I=-14.5:TP=-1.5:LRA=10[aout]")
        cmd = [ffmpeg, "-y"] + inputs + ["-t", f"{dur:.2f}", "-vf", vf, "-filter_complex", ";".join(f_parts), "-map", "0:v", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_mp4]
    else:
        cmd = [ffmpeg, "-y"] + inputs + ["-t", f"{dur:.2f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-movflags", "+faststart", out_mp4]

    r = subprocess.run(cmd, capture_output=True, text=True)
    if voice_wav and os.path.exists(voice_wav):
        try:
            os.remove(voice_wav)
        except Exception:
            pass

    if r.returncode != 0 or not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) < 200_000:
        print("Render failed:", (r.stderr or "")[-300:])
        return

    desc = write_pro_playbook(out_mp4, dur)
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
    item["topic"] = "GTA 6 Pro Hype EN Voice, FR Analysis & Creator Playbook"
    item["tiktok"] = {"title": FR_OVERLAYS["title"], "description": desc, "status": "ready"}
    plan["items"] = [item] + items[1:]
    json.dump(plan, open(PLAN_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(KIT_PATH, "w", encoding="utf-8").write(f"=== READY VIDEO ===\n{out_mp4}\n\n=== TIKTOK DESCRIPTION (FR) ===\n{desc}\n")
    print("PRO WORKER DONE:", out_mp4)

if __name__ == "__main__":
    run_worker()

if "--studio" in sys.argv:
    from unified_studio_bridge import launch_unified_studio
    u, srv = launch_unified_studio()
    print("Unified Studio running at", u)
    try:
        import time
        while True: time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()
