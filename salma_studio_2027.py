import json, pathlib, subprocess, sys, tkinter as tk
from tkinter import ttk, messagebox

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
INDEX_PATH = ROOT / "studio_2027_index.json"
AUDIT_PATH = ROOT / "audit_full_app.json"
REG_PATH = ROOT / "game_project_workspace" / "unified_skills_registry.json"

def load_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return default

class SalmaStudio2027(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Salma OS 2027 — Launcher & Unified Studio")
        self.geometry("1240x780")
        self.configure(bg="#0d1117")
        self.idx = load_json(INDEX_PATH, {})
        if not self.idx:
            audit = load_json(AUDIT_PATH, {"categories": {}, "agents_19_integrity": {}})
            cats = audit.get("categories", {})
            self.idx = {"active": cats, "experiments": {}, "agents_19": audit.get("agents_19_integrity", {})}
        self.reg = load_json(REG_PATH, {"skills": []})
        self._style()
        self._layout()
        self._show_view("dashboard")

    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Sidebar.TFrame", background="#161b22")
        s.configure("Main.TFrame", background="#0d1117")
        s.configure("Card.TFrame", background="#161b22", relief="flat")
        s.configure("Title.TLabel", background="#0d1117", foreground="#f0f6fc", font=("Segoe UI", 16, "bold"))
        s.configure("Sub.TLabel", background="#161b22", foreground="#8b949e", font=("Segoe UI", 9))
        s.configure("Metric.TLabel", background="#161b22", foreground="#58a6ff", font=("Segoe UI", 14, "bold"))
        s.configure("Nav.TButton", background="#21262d", foreground="#f0f6fc", font=("Segoe UI", 10), padding=10)
        s.map("Nav.TButton", background=[("active", "#30363d")])

    def _layout(self):
        self.sidebar = ttk.Frame(self, style="Sidebar.TFrame", width=230)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        ttk.Label(self.sidebar, text="SALMA 2027", foreground="#58a6ff", background="#161b22", font=("Segoe UI", 15, "bold")).pack(pady=(20, 4))
        ttk.Label(self.sidebar, text="Unified Launcher • Local Only", style="Sub.TLabel").pack(pady=(0, 16))

        nav_items = [
            ("لوحة القيادة", "dashboard"),
            ("استوديو الفيديو", "video_studio"),
            ("الصوت والكلام", "audio_voice"),
            ("العقول والمستشار", "brains_advisors"),
            ("المهارات والسجل", "skills"),
            ("الوكلاء الـ19 (محمي)", "agents"),
            ("التجارب والأرشيف", "experiments"),
        ]
        for label, key in nav_items:
            ttk.Button(self.sidebar, text=label, style="Nav.TButton", command=lambda k=key: self._show_view(k)).pack(fill="x", padx=12, pady=4)

        ag = self.idx.get("agents_19", {})
        guard = f"Agents 19: {ag.get('bytes', 8084)}B\nSHA: {ag.get('sha16', 'cb9fb5f8021dbfab')}\nPublish: MANUAL ONLY"
        ttk.Label(self.sidebar, text=guard, background="#161b22", foreground="#3fb950", font=("Consolas", 8)).pack(side="bottom", pady=16, padx=10)

        self.main = ttk.Frame(self, style="Main.TFrame", padding=16)
        self.main.pack(side="right", fill="both", expand=True)

    def _clear_main(self):
        for w in self.main.winfo_children():
            w.destroy()

    def _show_view(self, key):
        self._clear_main()
        if key == "dashboard":
            self._view_dashboard()
        elif key == "skills":
            self._view_skills()
        elif key == "agents":
            self._view_agents()
        elif key == "experiments":
            self._view_file_list("التجارب والنسخ السابقة (معزولة عن الإنتاج)", self.idx.get("experiments", {}), flatten=True)
        else:
            titles = {
                "video_studio": "استوديو الفيديو والأفلام",
                "audio_voice": "الصوت والكلام والفهم",
                "brains_advisors": "النواة والعقول والمستشارات",
            }
            data = {key: self.idx.get("active", {}).get(key, [])}
            self._view_file_list(titles.get(key, key), data, flatten=False, show_studio_actions=(key == "video_studio"))

    def _view_dashboard(self):
        ttk.Label(self.main, text="مركز التحكم الموحّد — Salma OS 2027", style="Title.TLabel").pack(anchor="w", pady=(0, 12))
        grid = ttk.Frame(self.main, style="Main.TFrame")
        grid.pack(fill="x", pady=6)

        active = self.idx.get("active", {})
        exp = self.idx.get("experiments", {})
        cards = [
            ("الفيديو والاستوديو", len(active.get("video_studio", [])), "video_studio"),
            ("الصوت والكلام", len(active.get("audio_voice", [])), "audio_voice"),
            ("العقول والمستشار", len(active.get("brains_advisors", [])), "brains_advisors"),
            ("المهارات الموحّدة", len(self.reg.get("skills", [])), "skills"),
            ("التجارب المعزولة", sum(len(v) for v in exp.values()), "experiments"),
        ]
        for idx, (title, count, target) in enumerate(cards):
            c = ttk.Frame(grid, style="Card.TFrame", padding=14)
            c.grid(row=0, column=idx, padx=6, pady=6, sticky="nsew")
            grid.columnconfigure(idx, weight=1)
            ttk.Label(c, text=title, style="Sub.TLabel").pack(anchor="w")
            ttk.Label(c, text=str(count), style="Metric.TLabel").pack(anchor="w", pady=4)
            ttk.Button(c, text="فتح القسم", command=lambda t=target: self._show_view(t)).pack(anchor="w")

        quick = ttk.Frame(self.main, style="Card.TFrame", padding=16)
        quick.pack(fill="x", pady=16)
        ttk.Label(quick, text="تشغيل سريع للتجارب والواجهات الأساسية", style="Title.TLabel").pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(quick, style="Card.TFrame")
        row.pack(fill="x")
        for label, rel in [
            ("واجهة الويب ui.html", "ui.html"),
            ("استوديو salma_pro_studio.py", "salma_pro_studio.py"),
            ("عامل الفيديو worker_pro_video_studio.py", "worker_pro_video_studio.py"),
            ("مركز المهارات skills_hub_ui.py", "game_project_workspace/skills_hub_ui.py"),
        ]:
            p = ROOT / rel
            state = "normal" if p.exists() else "disabled"
            btn = ttk.Button(row, text=label, state=state, command=lambda fp=p: self._launch(fp))
            btn.pack(side="left", padx=6)

    def _view_file_list(self, title, cats_dict, flatten=False, show_studio_actions=False):
        ttk.Label(self.main, text=title, style="Title.TLabel").pack(anchor="w", pady=(0, 8))
        q_var = tk.StringVar()
        bar = ttk.Frame(self.main, style="Main.TFrame")
        bar.pack(fill="x", pady=(0, 8))
        ttk.Entry(bar, textvariable=q_var, width=55).pack(side="left", padx=(0, 8))
        if show_studio_actions:
            ui_html = ROOT / "ui.html"
            if ui_html.exists():
                ttk.Button(bar, text="فتح ui.html", command=lambda: self._launch(ui_html)).pack(side="left", padx=4)

        tree = ttk.Treeview(self.main, columns=("cat", "path", "bytes"), show="headings", height=22)
        tree.heading("cat", text="القسم")
        tree.heading("path", text="الملف")
        tree.heading("bytes", text="الحجم")
        tree.column("cat", width=160)
        tree.column("path", width=820)
        tree.column("bytes", width=110)
        tree.pack(fill="both", expand=True)

        rows = []
        for k, arr in cats_dict.items():
            for it in arr:
                rows.append((k, it.get("path", ""), it.get("bytes", 0)))

        def refresh(*_):
            q = q_var.get().strip().lower()
            tree.delete(*tree.get_children())
            n = 0
            for k, p, b in rows:
                if q and q not in p.lower() and q not in k.lower():
                    continue
                tree.insert("", "end", values=(k, p, b))
                n += 1
                if n >= 1500:
                    break

        q_var.trace_add("write", refresh)
        refresh()

        btns = ttk.Frame(self.main, style="Main.TFrame")
        btns.pack(fill="x", pady=8)

        def open_sel():
            sel = tree.selection()
            if not sel:
                return
            rel = tree.item(sel[0], "values")[1]
            self._launch(ROOT / rel)

        ttk.Button(btns, text="تشغيل / فتح المحدد", command=open_sel).pack(side="left")

    def _view_skills(self):
        ttk.Label(self.main, text="سجل المهارات الموحّد (بطاقات بدون JSON خام)", style="Title.TLabel").pack(anchor="w", pady=(0, 8))
        q_var = tk.StringVar()
        ttk.Entry(self.main, textvariable=q_var, width=55).pack(anchor="w", pady=(0, 8))
        lst = tk.Listbox(self.main, bg="#161b22", fg="#f0f6fc", height=14)
        lst.pack(fill="x", pady=4)
        info = tk.Text(self.main, bg="#161b22", fg="#c9d1d9", height=12, wrap="word")
        info.pack(fill="both", expand=True, pady=4)
        skills = self.reg.get("skills", [])
        filtered = []

        def refresh(*_):
            nonlocal filtered
            q = q_var.get().strip().lower()
            lst.delete(0, "end")
            filtered = [s for s in skills if not q or q in json.dumps(s, ensure_ascii=False).lower()][:400]
            for s in filtered:
                lst.insert("end", f"[{s.get('source','')}] {s.get('id') or s.get('name') or 'مهارة'}")

        def on_sel(_):
            idx = lst.curselection()
            if not idx:
                return
            s = filtered[idx[0]]
            payload = s.get("payload", s)
            summary = f"المعرّف: {s.get('id','')}\nالمصدر: {s.get('source','')}\nالوضع: {s.get('mode','advisor_mode_only')}\n\nالتفاصيل:\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
            info.delete("1.0", "end")
            info.insert("end", summary)

        q_var.trace_add("write", refresh)
        lst.bind("<<ListboxSelect>>", on_sel)
        refresh()

    def _view_agents(self):
        ttk.Label(self.main, text="الوكلاء الـ19 — وضع حماية وقراءة فقط", style="Title.TLabel").pack(anchor="w", pady=(0, 8))
        ag_path = ROOT / "spider_learning" / "agents.json"
        raw = load_json(ag_path, [])
        count = len(raw) if isinstance(raw, list) else len(raw.get("agents", [])) if isinstance(raw, dict) else 0
        txt = tk.Text(self.main, bg="#161b22", fg="#3fb950", wrap="word")
        txt.pack(fill="both", expand=True)
        txt.insert("end", f"الوكلاء المسجلون: {count} | النشر الخارجي: manual_confirmation_required (NO PUSH)\n\n")
        txt.insert("end", json.dumps(raw, ensure_ascii=False, indent=2)[:20000])
        txt.configure(state="disabled")

    def _launch(self, fp: pathlib.Path):
        if not fp.exists():
            messagebox.showwarning("غير موجود", f"الملف غير موجود:\n{fp}")
            return
        if fp.suffix.lower() == ".py":
            subprocess.Popen([sys.executable, str(fp)], cwd=str(ROOT))
        else:
            subprocess.Popen(["cmd", "/c", "start", "", str(fp)], cwd=str(ROOT))

if __name__ == "__main__":
    SalmaStudio2027().mainloop()