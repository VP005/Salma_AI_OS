import sys
import tkinter as tk
from tkinter import ttk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.feature_flags import load_flags, save_flags
from modules.voice_assistant.intent_router import route_command
from modules.voice_assistant.actions_safe import open_app, list_safe_files
from modules.film_studio.timeline_assembler import SceneItem, build_manifest, find_ffmpeg

FLAGS_PATH = r"E:\Salma_AI_OS_Config\feature_flags.json"

def main() -> None:
    flags = load_flags(FLAGS_PATH)

    win = tk.Tk()
    win.title("Salma_AI_OS - Modules Bridge Test")
    win.geometry("620x360")

    v_voice = tk.BooleanVar(value=bool(flags["voice_assistant_enabled"]))
    v_film = tk.BooleanVar(value=bool(flags["film_studio_enabled"]))
    v_dry = tk.BooleanVar(value=bool(flags["dry_run_default"]))

    frm_toggles = ttk.LabelFrame(win, text="Feature Flags (E:)", padding=10)
    frm_toggles.pack(fill="x", padx=12, pady=8)

    ttk.Checkbutton(frm_toggles, text="Voice Assistant", variable=v_voice).pack(side="left", padx=8)
    ttk.Checkbutton(frm_toggles, text="Film Studio", variable=v_film).pack(side="left", padx=8)
    ttk.Checkbutton(frm_toggles, text="Dry Run (Safe)", variable=v_dry).pack(side="left", padx=8)

    output = tk.Text(win, height=11, wrap="word")
    output.pack(fill="both", expand=True, padx=12, pady=6)

    def log(msg: str) -> None:
        output.insert("end", msg + "\n")
        output.see("end")

    def on_save_flags() -> None:
        p = save_flags(
            {
                "voice_assistant_enabled": v_voice.get(),
                "film_studio_enabled": v_film.get(),
                "dry_run_default": v_dry.get(),
            },
            path=FLAGS_PATH,
        )
        log(f"[FLAGS SAVED] {p}")

    entry = ttk.Entry(win)
    entry.insert(0, "ouvre la calculatrice")
    entry.pack(fill="x", padx=12, pady=4)

    def on_test_cmd() -> None:
        if not v_voice.get():
            log("[VOICE] Disabled by flag.")
            return
        res = route_command(entry.get())
        log(f"[ROUTE] {res}")
        if res["action"] == "open_app":
            status = open_app(res["app_key"], dry_run=v_dry.get())
            log(f"[ACTION] {status}")
        elif res["action"] == "list_files":
            files = list_safe_files(res.get("subpath", ""))
            log(f"[FILES] count={len(files)}")

    def on_test_film() -> None:
        if not v_film.get():
            log("[FILM] Disabled by flag.")
            return
        m = build_manifest(
            "ui_bridge_demo",
            [SceneItem(1, "مشهد تجريبي", duration_sec=3.0)],
            r"E:\Salma_Film_UI",
        )
        ff = find_ffmpeg()
        log(f"[MANIFEST] {m} | ffmpeg={ff or 'NOT_FOUND'}")

    frm_btns = ttk.Frame(win, padding=8)
    frm_btns.pack(fill="x")

    ttk.Button(frm_btns, text="Save Flags", command=on_save_flags).pack(side="left", padx=6)
    ttk.Button(frm_btns, text="Test Command", command=on_test_cmd).pack(side="left", padx=6)
    ttk.Button(frm_btns, text="Test Manifest", command=on_test_film).pack(side="left", padx=6)

    win.mainloop()

if __name__ == "__main__":
    main()
