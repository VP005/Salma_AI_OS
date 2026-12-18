import glob, os, shutil, subprocess, time

base = r"E:\Salma_AI_OS"
incoming = os.path.join(base, "incoming_clips")
os.makedirs(incoming, exist_ok=True)

watch_dirs = [
    os.path.expanduser("~/Downloads"),
    os.path.expanduser("~/Videos"),
]

exts = ("*.mp4", "*.mkv", "*.webm", "*.mov")
seen_sizes = {}
imported_log = set()

print("Auto-import started. Watching:", watch_dirs)
print("Target folder:", incoming)

def is_file_stable(path, wait_s=2.0):
    try:
        s1 = os.path.getsize(path)
        if s1 < 1_000_000:  # ignore tiny files (< 1 MB)
            return False
        time.sleep(wait_s)
        s2 = os.path.getsize(path)
        return s1 == s2 and s2 > 0
    except OSError:
        return False

while True:
    newly_imported = 0
    for wd in watch_dirs:
        if not os.path.isdir(wd):
            continue
        for ext in exts:
            for fp in glob.glob(os.path.join(wd, ext)):
                # Skip files already inside Salma_AI_OS
                if os.path.abspath(fp).startswith(os.path.abspath(base)):
                    continue
                if fp in imported_log:
                    continue
                if not is_file_stable(fp):
                    continue

                # Optional filter: prefer files mentioning gta or larger gameplay clips
                dst = os.path.join(incoming, os.path.basename(fp))
                try:
                    if os.path.exists(dst):
                        name, ext_n = os.path.splitext(os.path.basename(fp))
                        dst = os.path.join(incoming, f"{name}_{int(time.time())}{ext_n}")
                    shutil.move(fp, dst)
                    imported_log.add(fp)
                    newly_imported += 1
                    print("Imported new clip ->", dst)
                except Exception as e:
                    print("Import error for", fp, ":", e)

    if newly_imported > 0:
        print(f"Running highlight_pipeline.py for {newly_imported} new clip(s)...")
        subprocess.run(
            ["python", "-u", os.path.join(base, "highlight_pipeline.py")],
            cwd=base,
            text=True
        )

    time.sleep(5)
