import json, pathlib, sys, tkinter as tk
from tkinter import scrolledtext
WS = pathlib.Path(r"E:\Salma_AI_OS\game_project_workspace")
sys.path.insert(0, str(WS))
import skills_hub as hub

root = tk.Tk()
root.title("Salma AI OS - Skills Hub")
root.geometry("820x560")

info = hub.verify_core()
tk.Label(root, text=f"Agents 19: {info['agents_19_bytes']}B ({info['agents_19_sha256']}) | Unified: {info['unified_sha256']} | Policy: {info['publish_policy']}", anchor="w").pack(fill="x", padx=8, pady=6)

bar = tk.Frame(root); bar.pack(fill="x", padx=8)
entry = tk.Entry(bar); entry.insert(0, "python ffmpeg"); entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
out = scrolledtext.ScrolledText(root, wrap="word", font=("Consolas", 10)); out.pack(fill="both", expand=True, padx=8, pady=8)

def run_search():
    res = hub.unified_bundle(entry.get().strip() or "python ffmpeg", k=3)
    out.delete("1.0", "end")
    out.insert("end", json.dumps(res, ensure_ascii=False, indent=2))

tk.Button(bar, text="بحث", command=run_search).pack(side="right")
run_search()
root.mainloop()