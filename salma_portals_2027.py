import json, pathlib, subprocess, sys, tkinter as tk
from tkinter import ttk, messagebox

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
STATE_FILE = ROOT / "portals_2027_state.json"

PORTALS = [
    {
        "id": "video",
        "title": "🎬 VIDEO",
        "accent": "#ff4d6d",
        "targets": ["salma_pro_studio.py", "worker_pro_video_studio.py", "highlight_pipeline.py", "ui.html"],
        "controls": {
            "platform": ["YouTube", "TikTok", "Instagram", "Cinema"],
            "character": ["بطل عصري", "محارب مستقبلي", "شخصية أنمي", "مذيع افتراضي"],
            "face": ["حازم", "هادئ", "مندهش", "مبتسم"],
            "mesh": ["عالي التفاصيل", "سينمائي", "أسلوب ألعاب", "منمّق"],
            "sky": ["غروب ذهبي", "سماء ليلية", "نيون مطري", "صحو نقي"],
            "palette": ["سينما 2027", "تباين عالٍ", "باستيل", "أحادي درامي"],
            "quality": ["4K 60fps", "1080p 60fps", "Vertical 4K"],
            "era": ["2027", "1990s Retro", "Cyberpunk", "Ancient"],
        },
    },
    {
        "id": "manga",
        "title": "⛩️ MANGA",
        "accent": "#c77dff",
        "targets": ["studio_engine.py", "ui.html"],
        "controls": {
            "platform": ["Manga Strip", "Anime Short", "Webtoon"],
            "character": ["بطل شونين", "محققة", "روح حارسة"],
            "face": ["غضب حاد", "تركيز", "ابتسامة غامضة"],
            "mesh": ["خطوط حبر", "سيل شيد", "مائي"],
            "sky": ["سحب متراكمة", "أفق كرزي", "برق"],
            "palette": ["حبر وأبيض", "أنمي حديث", "غسق"],
            "quality": ["Print 300DPI", "4K Frame"],
            "era": ["Neo-Tokyo", " Edo", "Modern"],
        },
    },
    {
        "id": "photo",
        "title": "🖼️ PHOTO",
        "accent": "#4cc9f0",
        "targets": ["vp0_media_manager.py", "ui.html"],
        "controls": {
            "platform": ["Poster", "Cover", "Thumbnail"],
            "character": ["بورتريه", "منتج", "مشهد عام"],
            "face": ["إضاءة استوديو", "جانبي", "أمامي"],
            "mesh": ["عدسة 85mm", "واسعة 24mm", "ماكرو"],
            "sky": ["شفق", "استوديو داكن", "شمس مباشرة"],
            "palette": ["HDR", "فيلم كوداك", "بارد"],
            "quality": ["RAW+", "4K"],
            "era": ["2027", "Analog 80s"],
        },
    },
    {
        "id": "games",
        "title": "🎮 GAMES",
        "accent": "#00f5d4",
        "targets": ["game_builder.py", "gta6_smart_action_engine.py"],
        "controls": {
            "platform": ["PC Action", "Arena", "Open World"],
            "character": ["قائد", "قناص", "مهندس"],
            "face": ["قتالي", "هادئ", "تكتيكي"],
            "mesh": ["Lumen PBR", "Stylized", "Low-Poly"],
            "sky": ["عاصفة", "فجر", "شفق فضائي"],
            "palette": ["نيون", "عسكري", "غابي"],
            "quality": ["Ultra 120Hz", "Balanced"],
            "era": ["2027", "Sci-Fi", "Medieval"],
        },
    },
    {
        "id": "voice",
        "title": "🎙️ VOICE",
        "accent": "#f9c74f",
        "targets": ["gta6_true_sfx_fr_en.py", "ui.html"],
        "controls": {
            "platform": ["Narration", "Dialogue", "SFX Mix"],
            "character": ["راوٍ", "معلّق", "شخصية"],
            "face": ["مزامنة شفاه", "همس", "حماسي"],
            "mesh": ["ستيريو", "محيطي 5.1", "جاف"],
            "sky": ["قاعة", "خارجي", "استوديو"],
            "palette": ["دافئ", "واضح", "سينمائي"],
            "quality": ["48kHz 24-bit", "Broadcast"],
            "era": ["Modern", "Radio"],
        },
    },
    {
        "id": "minds",
        "title": "🧠 MINDS",
        "accent": "#90be6d",
        "targets": ["collective_bus.py", "skill_evolver.py"],
        "controls": {
            "platform": ["Swarm", "Evolution", "Synthesis"],
            "character": ["عقل تخطيط", "عقل حركة", "عقل رؤية"],
            "face": ["نبض متزامن", "تفرّع", "تركيز"],
            "mesh": ["شبكة فروع", "هرم مستويات", "حلقة"],
            "sky": ["مصفوفة داكنة", "طيف حي"],
            "palette": ["زمردي", "كهربائي"],
            "quality": ["Live Telemetry", "Deep Trace"],
            "era": ["2027"],
        },
    },
    {
        "id": "skills",
        "title": "⚡ SKILLS",
        "accent": "#f8961e",
        "targets": ["skill_control_center.py", "game_project_workspace/skills_hub.py"],
        "controls": {
            "platform": ["Media Hooks", "Bio 1050", "Procedural"],
            "character": ["مفعّل", "جاهز", "مراقب"],
            "face": ["ربط مباشر", "سريع"],
            "mesh": ["فروع نشطة", "محركات"],
            "sky": ["أفق نشط"],
            "palette": ["ذهبي", "أزرق"],
            "quality": ["Instant", "Verified"],
            "era": ["2027"],
        },
    },
]

class SalmaPortals2027(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SALMA 2027")
        self.geometry("1280x800")
        self.configure(bg="#07090f")
        self.state_data = self._load_state()
        self.current_portal = PORTALS[0]
        self.vars = {}
        self._build_top_bar()
        self._build_body()
        self._open_portal(PORTALS[0])

    def _load_state(self):
        if STATE_FILE.exists():
            try:
                return json.loads(STATE_FILE.read_text(encoding="utf-8-sig"))
            except Exception:
                pass
        return {"iq_level": 148, "evolution": 76, "bots": [92, 88, 95, 84, 91, 97], "title": ""}

    def _save_state(self):
        STATE_FILE.write_text(json.dumps(self.state_data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _build_top_bar(self):
        bar = tk.Frame(self, bg="#0e1320", height=74)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        for p in PORTALS:
            b = tk.Button(
                bar, text=p["title"], bg="#171f33", fg="#ffffff",
                activebackground=p["accent"], activeforeground="#07090f",
                relief="flat", font=("Segoe UI", 11, "bold"), padx=14, pady=10,
                command=lambda portal=p: self._open_portal(portal)
            )
            b.pack(side="left", padx=6, pady=12)
        lock = tk.Label(bar, text="🔒 19 | NO PUSH", bg="#0e1320", fg="#4ade80", font=("Consolas", 10, "bold"))
        lock.pack(side="right", padx=16)

    def _build_body(self):
        self.body = tk.Frame(self, bg="#07090f")
        self.body.pack(fill="both", expand=True, padx=14, pady=14)

    def _open_portal(self, portal):
        self.current_portal = portal
        for w in self.body.winfo_children():
            w.destroy()

        left = tk.Frame(self.body, bg="#0e1320", width=360)
        left.pack(side="left", fill="y", padx=(0, 14))
        left.pack_propagate(False)

        right = tk.Frame(self.body, bg="#0e1320")
        right.pack(side="right", fill="both", expand=True)

        tk.Label(left, text=portal["title"], bg="#0e1320", fg=portal["accent"], font=("Segoe UI", 20, "bold")).pack(anchor="w", padx=16, pady=(16, 8))

        title_var = tk.StringVar(value=self.state_data.get("title", ""))
        tk.Entry(left, textvariable=title_var, bg="#171f33", fg="#ffffff", insertbackground="#ffffff", font=("Segoe UI", 11), relief="flat").pack(fill="x", padx=16, pady=(0, 12), ipady=6)
        self.vars["title"] = title_var

        for key, options in portal["controls"].items():
            row = tk.Frame(left, bg="#0e1320")
            row.pack(fill="x", padx=16, pady=4)
            tk.Label(row, text=key.upper(), bg="#0e1320", fg="#94a3b8", width=11, anchor="w", font=("Consolas", 9, "bold")).pack(side="left")
            var = tk.StringVar(value=options[0])
            self.vars[key] = var
            cb = ttk.Combobox(row, textvariable=var, values=options, state="readonly")
            cb.pack(side="right", fill="x", expand=True)

        btn_row = tk.Frame(left, bg="#0e1320")
        btn_row.pack(fill="x", padx=16, pady=18)
        tk.Button(
            btn_row, text="📦 EXPORT PACK / MP4", bg="#0f766e", fg="#ffffff",
            font=("Segoe UI", 10, "bold"), relief="flat", pady=7,
            command=self._export_portal_asset
        ).pack(fill="x", pady=(0, 8))
        if portal.get("id") == "skills":
            tk.Button(
                btn_row, text="⚡ APPLY SKILLS", bg="#f8961e", fg="#07090f",
                font=("Segoe UI", 10, "bold"), relief="flat", pady=7,
                command=self._open_skills_runner
            ).pack(fill="x", pady=(0, 8))
        if portal.get("id") == "markets":
            tk.Button(
                btn_row, text="📈 PAPER BACKTEST", bg="#16a34a", fg="#ffffff",
                font=("Segoe UI", 10, "bold"), relief="flat", pady=7,
                command=self._open_markets_sim
            ).pack(fill="x", pady=(0, 8))
        tk.Button(
            btn_row, text="▶ GENERATE", bg=portal["accent"], fg="#07090f",
            font=("Segoe UI", 12, "bold"), relief="flat", pady=10,
            command=self._run_portal_action
        ).pack(fill="x", pady=(0, 8))

        for t in portal["targets"]:
            p = ROOT / t
            if p.exists():
                tk.Button(
                    btn_row, text=f"⚡ {p.stem}", bg="#171f33", fg="#e2e8f0",
                    relief="flat", pady=6, command=lambda fp=p: self._launch_target(fp)
                ).pack(fill="x", pady=2)

        self.canvas = tk.Canvas(right, bg="#05070c", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=14, pady=14)
        self._draw_stage()


    def _on_minds_click(self, ev):
        if self.current_portal.get("id") == "minds":
            for x1, y1, x2, y2, bid, _ in getattr(self, "_bot_hitboxes", []):
                if x1 <= ev.x <= x2 and y1 <= ev.y <= y2:
                    self._selected_bot = bid
                    self.state_data["selected_bot"] = bid
                    self._save_state()
                    self._draw_stage()
                    break

    def _draw_minds_tree(self, c, w, h, accent):
        import math, time
        pulse = 0.5 + 0.5 * math.sin(time.time() * 3.0)
        iq = self.state_data.get("iq_level", 148)
        evo = self.state_data.get("evolution", 76)
        bots = self.state_data.get("bots", [92, 88, 95, 84, 91, 97])
        custom_hyps = self.state_data.get("bot_hypotheses", {})
        hyps = {
            1: "تجزئة المشهد ومزامنة الإيقاع",
            2: "موازنة الألوان والحقبة",
            3: "اختيار زاوية الكاميرا والوجه",
            4: "تنقية الصوت والطبقات",
            5: "استخلاص أنماط النجاح",
            6: "تجميع القرار بانتظار التأكيد",
        }
        sel = int(self.state_data.get("selected_bot", getattr(self, "_selected_bot", 1)))
        self._selected_bot = sel
        self._bot_hitboxes = []
        c.create_text(28, 28, anchor="w", fill="#fff", font=("Segoe UI", 16, "bold"),
                      text=f"LIVE THOUGHT TREE | IQ {iq} | EVO {evo}% | 19 AGENTS LOCKED")
        rx, ry = int(w * 0.14), int(h * 0.52)
        rr = 28 + pulse * 5
        c.create_oval(rx - rr, ry - rr, rx + rr, ry + rr, fill=accent, outline="#fff", width=2)
        c.create_text(rx, ry, fill="#07090f", font=("Consolas", 10, "bold"), text="CORE")
        t1x, t2x = int(w * 0.44), int(w * 0.74)
        n = max(len(bots), 1)
        for i, sc in enumerate(bots):
            ty = int(h * 0.16) + i * int((h * 0.66) / max(n - 1, 1))
            c.create_line(rx + 24, ry, t1x - 20, ty, fill=accent, width=2 + sc / 50)
            for k, tag in enumerate(("PLAN", "OPT")):
                sy = max(48, min(int(h) - 96, ty + (-26 if k == 0 else 26)))
                col = "#38bdf8" if k == 0 else "#a78bfa"
                c.create_line(t1x + 20, ty, t2x - 14, sy, fill=col, width=2)
                c.create_oval(t2x - 12, sy - 11, t2x + 12, sy + 11, fill="#0f172a", outline=col, width=2)
                c.create_text(t2x, sy, fill="#e2e8f0", font=("Consolas", 8, "bold"), text=tag)
            r = 18 + sc / 100 * 8
            if sel == i + 1:
                c.create_oval(t1x - r - 6, ty - r - 6, t1x + r + 6, ty + r + 6, outline="#facc15", width=2, dash=(3, 2))
            c.create_oval(t1x - r, ty - r, t1x + r, ty + r, fill="#111827", outline=accent, width=3)
            c.create_text(t1x, ty, fill="#fff", font=("Consolas", 9, "bold"), text=f"B{i+1}:{sc}")
            self._bot_hitboxes.append((t1x - r - 8, ty - r - 8, t1x + r + 8, ty + r + 8, i + 1, sc))
        c.create_rectangle(24, h - 76, w - 24, h - 18, fill="#0f172a", outline="#facc15", width=1.5)
        score_now = bots[sel - 1] if 1 <= sel <= len(bots) else 0
        c.create_text(38, h - 47, anchor="w", fill="#facc15", font=("Segoe UI", 10, "bold"),
                      text=f"B{sel} ({score_now}/100) — {custom_hyps.get(str(sel)) or hyps.get(sel, '')}")
        c.bind("<Button-1>", self._on_minds_click)


    def _rotate_bot_hypothesis(self):
        sel = int(self.state_data.get("selected_bot", getattr(self, "_selected_bot", 1)))
        pool = [
            "تجزئة المشهد ومزامنة الإيقاع قبل الرندر",
            "موازنة تباين الألوان والحقبة الزمنية",
            "اختيار زاوية الكاميرا والوجه لذروة الحدث",
            "تنقية الصوت وموازنة طبقات الحوار",
            "استخلاص أنماط النجاح من المحاولات السابقة",
            "تجميع القرار في مسار آمن بانتظار التأكيد اليدوي",
            "اختبار مسار بديل منخفض الكلفة قبل التصدير",
            "رفع دقة الانتقالات بين اللقطات المتجاورة",
        ]
        custom = self.state_data.setdefault("bot_hypotheses", {})
        key = str(sel)
        current = custom.get(key, "")
        nxt = next((h for h in pool if h != current), pool[0])
        custom[key] = nxt
        bots = self.state_data.get("bots", [92, 88, 95, 84, 91, 97])
        if 1 <= sel <= len(bots):
            bots[sel - 1] = min(100, bots[sel - 1] + 1)
            self.state_data["bots"] = bots
        self._save_state()
        if hasattr(self, "_draw_stage"):
            self._draw_stage()

    def _draw_stage(self):
        c = self.canvas
        c.delete("all")
        w = max(self.body.winfo_width() - 410, 600)
        h = max(self.body.winfo_height() - 40, 480)
        accent = self.current_portal["accent"]
        pid = self.current_portal["id"]

        # Sky & Horizon
        c.create_rectangle(0, 0, w, int(h * 0.65), fill="#0b132b", outline="")
        c.create_rectangle(0, int(h * 0.65), w, h, fill="#111827", outline="")
        c.create_oval(int(w * 0.72), int(h * 0.12), int(w * 0.88), int(h * 0.28), fill=accent, outline="")

        if pid == "minds":
            self._draw_minds_tree(c, w, h, accent)
            self._minds_job = self.after(220, self._draw_stage)
        else:
            # Visual Rig / Character / Scene Nodes
            cx = int(w * 0.5)
            cy = int(h * 0.55)
            c.create_oval(cx - 90, cy - 170, cx + 90, cy + 10, outline=accent, width=3)
            c.create_oval(cx - 45, cy - 130, cx - 15, cy - 100, fill="#ffffff", outline="")
            c.create_oval(cx + 15, cy - 130, cx + 45, cy - 100, fill="#ffffff", outline="")
            c.create_line(cx - 120, cy + 30, cx + 120, cy + 30, fill=accent, width=6)
            c.create_line(cx, cy + 30, cx, cy + 160, fill=accent, width=8)
            tags = [f"{k}: {v.get()}" for k, v in self.vars.items() if k != "title" and v.get()]
            for idx, tag in enumerate(tags[:6]):
                c.create_text(28, 34 + idx * 26, anchor="w", fill="#e2e8f0", font=("Consolas", 10, "bold"), text=tag)

        title = self.vars.get("title", tk.StringVar()).get().strip()
        if title:
            c.create_text(int(w * 0.5), int(h * 0.9), fill="#ffffff", font=("Segoe UI", 20, "bold"), text=title)



    def _open_skills_runner(self):
        import tkinter as tk
        from tkinter import ttk, messagebox
        try:
            from salma_skills_executor_2027 import SalmaSkillsExecutor2027
        except Exception as exc:
            messagebox.showerror("المهارات", str(exc))
            return
        ex = SalmaSkillsExecutor2027()
        skills = ex.discover_skills(250)
        win = tk.Toplevel(self)
        win.title("SALMA 2027 — تطبيق المهارات فعلياً")
        win.geometry("860x560")
        win.configure(bg="#0b1020")

        top = tk.Frame(win, bg="#0b1020")
        top.pack(fill="x", padx=12, pady=10)
        q = tk.StringVar()
        tk.Entry(top, textvariable=q, bg="#171f33", fg="#fff", insertbackground="#fff", relief="flat", font=("Segoe UI", 11)).pack(side="left", fill="x", expand=True, ipady=5)

        cols = ("id", "source", "mode", "script")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=16)
        for c, w in [("id", 240), ("source", 170), ("mode", 130), ("script", 290)]:
            tree.heading(c, text=c.upper())
            tree.column(c, width=w)
        tree.pack(fill="both", expand=True, padx=12)

        def refresh(*_):
            term = q.get().strip().lower()
            tree.delete(*tree.get_children())
            for i, sk in enumerate(skills):
                hay = f"{sk.get('id','')} {sk.get('source','')} {sk.get('script','')}".lower()
                if term and term not in hay:
                    continue
                tree.insert("", "end", iid=str(i), values=(sk.get("id",""), sk.get("source",""), sk.get("mode",""), sk.get("script","")))

        q.trace_add("write", refresh)
        refresh()

        status_lbl = tk.Label(win, text="جاهز للتطبيق المحلي (NO PUSH)", bg="#0b1020", fg="#4ade80", font=("Consolas", 10))
        status_lbl.pack(fill="x", padx=12, pady=6)

        btns = tk.Frame(win, bg="#0b1020")
        btns.pack(fill="x", padx=12, pady=(0, 12))

        def run_selected(spawn=False):
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("تنبيه", "اختر مهارة أولاً.")
                return
            sk = skills[int(sel[0])]
            ctx = {
                "title": self.vars.get("title", tk.StringVar()).get(),
                "selected_bot": int(self.state_data.get("selected_bot", 1)),
                "spawn_process": spawn,
            }
            res = ex.execute_skill(sk, ctx)
            status_lbl.config(text=f"{res.get('status')} — {res.get('detail')}")
            messagebox.showinfo("تطبيق المهارة", f"{res.get('status')}\n{res.get('detail')}\n{res.get('bundle')}")

        tk.Button(btns, text="⚡ APPLY SKILL", bg="#f8961e", fg="#07090f", font=("Segoe UI", 10, "bold"), relief="flat", padx=14, pady=7, command=lambda: run_selected(False)).pack(side="left", padx=4)
        tk.Button(btns, text="🚀 LAUNCH .PY", bg="#0ea5e9", fg="#07090f", font=("Segoe UI", 10, "bold"), relief="flat", padx=14, pady=7, command=lambda: run_selected(True)).pack(side="left", padx=4)


    
def _open_anime_fight_studio(root):
    import tkinter as tk
    from tkinter import messagebox
    import webbrowser
    from salma_anime_fight_studio_2027 import ROSTER, FIGHT_STYLES, build_anime_battle

    win = tk.Toplevel(root)
    win.title("Salma Anime Fight Studio (15-30s)")
    win.geometry("680x440")
    win.configure(bg="#090d16")

    names = list(ROSTER.keys())
    auto_var = tk.BooleanVar(value=True)
    fa_var = tk.StringVar(value="Saitama")
    fb_var = tk.StringVar(value="Goku")
    ca_var = tk.StringVar(value="#facc15")
    cb_var = tk.StringVar(value="#38bdf8")
    style_var = tk.StringVar(value=FIGHT_STYLES[0])
    dur_var = tk.IntVar(value=24)

    grid = tk.Frame(win, bg="#090d16")
    grid.pack(fill="x", padx=14, pady=12)

    tk.Checkbutton(grid, text="وضع أوتوماتيكي كامل (Auto Roster & Colors)", variable=auto_var, bg="#090d16", fg="#38bdf8", selectcolor="#0f172a").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))

    tk.Label(grid, text="الشخصية A:", bg="#090d16", fg="#e2e8f0").grid(row=1, column=0, sticky="w")
    tk.OptionMenu(grid, fa_var, *names).grid(row=1, column=1, sticky="ew")
    tk.Label(grid, text="لون A:", bg="#090d16", fg="#e2e8f0").grid(row=1, column=2, sticky="w")
    tk.Entry(grid, textvariable=ca_var, width=12).grid(row=1, column=3, sticky="w")

    tk.Label(grid, text="الشخصية B:", bg="#090d16", fg="#e2e8f0").grid(row=2, column=0, sticky="w")
    tk.OptionMenu(grid, fb_var, *names).grid(row=2, column=1, sticky="ew")
    tk.Label(grid, text="لون B:", bg="#090d16", fg="#e2e8f0").grid(row=2, column=2, sticky="w")
    tk.Entry(grid, textvariable=cb_var, width=12).grid(row=2, column=3, sticky="w")

    tk.Label(grid, text="أسلوب القتال:", bg="#090d16", fg="#e2e8f0").grid(row=3, column=0, sticky="w")
    tk.OptionMenu(grid, style_var, *FIGHT_STYLES).grid(row=3, column=1, columnspan=2, sticky="ew")
    tk.Spinbox(grid, from_=15, to=30, textvariable=dur_var, width=6).grid(row=3, column=3, sticky="w")

    out = tk.Text(win, height=11, bg="#0f172a", fg="#cbd5e1", relief="flat")
    out.pack(fill="both", expand=True, padx=14, pady=(4, 10))

    last_html = {"path": ""}

    def run_battle():
        try:
            is_auto = auto_var.get()
            rep = build_anime_battle(
                fighter_a=None if is_auto else fa_var.get(),
                fighter_b=None if is_auto else fb_var.get(),
                color_a=None if is_auto else (ca_var.get().strip() or None),
                color_b=None if is_auto else (cb_var.get().strip() or None),
                fight_style=None if is_auto else style_var.get(),
                duration_sec=int(dur_var.get()),
                auto_mode=is_auto,
            )
            last_html["path"] = rep["preview_html"]
            out.delete("1.0", "end")
            out.insert("end", f"Battle ID: {rep['battle_id']}\n{rep['fighter_a']} VS {rep['fighter_b']} ({rep['duration_sec']}s)\nDir: {rep['battle_dir']}\nHTML: {rep['preview_html']}")
        except Exception as exc:
            messagebox.showerror("Anime Studio Error", str(exc))

    btns = tk.Frame(win, bg="#090d16")
    btns.pack(fill="x", padx=14, pady=(0, 12))
    tk.Button(btns, text="▶ GENERATE 15-30s FIGHT", bg="#2563eb", fg="#fff", relief="flat", command=run_battle).pack(side="left", padx=(0, 8))
    tk.Button(btns, text="Open Preview", bg="#1e293b", fg="#e2e8f0", relief="flat", command=lambda: last_html["path"] and webbrowser.open(last_html["path"])).pack(side="left")

def _open_markets_sim(self):
        import tkinter as tk
        from tkinter import filedialog, messagebox
        try:
            from salma_markets_2027 import run_backtest
        except Exception as exc:
            messagebox.showerror("MARKETS", str(exc))
            return

        win = tk.Toplevel(self)
        win.title("SALMA 2027 — MARKETS (Paper Trading & Backtest Only)")
        win.geometry("720x460")
        win.configure(bg="#0b1020")

        tk.Label(
            win,
            text="وضع محاكاة ورقية واختبار رجعي فقط — لا تنفيذ حقيقي ولا PUSH",
            bg="#0b1020", fg="#facc15", font=("Segoe UI", 10, "bold")
        ).pack(fill="x", padx=12, pady=(10, 4))

        form = tk.Frame(win, bg="#0b1020")
        form.pack(fill="x", padx=12, pady=6)

        sym_var = tk.StringVar(value="EURUSD")
        csv_var = tk.StringVar(value="")
        cap_var = tk.StringVar(value="10000")
        fast_var = tk.StringVar(value="5")
        slow_var = tk.StringVar(value="15")

        for lbl, var in [("الرمز", sym_var), ("رأس المال الورقي", cap_var), ("SMA سريع", fast_var), ("SMA بطيء", slow_var)]:
            tk.Label(form, text=lbl, bg="#0b1020", fg="#cbd5e1", font=("Segoe UI", 9)).pack(side="left", padx=(6, 2))
            tk.Entry(form, textvariable=var, width=10, bg="#171f33", fg="#fff", relief="flat").pack(side="left", padx=(0, 8))

        out = tk.Text(win, bg="#0f172a", fg="#e2e8f0", font=("Consolas", 10), height=16)
        out.pack(fill="both", expand=True, padx=12, pady=8)

        def run_sim():
            try:
                cap = float(cap_var.get() or 10000)
                fast = int(fast_var.get() or 5)
                slow = int(slow_var.get() or 15)
            except ValueError:
                messagebox.showwarning("إدخال", "تحقق من أرقام رأس المال والمتوسطات.")
                return
            csv_path = csv_var.get().strip() or None
            rep = run_backtest(sym_var.get().strip() or "EURUSD", cap, fast, slow, csv_path=csv_path)
            out.delete("1.0", "end")
            import json
            out.insert("end", json.dumps(rep, ensure_ascii=False, indent=2))

        def pick_csv():
            fp = filedialog.askopenfilename(title="اختر ملف CSV للأسعار", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
            if fp:
                csv_var.set(fp)
                run_sim()
        tk.Button(form, text="Browse CSV", bg="#1e293b", fg="#e2e8f0", relief="flat", command=pick_csv).pack(side="left", padx=(4, 0))
        tk.Button(
            win, text="▶ RUN PAPER BACKTEST", bg="#16a34a", fg="#ffffff",
            font=("Segoe UI", 10, "bold"), relief="flat", pady=7, command=run_sim
        ).pack(fill="x", padx=12, pady=(0, 12))
        run_sim()

    def _export_portal_asset(self):
        try:
            from salma_engine_2027 import SalmaEngine2027
        except Exception as exc:
            from tkinter import messagebox
            messagebox.showerror("المحرك", str(exc))
            return
        pid = self.current_portal.get("id", "video")
        cfg = {k: v.get() for k, v in getattr(self, "vars", {}).items() if hasattr(v, "get")}
        cfg["portal_id"] = pid
        cfg["selected_bot"] = int(self.state_data.get("selected_bot", 1))
        targets = self.current_portal.get("targets", [])
        eng = SalmaEngine2027()
        if pid == "manga":
            out = eng.build_manga_pack(cfg)
            from tkinter import messagebox
            messagebox.showinfo("MANGA", f"تم إنشاء حزمة المانغا:\n{out}")
            return
        if pid == "games":
            out = eng.build_game_blueprint(cfg)
            from tkinter import messagebox
            messagebox.showinfo("GAMES", f"تم إنشاء مخطط المرحلة:\n{out}")
            return
        def _done(res):
            def _ui():
                from tkinter import messagebox
                self.state_data["last_export"] = res
                self._save_state()
                messagebox.showinfo("EXPORT", f"{res.get('message')}\nAB Score: {res.get('ab_score')}\n{res.get('bundle')}")
            self.after(0, _ui)
        eng.export_video_async(cfg, targets, _done)

    def _run_portal_action(self):
        self.state_data["title"] = self.vars.get("title", tk.StringVar()).get().strip()
        self.state_data["iq_level"] = min(240, self.state_data.get("iq_level", 148) + 2)
        self.state_data["evolution"] = min(100, self.state_data.get("evolution", 76) + 1)
        bots = [min(100, v + (1 if i % 2 == 0 else 0)) for i, v in enumerate(self.state_data.get("bots", [92, 88, 95, 84, 91, 97]))]
        self.state_data["bots"] = bots
        self._save_state()
        self._draw_stage()
        for t in self.current_portal["targets"]:
            fp = ROOT / t
            if fp.exists():
                self._launch_target(fp)
                break

    def _launch_target(self, fp: pathlib.Path):
        if fp.suffix.lower() == ".py":
            subprocess.Popen([sys.executable, str(fp)], cwd=str(ROOT))
        else:
            subprocess.Popen(["cmd", "/c", "start", "", str(fp)], cwd=str(ROOT))

if __name__ == "__main__":
    SalmaPortals2027().mainloop()