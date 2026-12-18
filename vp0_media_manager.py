import glob, os, shutil, subprocess, sys, threading, tkinter as tk
from tkinter import filedialog, messagebox, ttk

BASE_DIR = r"E:\Salma_AI_OS"
VP0_DIR = os.path.join(BASE_DIR, "vp0_media", "downloads")
INCOMING_DIR = os.path.join(BASE_DIR, "incoming_clips")
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")
for d in (VP0_DIR, INCOMING_DIR, READY_DIR):
    os.makedirs(d, exist_ok=True)

def open_media_folder(path=VP0_DIR):
    os.makedirs(path, exist_ok=True)
    subprocess.Popen(["explorer", os.path.abspath(path)])

def download_video_to_vp0(url_or_path, target_dir=VP0_DIR, sync_incoming=True, on_log=None):
    log = on_log if callable(on_log) else print
    src = (url_or_path or "").strip()
    if not src:
        log("أدخل رابط فيديو أو اختر ملفاً.")
        return None
    if os.path.isfile(src):
        dst = os.path.join(target_dir, os.path.basename(src))
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copy2(src, dst)
        if sync_incoming:
            shutil.copy2(dst, os.path.join(INCOMING_DIR, os.path.basename(dst)))
        log(f"تم الحفظ في VP0: {dst}")
        return dst
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "yt-dlp"], check=False)
    out_tpl = os.path.join(target_dir, "%(title).70s_%(id)s.%(ext)s")
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "-o", out_tpl, src], capture_output=True, text=True)
    if r.returncode != 0:
        log("فشل التحميل: " + (r.stderr or r.stdout or "خطأ").strip())
        return None
    files = sorted([f for f in glob.glob(os.path.join(target_dir, "*.*")) if os.path.isfile(f)], key=os.path.getmtime, reverse=True)
    if not files:
        return None
    newest = files[0]
    if sync_incoming:
        shutil.copy2(newest, os.path.join(INCOMING_DIR, os.path.basename(newest)))
    log(f"تم التحميل في VP0: {newest}")
    return newest

def list_vp0_videos():
    vids = []
    for d in (VP0_DIR, READY_DIR, INCOMING_DIR):
        for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov"):
            for p in glob.glob(os.path.join(d, ext)):
                if os.path.isfile(p) and not os.path.basename(p).startswith("_seg_"):
                    vids.append(p)
    vids.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return list(dict.fromkeys(os.path.abspath(x) for x in vids))

class VP0MediaPanel(ttk.LabelFrame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, text="VP0 - تحميل ومجلد ومشاهدة الفيديوهات", padding=8, **kwargs)
        self._stop = threading.Event()
        self._vids = []
        self._build()
        self.refresh_videos()

    def _build(self):
        top = ttk.Frame(self); top.pack(fill="x", pady=(0, 6))
        self.url_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.url_var).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(top, text="اختيار ملف", command=self._pick).pack(side="left", padx=2)
        ttk.Button(top, text="تحميل إلى VP0", command=self._dl).pack(side="left", padx=2)
        ttk.Button(top, text="فتح مجلد VP0", command=lambda: open_media_folder(VP0_DIR)).pack(side="left", padx=2)

        body = ttk.Frame(self); body.pack(fill="both", expand=True)
        left = ttk.Frame(body); left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.lb = tk.Listbox(left, height=6); self.lb.pack(fill="both", expand=True)
        btns = ttk.Frame(left); btns.pack(fill="x", pady=(4, 0))
        ttk.Button(btns, text="تشغيل داخل التطبيق", command=self._play).pack(side="left", padx=2)
        ttk.Button(btns, text="إيقاف", command=self._stop.set).pack(side="left", padx=2)
        ttk.Button(btns, text="تحديث", command=self.refresh_videos).pack(side="left", padx=2)

        self.canvas = tk.Canvas(body, width=250, height=150, bg="#111111")
        self.canvas.pack(side="right", fill="both", expand=True)
        self.canvas.create_text(125, 75, text="معاينة الفيديو داخل التطبيق", fill="#cccccc")

        self.st = tk.StringVar(value=f"مجلد VP0: {VP0_DIR}")
        ttk.Label(self, textvariable=self.st).pack(anchor="w", pady=(6, 0))

    def _log(self, msg):
        self.after(0, lambda: self.st.set(msg))
        self.after(0, self.refresh_videos)

    def _pick(self):
        fp = filedialog.askopenfilename(filetypes=[("Videos", "*.mp4 *.mkv *.webm *.mov"), ("All", "*.*")])
        if fp: self.url_var.set(fp)

    def _dl(self):
        v = self.url_var.get().strip()
        if not v:
            messagebox.showwarning("تنبيه", "أدخل رابطاً أو اختر ملفاً.")
            return
        threading.Thread(target=download_video_to_vp0, args=(v, VP0_DIR, True, self._log), daemon=True).start()

    def refresh_videos(self):
        self._vids = list_vp0_videos()
        self.lb.delete(0, tk.END)
        for x in self._vids:
            self.lb.insert(tk.END, os.path.basename(x))

    def _selected(self):
        s = self.lb.curselection()
        if s and 0 <= s[0] < len(self._vids): return self._vids[s[0]]
        return self._vids[0] if self._vids else None

    def _play(self):
        p = self._selected()
        if not p or not os.path.isfile(p):
            messagebox.showinfo("معلومة", "لا يوجد فيديو متاح.")
            return
        self._stop.clear()
        self.st.set("جاري التشغيل: " + os.path.basename(p))
        def run_vid():
            try:
                import cv2
                from PIL import Image, ImageTk
                cap = cv2.VideoCapture(p)
                fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
                while not self._stop.is_set():
                    ok, frame = cap.read()
                    if not ok: break
                    cw = max(100, self.canvas.winfo_width())
                    ch = max(80, self.canvas.winfo_height())
                    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    img.thumbnail((cw, ch))
                    tk_img = ImageTk.PhotoImage(img)
                    def draw(im=tk_img):
                        if not self._stop.is_set():
                            self._img_ref = im
                            self.canvas.delete("all")
                            self.canvas.create_image(cw // 2, ch // 2, image=im, anchor="center")
                    self.after(0, draw)
                    self._stop.wait(max(0.01, min(0.08, 1.0 / fps)))
                cap.release()
                return
            except Exception:
                pass
            ffplay = shutil.which("ffplay")
            if ffplay:
                subprocess.run([ffplay, "-autoexit", "-nodisp", p], check=False)
            else:
                os.startfile(p)
        threading.Thread(target=run_vid, daemon=True).start()

if __name__ == "__main__":
    root = tk.Tk()
    root.title("VP0 - تحميل ومجلد ومشاهدة الفيديوهات")
    root.geometry("740x340")
    VP0MediaPanel(root).pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
