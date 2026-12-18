import glob, json, os, re, shutil, subprocess, sys

BASE_DIR = r"E:\Salma_AI_OS"
DL_DIR = os.path.join(BASE_DIR, "vp0_media", "downloads")
INC_DIR = os.path.join(BASE_DIR, "incoming_clips")
SFX_DIR = os.path.join(BASE_DIR, "vp0_media", "gta_sfx")
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")
PLAN_PATH = os.path.join(BASE_DIR, "publish_plan.json")
KIT_PATH = os.path.join(BASE_DIR, "gta6_publish_kit.txt")

for d in (DL_DIR, INC_DIR, SFX_DIR, READY_DIR):
    os.makedirs(d, exist_ok=True)

EN_VOICE_SCRIPT = (
    "High-stakes GTA 6 action! Intense combat, sky drops, fast cars, and hidden secrets "
    "in Vice City and Leonida. Can you solve the riddle before the chase ends?"
)

FR_CAPTIONS = {
    "hook": "ACTION GTA 6 : COMBAT, CHUTES & SECRETS !",
    "exp1": "EXPLICATION : Poursuite rapide, fusillade et ambiance GTA.",
    "exp2": "ANALYSE : Reperez les raccourcis, zones cachees et angles d attaque.",
    "riddle": "ENIGME : Quel est l etat de GTA 6 ? (L _ _ _ _ _ A)",
    "tip": "ASTUCE / CODE : Explorez les toits, ruelles et spots nocturnes.",
    "title": "GTA 6 Action, Poursuites, Secrets & Enigme #GTA6 #Gaming #ViceCity #Leonida #TikTok",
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
    return 28.0

def audio_stats(ffmpeg, path):
    r = subprocess.run([ffmpeg, "-y", "-i", path, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    txt = (r.stderr or "") + "\n" + (r.stdout or "")
    has_a = "Audio:" in txt
    m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", txt)
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", txt)
    return has_a, (float(m_mean.group(1)) if m_mean else -99.0), (float(m_max.group(1)) if m_max else -99.0)

def ensure_yt_dlp():
    try:
        if subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, timeout=15).returncode == 0:
            return True
    except Exception:
        pass
    return subprocess.run([sys.executable, "-m", "pip", "install", "-q", "yt-dlp"], capture_output=True, text=True, timeout=180).returncode == 0

def fetch_real_gta_sfx(ffmpeg):
    existing = sorted(
        [f for ext in ("*.mp4", "*.m4a", "*.mp3", "*.wav", "*.webm") for f in glob.glob(os.path.join(SFX_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 300_000],
        key=os.path.getmtime, reverse=True,
    )
    for f in existing:
        ha, mv, _ = audio_stats(ffmpeg, f)
        if ha and mv > -50.0:
            return f
    if not ensure_yt_dlp():
        return None
    tpl = os.path.join(SFX_DIR, "%(title).45s_%(id)s.%(ext)s")
    queries = [
        "ytsearch2:GTA car engine police siren sound effects gameplay",
        "ytsearch2:GTA action gunfire explosion sound effects",
    ]
    for q in queries:
        subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "bestaudio[ext=m4a]/best[ext=mp4]/best", "-o", tpl, q], capture_output=True, text=True, timeout=300)
        cands = sorted(
            [f for ext in ("*.mp4", "*.m4a", "*.mp3", "*.wav", "*.webm") for f in glob.glob(os.path.join(SFX_DIR, ext)) if os.path.isfile(f) and os.path.getsize(f) > 300_000],
            key=os.path.getmtime, reverse=True,
        )
        for f in cands:
            ha, mv, _ = audio_stats(ffmpeg, f)
            if ha and mv > -50.0:
                return f
    return None

def synth_english_voice(out_wav):
    # 1) Try pyttsx3 offline TTS with an English voice
    code_tts = (
        "import pyttsx3, sys; "
        "eng = pyttsx3.init(); "
        "voices = eng.getProperty('voices') or []; "
        "en = [v for v in voices if 'en' in (getattr(v, 'id', '') or '').lower() or 'english' in (getattr(v, 'name', '') or '').lower()]; "
        "eng.setProperty('voice', en[0].id) if en else None; "
        "eng.setProperty('rate', 165); "
        "eng.save_to_file(sys.argv[1], sys.argv[2]); "
        "eng.runAndWait()"
    )
    try:
        subprocess.run([sys.executable, "-c", code_tts, out_wav, EN_VOICE_SCRIPT], capture_output=True, text=True, timeout=60)
        if os.path.isfile(out_wav) and os.path.getsize(out_wav) > 10_000:
            return out_wav
    except Exception:
        pass
    # 2) Fallback to Windows SAPI PowerShell TTS if available
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'en*' } | Select-Object -First 1; "
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
        "$s.SetOutputToWaveFile('" + out_wav.replace("'", "''") + "'); "
        "$s.Speak('" + EN_VOICE_SCRIPT.replace("'", "''") + "'); "
        "$s.Dispose()"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=60)
        if os.path.isfile(out_wav) and os.path.getsize(out_wav) > 10_000:
            return out_wav
    except Exception:
        pass
    return None

def esc_txt(s):
    return (s or "").replace("\\", "/").replace(":", "\\:").replace("'", "").replace("%", " pct")

def pick_video_source():
    cands = []
    for folder in (INC_DIR, DL_DIR):
        for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov"):
            for f in glob.glob(os.path.join(folder, ext)):
                if os.path.isfile(f) and os.path.getsize(f) > 1_500_000:
                    cands.append(f)
    cands.sort(key=os.path.getmtime, reverse=True)
    return cands[0] if cands else None

def main():
    ffmpeg = get_ffmpeg()
    src = pick_video_source()
    if not ffmpeg or not src:
        print("Missing ffmpeg or source video.")
        return

    dur = max(10.0, min(30.0, probe_dur(ffmpeg, src)))
    t1, t2 = dur / 3.0, (2.0 * dur) / 3.0
    stem = re.sub(r"(_SOUND|_LOUD|_LOUD_V2|_CLEAN_MIX|_REAL_GTA_AUDIO)+$", "", os.path.splitext(os.path.basename(src))[0])[:24]
    out_mp4 = os.path.join(READY_DIR, f"{stem}_GTA_SFX_EN_FR.mp4")

    sfx_file = fetch_real_gta_sfx(ffmpeg)
    voice_wav = synth_english_voice(os.path.join(READY_DIR, "_en_voice.wav"))

    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=contrast=1.10:saturation=1.15,"
        f"drawbox=x=36:y=105:w=1008:h=84:color=black@0.72:t=fill,"
        f"drawtext=text='{esc_txt(FR_CAPTIONS['hook'])}':fontcolor=yellow:fontsize=34:x=(w-text_w)/2:y=128,"
        f"drawbox=x=36:y=1470:w=1008:h=230:color=black@0.78:t=fill,"
        f"drawtext=text='{esc_txt(FR_CAPTIONS['exp1'])}':fontcolor=white:fontsize=25:x=(w-text_w)/2:y=1495:enable='lt(t,{t1:.1f})',"
        f"drawtext=text='{esc_txt(FR_CAPTIONS['exp2'])}':fontcolor=white:fontsize=25:x=(w-text_w)/2:y=1495:enable='between(t,{t1:.1f},{t2:.1f})',"
        f"drawtext=text='{esc_txt(FR_CAPTIONS['riddle'])}':fontcolor=cyan:fontsize=25:x=(w-text_w)/2:y=1495:enable='gte(t,{t2:.1f})',"
        f"drawtext=text='{esc_txt(FR_CAPTIONS['tip'])}':fontcolor=lime:fontsize=23:x=(w-text_w)/2:y=1565,"
        f"drawtext=text='VOIX EN + EXPLICATION FR + SFX GTA':fontcolor=silver:fontsize=20:x=(w-text_w)/2:y=1630"
    )

    inputs = ["-i", src]
    parts = []
    mix_nodes = []

    src_has_a, src_mean, _ = audio_stats(ffmpeg, src)
    if src_has_a and src_mean > -45.0:
        parts.append("[0:a]highpass=f=60,lowpass=f=13500,volume=1.2,aformat=sample_fmts=fltp:channel_layouts=stereo[vsrc]")
        mix_nodes.append("[vsrc]")

    idx = 1
    if sfx_file:
        inputs += ["-stream_loop", "-1", "-i", sfx_file]
        parts.append(f"[{idx}:a]highpass=f=60,lowpass=f=13000,volume=0.55,aformat=sample_fmts=fltp:channel_layouts=stereo[vsfx]")
        mix_nodes.append("[vsfx]")
        idx += 1

    if voice_wav:
        inputs += ["-i", voice_wav]
        parts.append(f"[{idx}:a]highpass=f=90,lowpass=f=11000,volume=1.45,aformat=sample_fmts=fltp:channel_layouts=stereo[ven]")
        mix_nodes.append("[ven]")
        idx += 1

    if mix_nodes:
        n = len(mix_nodes)
        parts.append(f"{''.join(mix_nodes)}amix=inputs={n}:duration=first:dropout_transition=2,loudnorm=I=-15:TP=-1.5:LRA=11[aout]")
        cmd = [ffmpeg, "-y"] + inputs + ["-t", f"{dur:.2f}", "-vf", vf, "-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_mp4]
    else:
        cmd = [ffmpeg, "-y"] + inputs + ["-t", f"{dur:.2f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", out_mp4]

    r = subprocess.run(cmd, capture_output=True, text=True)
    if voice_wav and os.path.exists(voice_wav):
        try:
            os.remove(voice_wav)
        except Exception:
            pass

    if r.returncode != 0 or not os.path.isfile(out_mp4) or os.path.getsize(out_mp4) < 200_000:
        print("Render error:", (r.stderr or "")[-300:])
        return

    desc_fr = (
        f"{FR_CAPTIONS['exp1']} {FR_CAPTIONS['exp2']} {FR_CAPTIONS['riddle']} {FR_CAPTIONS['tip']} "
        f"(English voiceover included) #GTA6 #GrandTheftAuto6 #ViceCity #Leonida #Gaming #TikTok"
    )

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
    item["topic"] = "GTA 6 Action, SFX, English Voiceover & French Explanation"
    item["tiktok"] = {"title": FR_CAPTIONS["title"], "description": desc_fr, "status": "ready"}
    plan["items"] = [item] + items[1:]
    json.dump(plan, open(PLAN_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(KIT_PATH, "w", encoding="utf-8").write(f"=== READY VIDEO ===\n{out_mp4}\n\n=== DESCRIPTION (FR + EN VOICE) ===\n{desc_fr}\n")

    ha_out, mean_out, max_out = audio_stats(ffmpeg, out_mp4)
    print(f"OUT AUDIO: has_audio={ha_out} | mean={mean_out} dB | max={max_out} dB | voice={bool(voice_wav)} | sfx={bool(sfx_file)}")
    print("DONE:", out_mp4)

if __name__ == "__main__":
    main()
