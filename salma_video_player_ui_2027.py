import tkinter as tk
from tkinter import messagebox
import webbrowser, os
from salma_video_studio_2027 import PRESETS, build_manga_and_video, check_agents_status

def open_video_studio_window(parent=None):
    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.title("Salma Video & Manga Studio (Local - No Push)")
    win.geometry("720x470")
    win.configure(bg="#090d16")

    st = check_agents_status()
    hdr = tk.Label(
        win,
        text=f"Agents Lock: {st['lock_ok']} | Count: {st['agents_count']} | ffmpeg: {st['ffmpeg_available']} | NO PUSH",
        bg="#0f172a", fg="#38bdf8", font=("Segoe UI", 9, "bold"), pady=8,
    )
    hdr.pack(fill="x", padx=12, pady=(10, 6))

    preset_var = tk.StringVar(value="reels_9x16")
    speed_var = tk.StringVar(value="1.0")
    contrast_var = tk.StringVar(value="1.15")
    sat_var = tk.StringVar(value="1.25")
    w_var = tk.StringVar(value="")
    h_var = tk.StringVar(value="")

    frm = tk.Frame(win, bg="#090d16")
    frm.pack(fill="x", padx=12, pady=6)

    tk.Label(frm, text="Preset:", bg="#090d16", fg="#e2e8f0").grid(row=0, column=0, sticky="w")
    tk.OptionMenu(frm, preset_var, *list(PRESETS.keys())).grid(row=0, column=1, sticky="ew")
    tk.Label(frm, text="Speed:", bg="#090d16", fg="#e2e8f0").grid(row=0, column=2, sticky="w")
    tk.Entry(frm, textvariable=speed_var, width=8).grid(row=0, column=3, sticky="w")

    tk.Label(frm, text="Contrast:", bg="#090d16", fg="#e2e8f0").grid(row=1, column=0, sticky="w")
    tk.Entry(frm, textvariable=contrast_var, width=8).grid(row=1, column=1, sticky="w")
    tk.Label(frm, text="Saturation:", bg="#090d16", fg="#e2e8f0").grid(row=1, column=2, sticky="w")
    tk.Entry(frm, textvariable=sat_var, width=8).grid(row=1, column=3, sticky="w")

    tk.Label(frm, text="Custom WxH:", bg="#090d16", fg="#e2e8f0").grid(row=2, column=0, sticky="w")
    tk.Entry(frm, textvariable=w_var, width=8).grid(row=2, column=1, sticky="w")
    tk.Entry(frm, textvariable=h_var, width=8).grid(row=2, column=2, sticky="w")

    txt = tk.Text(win, height=13, bg="#0f172a", fg="#e2e8f0", relief="flat")
    txt.pack(fill="both", expand=True, padx=12, pady=8)

    last_rec = {"mp4": None, "html": None}

    def generate():
        try:
            cw = int(w_var.get()) if w_var.get().strip().isdigit() else None
            ch = int(h_var.get()) if h_var.get().strip().isdigit() else None
            rec = build_manga_and_video(
                preset=preset_var.get(),
                speed=float(speed_var.get() or 1.0),
                contrast=float(contrast_var.get() or 1.15),
                saturation=float(sat_var.get() or 1.25),
                custom_width=cw,
                custom_height=ch,
            )
            last_rec["mp4"] = rec.get("mp4_path")
            last_rec["html"] = rec.get("player_html")
            txt.delete("1.0", "end")
            txt.insert("end", f"Job: {rec['job_id']}\nMP4 Rendered: {rec['rendered_mp4']}\nMP4: {rec['mp4_path']}\nPlayer: {rec['player_html']}\nManga Pages: {rec['manga_pages_count']}")
        except Exception as exc:
            messagebox.showerror("Video Studio Error", str(exc))

    btns = tk.Frame(win, bg="#090d16")
    btns.pack(fill="x", padx=12, pady=(0, 12))
    tk.Button(btns, text="▶ BUILD MANGA & VIDEO", bg="#16a34a", fg="#fff", relief="flat", command=generate).pack(side="left", padx=(0, 8))
    tk.Button(btns, text="Open HTML Player", bg="#2563eb", fg="#fff", relief="flat", command=lambda: last_rec["html"] and webbrowser.open(last_rec["html"])).pack(side="left", padx=(0, 8))
    tk.Button(btns, text="Play MP4", bg="#334155", fg="#fff", relief="flat", command=lambda: last_rec["mp4"] and os.path.exists(last_rec["mp4"]) and os.startfile(last_rec["mp4"])).pack(side="left")

    if not parent:
        win.mainloop()

if __name__ == "__main__":
    open_video_studio_window()
