import json
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

ROOT_DIR = Path(r"E:\Salma_AI_OS")
SPIDER_DIR = ROOT_DIR / "spider_learning"
AUTONOMY_DIR = ROOT_DIR / "spider_autonomy"
AGENTS_FILE = SPIDER_DIR / "agents.json"
SPECS_OUT_DIR = ROOT_DIR / "desktop_hub_specs"


def load_agents_count_and_list() -> tuple[int, list[dict]]:
    if not AGENTS_FILE.exists():
        return 0, []
    try:
        data = json.loads(AGENTS_FILE.read_text(encoding="utf-8-sig"))
        agents = data.get("agents", [])
        return len(agents), agents
    except Exception:
        return 0, []


DOMAINS = [
    {
        "id": "apps_games",
        "icon": "🎮",
        "title": "صناعة التطبيقات والألعاب",
        "subtitle": "السيناريو، سيناريو اللعبة، الحقبة الزمنية، والستايل / الاستوديو",
        "features": [
            {
                "id": "scenario_studio",
                "name": "مختبر السيناريو والحقبة والستايل",
                "desc": "تحديد القصة، سيناريو اللعبة، الحقبة الزمنية، وأسلوب الرسم أو الاستوديو وحفظ حزمة المواصفات.",
                "type": "studio_builder",
            },
            {
                "id": "app_architecture",
                "name": "هيكلة التطبيق والواجهات",
                "desc": "تقسيم الشاشات، مسارات المستخدم، وقواعد حفظ البيانات المحلية بأمان.",
                "type": "info_panel",
                "details": [
                    "فصل طبقة الواجهة عن طبقة البيانات والمنطق.",
                    "حفظ الإعدادات والمواصفات في ملفات JSON/SQLite محلية.",
                    "منع أي تنفيذ خارجي أو نشر تلقائي دون موافقة صريحة.",
                ],
            },
        ],
    },
    {
        "id": "video_camera",
        "icon": "📷",
        "title": "الفيديوهات والوسائط والكاميرا",
        "subtitle": "إدارة المقاطع، إعدادات الكاميرا، وتجهيز المشاهد (بدون نشر تلقائي)",
        "features": [
            {
                "id": "camera_capture",
                "name": "وحدة الكاميرا والالتقاط",
                "desc": "فحص إعدادات الكاميرا والمصادر المرئية المحلية وتجهيز قوائم الالتقاط.",
                "type": "info_panel",
                "details": [
                    "التحقق من الأجهزة والمجلدات المحلية للوسائط.",
                    "تجهيز المقاطع الأولية في مجلدات محلية للمراجعة.",
                    "النشر الخارجي يبقى معطلاً افتراضياً ويتطلب قراراً مباشراً.",
                ],
            },
            {
                "id": "video_studio",
                "name": "استوديو الفيديوهات والمشاهد",
                "desc": "تنظيم المقاطع، الصيغ، ونسب العرض، ومراجعة ملفات الاستوديو الحالية.",
                "type": "info_panel",
                "details": [
                    "استعراض سكربتات الفيديو الموجودة في Salma_AI_OS.",
                    "اختيار مدة المقطع والأبعاد والنمط قبل المعالجة.",
                ],
            },
        ],
    },
    {
        "id": "agents_skills",
        "icon": "🤖",
        "title": "الوكلاء الـ19 والمهارات",
        "subtitle": "استعراض الوكلاء الـ19 بهوياتهم وذاكرتهم ومراجعة المهارات المقترحة",
        "features": [
            {
                "id": "agents_directory",
                "name": "سجل الوكلاء الـ19 (قراءة وحماية الهوية)",
                "desc": "عرض الوكلاء الـ19 المعرفين في agents.json دون إضافة وكلاء أو تعديل هوياتهم.",
                "type": "agents_viewer",
            },
            {
                "id": "skills_store",
                "name": "مستودع المهارات المقترحة (LearningStore)",
                "desc": "قراءة المهارات المسجلة بحالة proposed والنسخ الاحتياطية بأمان.",
                "type": "skills_viewer",
            },
        ],
    },
    {
        "id": "spider_autonomy",
        "icon": "🕷️",
        "title": "محرك Spider والتعلّم والذاكرة",
        "subtitle": "تشغيل دورات التعلّم وفحص الاستقلالية ومراقبة المخرجات",
        "features": [
            {
                "id": "cycle_runner_ctrl",
                "name": "تشغيل دورة Spider الموحدة",
                "desc": "تشغيل spider_cycle_runner.py عند الطلب ومراقبة المخرجات.",
                "type": "command_runner",
                "cmd": [sys.executable, str(SPIDER_DIR / "spider_cycle_runner.py")],
                "cwd": str(SPIDER_DIR),
            },
            {
                "id": "autonomy_status_ctrl",
                "name": "فحص حالة محرك الاستقلالية (--status)",
                "desc": "التحقق من قاعدة spider_autonomy.sqlite3 وسلامتها دون تغيير.",
                "type": "command_runner",
                "cmd": [sys.executable, str(AUTONOMY_DIR / "run.py"), "--status"],
                "cwd": str(AUTONOMY_DIR),
            },
        ],
    },
]


class SalmaDesktopHub(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Salma AI OS — Desktop Hub")
        self.geometry("1120x740")
        self.minsize(900, 600)
        self.configure(bg="#0f172a")

        self.history: list[tuple[str, dict | None]] = [("home", None)]
        self._configure_styles()
        self._build_chrome()
        self.navigate("home", None, push_history=False)

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#0f172a")
        style.configure("Card.TFrame", background="#1e293b", relief="flat")
        style.configure(
            "Title.TLabel",
            background="#0f172a",
            foreground="#f8fafc",
            font=("Segoe UI", 18, "bold"),
        )
        style.configure(
            "Sub.TLabel",
            background="#0f172a",
            foreground="#94a3b8",
            font=("Segoe UI", 10),
        )
        style.configure(
            "Breadcrumb.TLabel",
            background="#1e293b",
            foreground="#38bdf8",
            font=("Segoe UI", 10, "bold"),
        )
        style.configure(
            "Action.TButton",
            background="#2563eb",
            foreground="#ffffff",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 6),
        )
        style.map("Action.TButton", background=[("active", "#1d4ed8")])
        style.configure(
            "Nav.TButton",
            background="#334155",
            foreground="#f8fafc",
            font=("Segoe UI", 10),
            padding=(10, 5),
        )
        style.map("Nav.TButton", background=[("active", "#475569")])

    def _build_chrome(self) -> None:
        top_bar = tk.Frame(self, bg="#1e293b", padx=14, pady=10)
        top_bar.pack(fill="x")

        self.btn_back = ttk.Button(top_bar, text="← رجوع", style="Nav.TButton", command=self.go_back)
        self.btn_back.pack(side="left", padx=(0, 8))

        self.btn_home = ttk.Button(top_bar, text="⌂ الرئيسية", style="Nav.TButton", command=self.go_home)
        self.btn_home.pack(side="left", padx=(0, 14))

        self.lbl_breadcrumb = ttk.Label(top_bar, text="الرئيسية", style="Breadcrumb.TLabel")
        self.lbl_breadcrumb.pack(side="left", fill="x", expand=True)

        count, _ = load_agents_count_and_list()
        status_txt = f"الوكلاء: {count} | النشر التلقائي: معطل"
        tk.Label(
            top_bar,
            text=status_txt,
            bg="#1e293b",
            fg="#a7f3d0",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right")

        self.content_host = ttk.Frame(self)
        self.content_host.pack(fill="both", expand=True, padx=18, pady=16)

    def _clear_content(self) -> None:
        for child in self.content_host.winfo_children():
            child.destroy()

    def navigate(self, view: str, payload: dict | None, push_history: bool = True) -> None:
        if push_history:
            current = self.history[-1] if self.history else None
            if current != (view, payload):
                self.history.append((view, payload))

        self.btn_back.configure(state="normal" if len(self.history) > 1 else "disabled")
        self._clear_content()

        if view == "home":
            self.lbl_breadcrumb.configure(text="الرئيسية — اختر مجالاً للدخول")
            self._render_home()
        elif view == "domain" and payload:
            self.lbl_breadcrumb.configure(text=f"الرئيسية / {payload['title']}")
            self._render_domain(payload)
        elif view == "feature" and payload:
            domain = payload["domain"]
            feat = payload["feature"]
            self.lbl_breadcrumb.configure(text=f"الرئيسية / {domain['title']} / {feat['name']}")
            self._render_feature(domain, feat)

    def go_back(self) -> None:
        if len(self.history) > 1:
            self.history.pop()
            view, payload = self.history[-1]
            self.navigate(view, payload, push_history=False)

    def go_home(self) -> None:
        self.navigate("home", None, push_history=True)

    def _render_home(self) -> None:
        ttk.Label(self.content_host, text="منظومة سلمى — مركز التحكم المكتبي", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            self.content_host,
            text="اضغط على أي خانة للدخول إلى ميزاتها وخياراتها التفصيلية، واستخدم زر «رجوع» للعودة في أي لحظة.",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(2, 14))

        grid = tk.Frame(self.content_host, bg="#0f172a")
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        for idx, dom in enumerate(DOMAINS):
            r, c = divmod(idx, 2)
            card = tk.Frame(grid, bg="#1e293b", padx=18, pady=16, highlightthickness=1, highlightbackground="#334155")
            card.grid(row=r, column=c, sticky="nsew", padx=8, pady=8)

            header = tk.Frame(card, bg="#1e293b")
            header.pack(fill="x")
            tk.Label(header, text=dom["icon"], bg="#1e293b", fg="#f8fafc", font=("Segoe UI Emoji", 24)).pack(side="left", padx=(0, 12))
            tk.Label(header, text=dom["title"], bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 14, "bold")).pack(side="left", anchor="w")

            tk.Label(
                card,
                text=dom["subtitle"],
                bg="#1e293b",
                fg="#cbd5e1",
                font=("Segoe UI", 10),
                wraplength=440,
                justify="left",
            ).pack(anchor="w", pady=(8, 12))

            tk.Label(
                card,
                text=f"عدد الميزات داخل الخانة: {len(dom['features'])}",
                bg="#1e293b",
                fg="#38bdf8",
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor="w", pady=(0, 10))

            ttk.Button(
                card,
                text="دخول الخانة ←",
                style="Action.TButton",
                command=lambda d=dom: self.navigate("domain", d, push_history=True),
            ).pack(anchor="w")

    def _render_domain(self, domain: dict) -> None:
        ttk.Label(self.content_host, text=f"{domain['icon']}  {domain['title']}", style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.content_host, text=domain["subtitle"], style="Sub.TLabel").pack(anchor="w", pady=(2, 14))

        for feat in domain["features"]:
            box = tk.Frame(self.content_host, bg="#1e293b", padx=16, pady=14, highlightthickness=1, highlightbackground="#334155")
            box.pack(fill="x", pady=7)

            tk.Label(box, text=feat["name"], bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 12, "bold")).pack(anchor="w")
            tk.Label(
                box,
                text=feat["desc"],
                bg="#1e293b",
                fg="#cbd5e1",
                font=("Segoe UI", 10),
                wraplength=960,
                justify="left",
            ).pack(anchor="w", pady=(4, 10))

            ttk.Button(
                box,
                text="فتح الميزة ←",
                style="Action.TButton",
                command=lambda f=feat, d=domain: self.navigate("feature", {"domain": d, "feature": f}, push_history=True),
            ).pack(anchor="w")

    def _render_feature(self, domain: dict, feat: dict) -> None:
        ttk.Label(self.content_host, text=feat["name"], style="Title.TLabel").pack(anchor="w")
        ttk.Label(self.content_host, text=feat["desc"], style="Sub.TLabel").pack(anchor="w", pady=(2, 12))

        ftype = feat.get("type")
        if ftype == "studio_builder":
            self._build_studio_builder()
        elif ftype == "agents_viewer":
            self._build_agents_viewer()
        elif ftype == "skills_viewer":
            self._build_skills_viewer()
        elif ftype == "command_runner":
            self._build_command_runner(feat)
        else:
            panel = tk.Frame(self.content_host, bg="#1e293b", padx=16, pady=16, highlightthickness=1, highlightbackground="#334155")
            panel.pack(fill="both", expand=True)
            for item in feat.get("details", []):
                tk.Label(panel, text=f"• {item}", bg="#1e293b", fg="#e2e8f0", font=("Segoe UI", 11)).pack(anchor="w", pady=4)

    def _build_studio_builder(self) -> None:
        form = tk.Frame(self.content_host, bg="#1e293b", padx=16, pady=16, highlightthickness=1, highlightbackground="#334155")
        form.pack(fill="x")

        fields = [
            ("السيناريو / القصة:", ["مغامرة واستكشاف", "لغز وتحقيق", "بناء وإدارة مشروع", "سيناريو مخصص"]),
            ("سيناريو اللعبة / التطبيق:", ["منصة تفاعلية بخطوات", "مغامرة قرارات متفرعة", "أداة إنتاج وإدارة", "لوحة تحكم ذكية"]),
            ("الحقبة الزمنية:", ["المستقبل القريب", "العصور الوسطى", "الحديثة / المعاصرة", "الخيال العلمي"]),
            ("الستايل / أسلوب الاستوديو:", ["حديث نظيف (Modern UI)", "سينمائي داكن", "كرتوني ملون", "تقني هندسي"]),
        ]
        vars_map: dict[str, tk.StringVar] = {}

        for row_idx, (label_txt, choices) in enumerate(fields):
            tk.Label(form, text=label_txt, bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")).grid(
                row=row_idx, column=0, sticky="w", padx=(0, 12), pady=6
            )
            var = tk.StringVar(value=choices[0])
            vars_map[label_txt] = var
            combo = ttk.Combobox(form, textvariable=var, values=choices, width=42)
            combo.grid(row=row_idx, column=1, sticky="w", pady=6)

        tk.Label(form, text="ملاحظات إضافية:", bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")).grid(
            row=len(fields), column=0, sticky="nw", padx=(0, 12), pady=6
        )
        notes_box = tk.Text(form, height=4, width=45, bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff")
        notes_box.grid(row=len(fields), column=1, sticky="w", pady=6)

        preview = scrolledtext.ScrolledText(self.content_host, height=11, bg="#0b1120", fg="#e2e8f0", font=("Consolas", 10))
        preview.pack(fill="both", expand=True, pady=(12, 0))

        def save_spec() -> None:
            SPECS_OUT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            payload = {
                "created_at": datetime.now().isoformat(),
                "selections": {k: v.get() for k, v in vars_map.items()},
                "notes": notes_box.get("1.0", "end").strip(),
            }
            out_path = SPECS_OUT_DIR / f"spec_{stamp}.json"
            out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            preview.delete("1.0", "end")
            preview.insert("1.0", f"تم حفظ المواصفات في:\n{out_path}\n\n" + json.dumps(payload, ensure_ascii=False, indent=2))
            messagebox.showinfo("تم الحفظ", f"تم حفظ ملف المواصفات:\n{out_path.name}")

        ttk.Button(form, text="حفظ حزمة المواصفات", style="Action.TButton", command=save_spec).grid(
            row=len(fields) + 1, column=1, sticky="w", pady=(10, 0)
        )

    def _build_agents_viewer(self) -> None:
        total, agents = load_agents_count_and_list()
        txt = scrolledtext.ScrolledText(self.content_host, bg="#0b1120", fg="#e2e8f0", font=("Consolas", 10))
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", f"إجمالي الوكلاء المسجلين: {total}\n" + "=" * 60 + "\n")
        for idx, ag in enumerate(agents, 1):
            txt.insert(
                "end",
                f"{idx:02d}. id={ag.get('id')} | name_ar={ag.get('name_ar')} | specialty={ag.get('specialty')}\n"
                f"    role={ag.get('role')}\n\n",
            )
        txt.configure(state="disabled")

    def _build_skills_viewer(self) -> None:
        txt = scrolledtext.ScrolledText(self.content_host, bg="#0b1120", fg="#e2e8f0", font=("Consolas", 10))
        txt.pack(fill="both", expand=True)
        try:
            if str(SPIDER_DIR) not in sys.path:
                sys.path.insert(0, str(SPIDER_DIR))
            import spider_learning_core as core

            store = core.LearningStore()
            skills = store.list_skills() if hasattr(store, "list_skills") else []
            txt.insert("1.0", f"عدد المهارات في LearningStore: {len(skills)}\n" + "=" * 60 + "\n")
            for sk in skills:
                txt.insert(
                    "end",
                    f"- id={sk.get('id')} | agent={sk.get('agent_id')} | status={sk.get('status')} | title={sk.get('title')}\n",
                )
        except Exception as exc:
            txt.insert("1.0", f"تعذرت قراءة LearningStore: {exc}")
        txt.configure(state="disabled")

    def _build_command_runner(self, feat: dict) -> None:
        out = scrolledtext.ScrolledText(self.content_host, bg="#0b1120", fg="#a7f3d0", font=("Consolas", 10))
        out.pack(fill="both", expand=True, pady=(0, 10))

        def run_now() -> None:
            out.delete("1.0", "end")
            out.insert("1.0", "جارٍ التنفيذ...\n")
            self.update_idletasks()
            try:
                proc = subprocess.run(
                    feat["cmd"],
                    cwd=feat.get("cwd", str(ROOT_DIR)),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                out.delete("1.0", "end")
                out.insert("1.0", f"returncode={proc.returncode}\n\nSTDOUT:\n{proc.stdout}\n\nSTDERR:\n{proc.stderr}")
            except Exception as exc:
                out.delete("1.0", "end")
                out.insert("1.0", f"خطأ أثناء التشغيل: {exc}")

        ttk.Button(self.content_host, text="تشغيل الآن", style="Action.TButton", command=run_now).pack(anchor="w")


if __name__ == "__main__":
    app = SalmaDesktopHub()
    app.mainloop()
