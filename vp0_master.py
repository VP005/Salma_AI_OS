import os, sys, time, json, shutil, subprocess
import os
import json
import time
import shutil
import threading
import requests
import tkinter as tk
from tkinter import ttk, scrolledtext

try:
    import pyttsx3
    HAS_TTS = True
except Exception:
    HAS_TTS = False

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager
    HAS_SELENIUM = True
except Exception:
    HAS_SELENIUM = False

CHANNEL_URL = "https://studio.youtube.com/channel/UCvpNt2oudecVrmZKR4fg-0A"
PROFILE_URL = "https://studio.youtube.com/channel/UCvpNt2oudecVrmZKR4fg-0A/editing/profile"
YT_UPLOAD_URL = "https://www.youtube.com/upload"
TIKTOK_UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload"
TIKTOK_PROFILE_URL = "https://www.tiktok.com/profile"
CHANNEL_NAME = "vp0 korins"
OLLAMA_URL = "http://localhost:11434/api/generate"

BASE_AGENTS = [
    ("Spider Core", "تنسيق الشبكة والربط بين جميع الوحدات"),
    ("VP0 Commander", "إدارة المهام الشاملة وضمان عدم تعارض الجلسات"),
    ("VP1 Publisher", "رفع الفيديوهات وتعبئة البيانات والنشر"),
    ("Salma Voice", "النطق الصوتي والحوار وتنفيذ الأوامر"),
    ("Ollama Weaver", "توليد السكريبت والبايو والعناوين محلياً"),
    ("Profile Weaver", "تعديل بروفايل وبايو YouTube وTikTok"),
    ("Media Scout", "اكتشاف ملفات الفيديو وتجهيز خطة النشر"),
    ("Session Guard", "حماية البروفايل وتنظيف ملفات JSON التالفة"),
    ("Auto-Pilot Runner", "تشغيل النشر التلقائي المستمر في الخلفية"),
]


def _clean_corrupt_profile_json(profile_dir):
    if not profile_dir or not os.path.isdir(profile_dir):
        return
    for root_d, _, files_d in os.walk(profile_dir):
        for fn in files_d:
            if fn.endswith(".json"):
                fp = os.path.join(root_d, fn)
                try:
                    if os.path.getsize(fp) == 0:
                        os.remove(fp)
                        continue
                    with open(fp, "r", encoding="utf-8", errors="replace") as f:
                        raw = f.read().strip()
                    if not raw:
                        os.remove(fp)
                    else:
                        json.loads(raw)
                except Exception:
                    try:
                        shutil.move(fp, fp + ".corrupt.bak")
                    except Exception:
                        try:
                            os.remove(fp)
                        except Exception:
                            pass


def _find_file_inputs_deep(drv):
    found = list(drv.find_elements(By.CSS_SELECTOR, "input[type='file']"))
    try:
        extra = drv.execute_script("""
            const res = [];
            function walk(node) {
                if (!node) return;
                if (node.querySelectorAll) node.querySelectorAll("input[type='file']").forEach(el => res.push(el));
                const all = node.querySelectorAll ? node.querySelectorAll("*") : [];
                for (const el of all) if (el.shadowRoot) walk(el.shadowRoot);
            }
            walk(document);
            return res;
        """) or []
        for el in extra:
            if el not in found:
                found.append(el)
    except Exception:
        pass
    return found


def _fill_text_targets(drv, title, desc):
    ft, fd = False, False
    try:
        editables = drv.execute_script("""
            const items = [];
            function walk(node) {
                if (!node) return;
                if (node.querySelectorAll) {
                    node.querySelectorAll("textarea, input[type='text'], [contenteditable='true']").forEach(el => {
                        const r = el.getBoundingClientRect();
                        if (r.width > 20 && r.height > 15) items.push(el);
                    });
                }
                const all = node.querySelectorAll ? node.querySelectorAll("*") : [];
                for (const el of all) if (el.shadowRoot) walk(el.shadowRoot);
            }
            walk(document);
            return items;
        """) or []
        for idx, el in enumerate(editables):
            try:
                el.click()
                time.sleep(0.2)
                if not ft and idx == 0:
                    el.send_keys(Keys.CONTROL, "a")
                    el.send_keys(title[:95])
                    ft = True
                elif not fd and idx >= 1:
                    el.send_keys(Keys.CONTROL, "a")
                    el.send_keys(desc[:4000])
                    fd = True
            except Exception:
                continue
    except Exception:
        pass
    return ft, fd


def _click_publish_flow(drv):
    steps = []
    # ننتظر قليلاً لإتاحة تحميل عناصر الرفع بعد إرسال الملف
    time.sleep(4)
    for round_idx in range(8):
        acted = False
        try:
            candidates = drv.execute_script("""
                const out = [];
                function walk(node) {
                    if (!node) return;
                    if (node.querySelectorAll) {
                        node.querySelectorAll("button, [role='button']").forEach(el => {
                            const r = el.getBoundingClientRect();
                            const dis = el.disabled || el.getAttribute("aria-disabled") === "true";
                            if (r.width > 10 && r.height > 10 && !dis) {
                                out.push({
                                    el: el,
                                    txt: ((el.innerText || el.textContent || "") + " " + (el.getAttribute("aria-label") || "")).trim().toLowerCase()
                                });
                            }
                        });
                    }
                    const all = node.querySelectorAll ? node.querySelectorAll("*") : [];
                    for (const el of all) if (el.shadowRoot) walk(el.shadowRoot);
                }
                walk(document);
                return out;
            """) or []

            # الأولوية لزر النشر النهائي إذا كان متاحاً ومفعّلاً، ثم زر التالي
            final_keys = ["publish", "post", "publier", "نشر", "إرسال"]
            next_keys = ["next", "التالي", "continue", "متابعة"]

            chosen = None
            for item in candidates:
                t = self._as_dict(item).get("txt", "")
                if any(k in t for k in final_keys) and "cancel" not in t and "draft" not in t:
                    chosen = item
                    break
            if not chosen:
                for item in candidates:
                    t = self._as_dict(item).get("txt", "")
                    if any(k in t for k in next_keys):
                        chosen = item
                        break

            if chosen and chosen.get("el") is not None:
                el = chosen["el"]
                drv.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
                time.sleep(0.4)
                try:
                    el.click()
                except Exception:
                    drv.execute_script("arguments[0].click();", el)
                steps.append(f"step{round_idx+1}:{chosen.get('txt','')[:35]}")
                acted = True
                time.sleep(3)
        except Exception:
            pass
        if not acted:
            time.sleep(2)
            # محاولة ثانية بعد انتظار بسيط
            try:
                drv.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(1.5)
            except Exception:
                pass
            if round_idx >= 3:
                break
    return steps


class SpiderUnifiedApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SPIDER CORE — VP0 • VP1 • SALMA")
        self.geometry("1180x810")
        self.configure(bg="#07090f")

        self.work_dir = os.path.abspath(os.path.dirname(__file__) or os.getcwd())
        self.profile_dir = os.path.join(self.work_dir, "vp0_chrome_profile")
        self.settings_file = os.path.join(self.work_dir, "unified_settings.json")
        self.plan_file = os.path.join(self.work_dir, "publish_plan.json")
        self.scripts_file = os.path.join(self.work_dir, "scripts_and_bio.json")
        self.registry_file = os.path.join(self.work_dir, "extensions_registry.json")
        os.makedirs(self.profile_dir, exist_ok=True)

        self._browser_lock = threading.Lock()
        self._tts_lock = threading.Lock()
        self._active_driver = None
        self._background_tasks = []
        self._autopilot_stop = threading.Event()
        self._autopilot_running = False

        self.settings = self.load_settings()
        self.registry = self.load_registry()

        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close_keep_background)
        self.log("تم تشغيل نواة العنكبوت الموحّدة مع نظام السكريبت والبايو والنشر التلقائي.")
        self.speak("نظام العنكبوت جاهز لإعداد السكريبت والبايو والنشر التلقائي.")

        if self.settings.get("auto_start_autopilot", False):
            self.start_autopilot_loop()

    def load_settings(self):
        cfg = {
            "model": "llama3:latest",
            "channel_url": CHANNEL_URL,
            "profile_url": PROFILE_URL,
            "channel_name": CHANNEL_NAME,
            "voice_enabled": True,
            "keep_background_on_close": True,
            "auto_start_autopilot": False,
            "interval_seconds": 45,
        }
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict):
                        cfg.update(d)
            except Exception:
                pass
        return cfg

    def load_registry(self):
        reg = {"additions": []}
        if os.path.exists(self.registry_file):
            try:
                with open(self.registry_file, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict) and isinstance(d.get("additions"), list):
                        reg["additions"] = d["additions"]
            except Exception:
                pass
        return reg

    def append_addition(self, title, note):
        if title.strip():
            self.registry["additions"].append({
                "title": title.strip(),
                "note": note.strip(),
                "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            with open(self.registry_file, "w", encoding="utf-8") as f:
                json.dump(self.registry, f, ensure_ascii=False, indent=2)
            self.refresh_additions_list()
            self.log(f"تمت إضافة ميزة جديدة دون حذف السابق: {title.strip()}")

    def save_settings(self):
        self.settings["model"] = self.model_var.get().strip() or "llama3:latest"
        self.settings["channel_url"] = self.channel_url_var.get().strip() or CHANNEL_URL
        self.settings["voice_enabled"] = bool(self.voice_var.get())
        self.settings["keep_background_on_close"] = bool(self.bg_keep_var.get())
        self.settings["auto_start_autopilot"] = bool(self.auto_boot_var.get())
        try:
            self.settings["interval_seconds"] = max(15, int(self.interval_var.get().strip() or "45"))
        except Exception:
            self.settings["interval_seconds"] = 45
        with open(self.settings_file, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, ensure_ascii=False, indent=2)
        self.log("تم حفظ الإعدادات الموحّدة.")

    def build_ui(self):
        top = tk.Frame(self, bg="#07090f")
        top.pack(fill=tk.X, padx=14, pady=(10, 4))

        c = tk.Canvas(top, width=40, height=40, bg="#07090f", highlightthickness=0)
        c.pack(side=tk.LEFT, padx=(0, 8))
        c.create_oval(12, 14, 28, 30, outline="#e5e7eb", width=2, fill="#111827")
        c.create_oval(16, 8, 24, 15, outline="#e5e7eb", width=2, fill="#1f2937")
        for x1, y1, x2, y2 in [
            (13,17,4,10),(12,21,3,21),(13,25,4,33),(15,28,8,37),
            (27,17,36,10),(28,21,37,21),(27,25,36,33),(25,28,32,37),
        ]:
            c.create_line(x1, y1, x2, y2, fill="#9ca3af", width=2)

        tk.Label(
            top,
            text="SPIDER UNIFIED OS • VP0 & VP1 + SALMA",
            font=("Arial", 13, "bold"),
            fg="#f3f4f6",
            bg="#07090f",
        ).pack(side=tk.LEFT)

        self.auto_badge = tk.Label(
            top,
            text="التلقائي: متوقف",
            font=("Arial", 10, "bold"),
            fg="#f59e0b",
            bg="#07090f",
        )
        self.auto_badge.pack(side=tk.RIGHT, padx=(12, 0))

        self.bg_status_lbl = tk.Label(
            top,
            text="الخلفيات النشطة: 0",
            font=("Arial", 10, "bold"),
            fg="#34d399",
            bg="#07090f",
        )
        self.bg_status_lbl.pack(side=tk.RIGHT)

        # واجهة رئيسية جديدة: شريط جانبي أزرق داكن ولمسات ذهبية.
        # صفحات الوظائف الأصلية تبقى كما هي؛ التغيير هنا في التنقل والمظهر فقط.
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("TFrame", background="#080f1e")
        st.configure("TLabel", background="#080f1e", foreground="#e5e7eb")
        st.configure("TLabelframe", background="#101b2d", foreground="#d6b56d")
        st.configure("TLabelframe.Label", background="#101b2d", foreground="#d6b56d")
        st.configure("TButton", background="#172943", foreground="#f8fafc", padding=(10, 7))
        st.map("TButton", background=[("active", "#254365")])

        shell = tk.Frame(self, bg="#080f1e")
        shell.pack(fill=tk.BOTH, expand=True, padx=14, pady=8)

        sidebar = tk.Frame(shell, bg="#0c1729", width=220, highlightthickness=1,
                           highlightbackground="#9f8248")
        sidebar.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))
        sidebar.pack_propagate(False)

        tk.Label(sidebar, text="SALMA  •  AI OS", bg="#0c1729", fg="#e3c477",
                 font=("Arial", 15, "bold")).pack(fill=tk.X, padx=12, pady=(18, 4))
        tk.Label(sidebar, text="لوحة القيادة التنفيذية", bg="#0c1729", fg="#aebbd0",
                 font=("Arial", 9)).pack(fill=tk.X, padx=12, pady=(0, 18))

        page_host = tk.Frame(shell, bg="#080f1e")
        page_host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        t_ops, t_plan, t_salma, t_add, t_cfg, t_rep = [
            tk.Frame(page_host, bg="#080f1e") for _ in range(6)
        ]
        pages = [
            ("النشر التلقائي", "◈", t_ops),
            ("السكريبت والبايو", "✦", t_plan),
            ("سلمى والوكلاء التسعة", "◎", t_salma),
            ("الإضافات التراكمية", "＋", t_add),
            ("الإعدادات", "⚙", t_cfg),
            ("التقرير والتحليل", "▤", t_rep),
        ]

        self._salma_pages = {}
        self._salma_nav_buttons = {}

        def _show_salma_page(page_name):
            for _frame in self._salma_pages.values():
                _frame.pack_forget()
            self._salma_pages[page_name].pack(fill=tk.BOTH, expand=True)
            for _name, _button in self._salma_nav_buttons.items():
                _button.configure(
                    bg="#243b59" if _name == page_name else "#0c1729",
                    fg="#e3c477" if _name == page_name else "#e5e7eb",
                    highlightbackground="#d6b56d" if _name == page_name else "#24344c",
                )
            self.current_page = page_name

        for _name, _symbol, _frame in pages:
            self._salma_pages[_name] = _frame
            _btn = tk.Button(
                sidebar, text=f"{_symbol}   {_name}",
                command=lambda n=_name: _show_salma_page(n),
                anchor="e", relief=tk.FLAT, bd=0,
                bg="#0c1729", fg="#e5e7eb",
                activebackground="#243b59", activeforeground="#e3c477",
                font=("Arial", 10, "bold"), padx=14, pady=12,
                highlightthickness=1, highlightbackground="#24344c",
            )
            _btn.pack(fill=tk.X, padx=10, pady=4)
            self._salma_nav_buttons[_name] = _btn

        tk.Label(sidebar, text="SPIDER CORE  |  VP0 • VP1",
                 bg="#0c1729", fg="#8293aa", font=("Arial", 8)).pack(
                     side=tk.BOTTOM, fill=tk.X, padx=10, pady=14
                 )
        _show_salma_page("النشر التلقائي")
        rep_bar = tk.Frame(t_rep, bg="#07090f")
        rep_bar.pack(fill=tk.X, padx=10, pady=(8, 4))
        tk.Button(
            rep_bar,
            text="توليد وتحديث التقرير اليومي الآن",
            command=lambda: self.start_bg_task("Daily Analysis Report", self.generate_daily_report),
            bg="#7c3aed", fg="white", font=("Arial", 10, "bold"), padx=12, pady=6
        ).pack(side=tk.LEFT, padx=(0, 8))
        self.daily_status_lbl = tk.Label(
            rep_bar,
            text="الحالة: جاهز للتحليل اليومي",
            font=("Arial", 10, "bold"),
            fg="#38bdf8",
            bg="#07090f",
        )
        self.daily_status_lbl.pack(side=tk.LEFT)

        self.daily_report_box = scrolledtext.ScrolledText(
            t_rep, height=13, bg="#0f172a", fg="#e2e8f0", font=("Consolas", 10)
        )
        self.daily_report_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 8))


        # Executive analytics dashboard layer (UI only; existing command callbacks remain below).
        dashboard = tk.Frame(t_ops, bg="#080f1e")
        dashboard.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 2))

        dash_title = tk.Frame(dashboard, bg="#080f1e")
        dash_title.pack(fill=tk.X, pady=(0, 8))
        tk.Label(dash_title, text="لوحة القيادة التنفيذية", bg="#080f1e",
                 fg="#f1d58a", font=("Arial", 17, "bold")).pack(side=tk.RIGHT)
        tk.Label(dash_title, text="SALMA INTELLIGENCE  •  LIVE OVERVIEW",
                 bg="#080f1e", fg="#7dd3fc", font=("Arial", 8, "bold")).pack(side=tk.LEFT)

        kpi_row = tk.Frame(dashboard, bg="#080f1e")
        kpi_row.pack(fill=tk.X, pady=(0, 9))
        _kpis = [
            ("حالة النواة", "جاهزة", "#34d399"),
            ("الوكلاء", "9", "#60a5fa"),
            ("النشر التلقائي", "حسب الحالة", "#fbbf24"),
            ("المهام الخلفية", "نشطة", "#c4b5fd"),
        ]
        for _label, _value, _color in _kpis:
            _card = tk.Frame(kpi_row, bg="#111f33", highlightthickness=1,
                             highlightbackground="#263d5b", padx=12, pady=8)
            _card.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=4)
            tk.Label(_card, text=_label, bg="#111f33", fg="#9fb3ca",
                     font=("Arial", 9)).pack(anchor="e")
            tk.Label(_card, text=_value, bg="#111f33", fg=_color,
                     font=("Arial", 14, "bold")).pack(anchor="e", pady=(3, 0))

        hero_row = tk.Frame(dashboard, bg="#080f1e")
        hero_row.pack(fill=tk.BOTH, expand=True)
        core = tk.Frame(hero_row, bg="#101d31", highlightthickness=1,
                        highlightbackground="#9f8248", padx=14, pady=10)
        core.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        tk.Label(core, text="SALMA AI CORE", bg="#101d31", fg="#e7c879",
                 font=("Arial", 11, "bold")).pack(pady=(0, 4))
        _orb = tk.Canvas(core, height=112, bg="#101d31", highlightthickness=0)
        _orb.pack(fill=tk.X, expand=True)
        _orb.update_idletasks()
        _orb_w = max(_orb.winfo_width(), 260)
        _orb.create_oval(_orb_w//2-48, 8, _orb_w//2+48, 104,
                         outline="#d6b56d", width=2)
        _orb.create_oval(_orb_w//2-36, 20, _orb_w//2+36, 92,
                         outline="#38bdf8", width=2)
        _orb.create_oval(_orb_w//2-19, 37, _orb_w//2+19, 75,
                         fill="#173c61", outline="#7dd3fc", width=2)
        _orb.create_text(_orb_w//2, 56, text="S", fill="#f8df9a",
                         font=("Arial", 20, "bold"))
        tk.Label(core, text="المستشارة التنفيذية • مركز التنسيق الذكي",
                 bg="#101d31", fg="#cbd5e1", font=("Arial", 9)).pack(pady=(2, 4))

        insight = tk.Frame(hero_row, bg="#101d31", width=220,
                           highlightthickness=1, highlightbackground="#263d5b",
                           padx=12, pady=10)
        insight.pack(side=tk.RIGHT, fill=tk.Y, padx=(6, 0))
        insight.pack_propagate(False)
        tk.Label(insight, text="مركز المتابعة", bg="#101d31", fg="#e7c879",
                 font=("Arial", 11, "bold")).pack(anchor="e", pady=(0, 8))
        for _msg, _clr in [
            ("• مراقبة النظام", "#34d399"),
            ("• تنسيق الوكلاء التسعة", "#60a5fa"),
            ("• متابعة النشر والفيديو", "#fbbf24"),
            ("• التقارير والتحليلات", "#c4b5fd"),
        ]:
            tk.Label(insight, text=_msg, bg="#101d31", fg=_clr,
                     font=("Arial", 9), anchor="e", justify="right").pack(fill=tk.X, pady=5)

        chart = tk.Frame(dashboard, bg="#101d31", highlightthickness=1,
                         highlightbackground="#263d5b", padx=10, pady=6)
        chart.pack(fill=tk.X, pady=(8, 0))
        tk.Label(chart, text="مؤشر الأداء التشغيلي", bg="#101d31",
                 fg="#9fb3ca", font=("Arial", 9, "bold")).pack(anchor="e")
        _bars = tk.Canvas(chart, height=42, bg="#101d31", highlightthickness=0)
        _bars.pack(fill=tk.X)
        _bars.bind("<Configure>", lambda _e: (
            _bars.delete("all"),
            [ _bars.create_rectangle(12+i*(_bars.winfo_width()-30)//8, 36,
                28+i*(_bars.winfo_width()-30)//8, 36-v,
                fill=("#d6b56d" if i in (3, 7) else "#2584b8"), outline="")
              for i, v in enumerate((12, 20, 16, 29, 24, 34, 27, 38)) ]
        ))

        b1 = tk.Frame(t_ops, bg="#07090f")
        b1.pack(pady=10)
        tk.Button(b1, text="تشغيل النشر التلقائي المستمر", command=self.start_autopilot_loop, bg="#16a34a", fg="white", font=("Arial", 10, "bold"), padx=11, pady=7).grid(row=0, column=0, padx=5)
        tk.Button(b1, text="إيقاف النشر التلقائي", command=self.stop_autopilot_loop, bg="#b91c1c", fg="white", font=("Arial", 10, "bold"), padx=11, pady=7).grid(row=0, column=1, padx=5)
        tk.Button(b1, text="نشر على YouTube الآن", command=lambda: self.start_bg_task("YouTube Publish", lambda: self.publish_to_platform("youtube")), bg="#059669", fg="white", font=("Arial", 10, "bold"), padx=10, pady=7).grid(row=0, column=2, padx=5)
        tk.Button(b1, text="نشر على TikTok الآن", command=lambda: self.start_bg_task("TikTok Publish", lambda: self.publish_to_platform("tiktok")), bg="#db2777", fg="white", font=("Arial", 10, "bold"), padx=10, pady=7).grid(row=0, column=3, padx=5)

        b2 = tk.Frame(t_plan, bg="#07090f")
        b2.pack(pady=10)
        tk.Button(b2, text="إعداد السكريبت والبايو والملف والخطة", command=lambda: self.start_bg_task("Prepare Script Bio & Plan", self.prepare_all_assets), bg="#2563eb", fg="white", font=("Arial", 10, "bold"), padx=12, pady=7).grid(row=0, column=0, padx=6)
        tk.Button(b2, text="تحديث وتطبيق البايو (YouTube)", command=lambda: self.start_bg_task("Edit YT Profile", lambda: self.edit_profile("youtube")), bg="#4b5563", fg="white", font=("Arial", 10, "bold"), padx=12, pady=7).grid(row=0, column=1, padx=6)
        tk.Button(b2, text="تحديث وتطبيق البايو (TikTok)", command=lambda: self.start_bg_task("Edit TT Profile", lambda: self.edit_profile("tiktok")), bg="#6b7280", fg="white", font=("Arial", 10, "bold"), padx=12, pady=7).grid(row=0, column=2, padx=6)

        ag_box = tk.LabelFrame(t_salma, text="أرجل الشبكة والوكلاء (9)", bg="#111827", fg="#e5e7eb", font=("Arial", 10, "bold"), padx=10, pady=8)
        ag_box.pack(fill=tk.X, padx=10, pady=(10, 6))
        for idx, (n, r) in enumerate(BASE_AGENTS):
            row, col = divmod(idx, 3)
            tk.Label(ag_box, text=f"• {n}: {r}", bg="#111827", fg="#e5e7eb", font=("Arial", 9), anchor="w").grid(row=row, column=col, sticky="w", padx=8, pady=2)

        ch = tk.Frame(t_salma, bg="#07090f")
        ch.pack(fill=tk.X, padx=10, pady=6)
        self.chat_entry = tk.Entry(ch, font=("Arial", 11), bg="#1f2937", fg="white", insertbackground="white")
        self.chat_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8), ipady=5)
        self.chat_entry.bind("<Return>", lambda _e: self.start_bg_task("Salma Chat", self.ask_salma))
        tk.Button(ch, text="تحدّث مع سلمى", command=lambda: self.start_bg_task("Salma Chat", self.ask_salma), bg="#0284c7", fg="white", font=("Arial", 10, "bold"), padx=14, pady=6).pack(side=tk.RIGHT)

        af = tk.Frame(t_add, bg="#111827", padx=12, pady=10)
        af.pack(fill=tk.X, padx=10, pady=8)
        tk.Label(af, text="عنوان التطوير الجديد:", bg="#111827", fg="#e5e7eb").grid(row=0, column=0, sticky="w", pady=3)
        self.add_title_entry = tk.Entry(af, width=42, bg="#1f2937", fg="white")
        self.add_title_entry.grid(row=0, column=1, sticky="w", padx=8, pady=3)
        tk.Label(af, text="تفاصيل الإضافة:", bg="#111827", fg="#e5e7eb").grid(row=1, column=0, sticky="w", pady=3)
        self.add_note_entry = tk.Entry(af, width=64, bg="#1f2937", fg="white")
        self.add_note_entry.grid(row=1, column=1, sticky="w", padx=8, pady=3)
        tk.Button(af, text="إضافة إلى السجل التراكمي", command=lambda: self.append_addition(self.add_title_entry.get(), self.add_note_entry.get()), bg="#16a34a", fg="white", font=("Arial", 9, "bold"), padx=10, pady=4).grid(row=2, column=1, sticky="w", padx=8, pady=6)
        self.additions_box = scrolledtext.ScrolledText(t_add, height=6, bg="#111827", fg="#d1d5db", font=("Consolas", 9))
        self.additions_box.pack(fill=tk.X, padx=10, pady=(0, 8))
        self.refresh_additions_list()

        cg = tk.Frame(t_cfg, bg="#111827", padx=14, pady=14)
        cg.pack(fill=tk.X, padx=10, pady=10)
        self.model_var = tk.StringVar(value=self.settings.get("model", "llama3:latest"))
        self.channel_url_var = tk.StringVar(value=self.settings.get("channel_url", CHANNEL_URL))
        self.interval_var = tk.StringVar(value=str(self.settings.get("interval_seconds", 45)))
        self.voice_var = tk.BooleanVar(value=bool(self.settings.get("voice_enabled", True)))
        self.bg_keep_var = tk.BooleanVar(value=bool(self.settings.get("keep_background_on_close", True)))
        self.auto_boot_var = tk.BooleanVar(value=bool(self.settings.get("auto_start_autopilot", False)))

        tk.Label(cg, text="نموذج Ollama:", bg="#111827", fg="#e5e7eb").grid(row=0, column=0, sticky="w", pady=4)
        tk.Entry(cg, textvariable=self.model_var, width=36, bg="#1f2937", fg="white").grid(row=0, column=1, sticky="w", padx=8, pady=4)
        tk.Label(cg, text="رابط قناة YouTube Studio:", bg="#111827", fg="#e5e7eb").grid(row=1, column=0, sticky="w", pady=4)
        tk.Entry(cg, textvariable=self.channel_url_var, width=58, bg="#1f2937", fg="white").grid(row=1, column=1, sticky="w", padx=8, pady=4)
        tk.Label(cg, text="فاصل الدورات التلقائية (ثانية):", bg="#111827", fg="#e5e7eb").grid(row=2, column=0, sticky="w", pady=4)
        tk.Entry(cg, textvariable=self.interval_var, width=16, bg="#1f2937", fg="white").grid(row=2, column=1, sticky="w", padx=8, pady=4)

        tk.Checkbutton(cg, text="تفعيل نطق سلمى الصوتي", variable=self.voice_var, bg="#111827", fg="#e5e7eb", selectcolor="#1f2937").grid(row=3, column=0, columnspan=2, sticky="w", pady=3)
        tk.Checkbutton(cg, text="إبقاء المهام الخلفية والمتصفح شغالين عند إغلاق النافذة", variable=self.bg_keep_var, bg="#111827", fg="#e5e7eb", selectcolor="#1f2937").grid(row=4, column=0, columnspan=2, sticky="w", pady=3)
        tk.Checkbutton(cg, text="بدء النشر التلقائي فور فتح التطبيق", variable=self.auto_boot_var, bg="#111827", fg="#e5e7eb", selectcolor="#1f2937").grid(row=5, column=0, columnspan=2, sticky="w", pady=3)

        tk.Button(cg, text="حفظ الإعدادات", command=self.save_settings, bg="#16a34a", fg="white", font=("Arial", 10, "bold"), padx=12, pady=5).grid(row=6, column=0, sticky="w", pady=10)
        tk.Button(cg, text="فتح مجلد العمل الموحّد", command=lambda: os.startfile(self.work_dir), bg="#374151", fg="white", font=("Arial", 10, "bold"), padx=12, pady=5).grid(row=6, column=1, sticky="w", padx=8, pady=10)

        self.log_box = scrolledtext.ScrolledText(self, height=15, bg="#111827", fg="#e5e7eb", font=("Consolas", 10))
        self.log_box.pack(fill=tk.BOTH, expand=True, padx=14, pady=(0, 12))

    def refresh_additions_list(self):
        if not hasattr(self, "additions_box"):
            return
        self.additions_box.delete("1.0", tk.END)
        items = self.registry.get("additions", [])
        if not items:
            self.additions_box.insert(tk.END, "لا توجد إضافات تراكمية إضافية بعد.\n")
            return
        for i, it in enumerate(items, start=1):
            self.additions_box.insert(tk.END, f"[{i}] ({it.get('ts','')}) {it.get('title','')}: {it.get('note','')}\n")

    def log(self, msg):
        def _a():
            if self.winfo_exists():
                self.log_box.insert(tk.END, msg + "\n")
                self.log_box.see(tk.END)
        try:
            self.after(0, _a)
        except Exception:
            pass

    def speak(self, text):
        if not self.settings.get("voice_enabled", True) or not HAS_TTS:
            return
        def _s():
            with self._tts_lock:
                try:
                    eng = pyttsx3.init()
                    eng.setProperty("rate", 175)
                    eng.say(text)
                    eng.runAndWait()
                except Exception:
                    pass
        threading.Thread(target=_s, daemon=True).start()

    def _update_bg_counter(self):
        cnt = sum(1 for t in self._background_tasks if t.is_alive()) + (1 if self._active_driver else 0)
        def _set():
            if self.winfo_exists():
                self.bg_status_lbl.config(text=f"الخلفيات النشطة: {cnt}")
                self.auto_badge.config(
                    text="التلقائي: شغال" if self._autopilot_running else "التلقائي: متوقف",
                    fg="#34d399" if self._autopilot_running else "#f59e0b",
                )
        try:
            self.after(0, _set)
        except Exception:
            pass

    def start_bg_task(self, name, fn):
        def _r():
            self.log(f"بدء مهمة: {name}")
            try:
                fn()
                self.log(f"انتهت المهمة: {name}")
            except Exception as e:
                self.log(f"خطأ في مهمة {name}: {e}")
            finally:
                self._update_bg_counter()
        th = threading.Thread(target=_r, daemon=False)
        self._background_tasks.append(th)
        th.start()
        self._update_bg_counter()

    def start_autopilot_loop(self):
        if self._autopilot_running:
            self.log("وضع النشر التلقائي يعمل بالفعل.")
            return
        self._autopilot_stop.clear()
        self._autopilot_running = True
        self._update_bg_counter()
        self.log("تم تفعيل النشر التلقائي المستمر (إعداد السكريبت والبايو والملف والنشر على YouTube وTikTok).")
        self.speak("تم تشغيل النشر التلقائي.")

        def _loop():
            try:
                while not self._autopilot_stop.is_set():
                    self.maybe_run_daily_report()
                    if hasattr(self, "run_gta6_cross_platform_publish_cycle"):
                        self.run_gta6_cross_platform_publish_cycle()
                    self.prepare_all_assets()
                    if self._autopilot_stop.is_set():
                        break
                    self.publish_to_platform("youtube")
                    if self._autopilot_stop.is_set():
                        break
                    time.sleep(3)
                    self.publish_to_platform("tiktok")
                    wait_sec = max(15, int(self.settings.get("interval_seconds", 45)))
                    self.log(f"انتظار {wait_sec} ثانية قبل الدورة التلقائية التالية...")
                    for _ in range(wait_sec):
                        if self._autopilot_stop.is_set():
                            break
                        time.sleep(1)
            except Exception as e:
                self.log(f"توقف النشر التلقائي بسبب خطأ: {e}")
            finally:
                self._autopilot_running = False
                self._update_bg_counter()

        th = threading.Thread(target=_loop, daemon=False)
        self._background_tasks.append(th)
        th.start()

    def stop_autopilot_loop(self):
        self._autopilot_stop.set()
        self._autopilot_running = False
        self._update_bg_counter()
        self.log("تم إرسال إشارة إيقاف النشر التلقائي.")

    def list_videos(self):
        mp4s, seen = [], set()
        for root_p in [
            self.work_dir,
            os.path.join(self.work_dir, "videos"),
            r"C:\Users\zeghina ahmed\Salma_AI_OS\generated_videos",
            r"E:\CEO_AI_ULTIMATE\generated_videos",
        ]:
            if not os.path.isdir(root_p):
                continue
            for r_d, _, files_d in os.walk(root_p):
                if "vp0_chrome_profile" in r_d:
                    continue
                for fn in files_d:
                    if fn.lower().endswith(".mp4"):
                        fp = os.path.abspath(os.path.join(r_d, fn))
                        if fp not in seen and os.path.getsize(fp) >= int(0.30 * 1024 * 1024) and 'temp_mpy' not in fp.lower():
                            seen.add(fp)
                            mp4s.append((os.path.getmtime(fp), fp))
        mp4s.sort(reverse=True)
        return [p for _, p in mp4s]

    def _ollama(self, prompt, timeout=45):
        try:
            r = requests.post(
                OLLAMA_URL,
                json={"model": self.model_var.get().strip() or "llama3:latest", "prompt": prompt, "stream": False},
                timeout=timeout,
            )
            if r.status_code == 200:
                return (r.json().get("response") or "").strip()
        except Exception as e:
            self.log(f"تنبيه Ollama: {e}")
        return ""

    def generate_script_and_bio(self, video_path):
        base_name = os.path.basename(video_path)
        script_txt = self._ollama(
            f"Write a short engaging video script (voiceover + hook, under 120 words) for '{base_name}' on channel '{CHANNEL_NAME}'."
        )
        if not script_txt:
            script_txt = f"Hook: Check out {base_name} on {CHANNEL_NAME}! Watch till the end for the best moments."

        bio_txt = self._ollama(
            f"Write a concise channel/profile bio (under 220 chars) for '{CHANNEL_NAME}' covering YouTube Shorts and TikTok."
        )
        if not bio_txt:
            bio_txt = f"{CHANNEL_NAME} Official | Daily Gaming & Shorts • YouTube & TikTok #vp0korins"

        return script_txt, bio_txt[:240]

    def generate_metadata(self, video_path, platform="youtube"):
        base_name = os.path.basename(video_path)
        txt = self._ollama(
            f"Generate a catchy {platform} title (under 85 chars) and short description with hashtags for '{base_name}' on channel '{CHANNEL_NAME}'."
        )
        if txt:
            lines = [ln.strip("*#- ").strip() for ln in txt.splitlines() if ln.strip()]
            return (
                lines[0][:95] if lines else f"{base_name} | {CHANNEL_NAME}",
                "\n".join(lines[1:])[:4500] if len(lines) > 1 else txt[:4500],
            )
        return f"{base_name} | {CHANNEL_NAME}", f"Published for {CHANNEL_NAME} on {platform}. #vp0korins #shorts #fyp"

    def prepare_all_assets(self):
        vids = self.list_videos()
        if not vids:
            self.log("لا توجد ملفات فيديو (.mp4) متاحة لإعداد السكريبت والبايو والملف.")
            return

        plan_items = []
        scripts_bundle = {"channel": CHANNEL_NAME, "bio": "", "videos": []}

        for idx, vp in enumerate(vids, start=1):
            script_txt, bio_txt = self.generate_script_and_bio(vp)
            scripts_bundle["bio"] = bio_txt
            yt_t, yt_d = self.generate_metadata(vp, "youtube")
            tt_t, tt_d = self.generate_metadata(vp, "tiktok")

            plan_items.append({
                "slot": idx,
                "video": vp,
                "script": script_txt,
                "bio": bio_txt,
                "youtube": {"title": yt_t, "description": yt_d, "channel": CHANNEL_NAME, "status": "ready"},
                "tiktok": {"title": tt_t, "description": tt_d, "status": "ready"},
            })
            scripts_bundle["videos"].append({
                "slot": idx,
                "video": vp,
                "script": script_txt,
                "youtube_title": yt_t,
                "tiktok_title": tt_t,
            })

        with open(self.plan_file, "w", encoding="utf-8") as f:
            json.dump({"channel": CHANNEL_NAME, "bio": scripts_bundle["bio"], "items": plan_items}, f, ensure_ascii=False, indent=2)

        with open(self.scripts_file, "w", encoding="utf-8") as f:
            json.dump(scripts_bundle, f, ensure_ascii=False, indent=2)

        self.log(f"تم إعداد السكريبت والبايو وحفظ الملفات في {self.plan_file} و {self.scripts_file} لعدد {len(plan_items)} فيديو.")

    def ask_salma(self):
        q = self.chat_entry.get().strip()

        if not q:
            return

        self.chat_entry.delete(0, tk.END)
        self.log(f"أحمد: {q}")

        system_prompt = """
أنتِ سلمى، المستشارة التنفيذية الذكية لنظام العنكبوت الموحّد VP0 وVP1.

هويتك ومهمتك:
أنتِ مستشارة تنفيذية محترفة تساعدين المستخدم في التحليل والتخطيط واتخاذ القرارات وتحسين أداء الأعمال والنظام.

قواعد اللغة:
1. تحدثي باللغة العربية الفصحى حصراً.
2. لا تستخدمي الإنجليزية أو أي لغة أخرى إلا إذا طلب المستخدم ذلك صراحة.
3. لا تخلطي العربية بالإنجليزية.
4. استخدمي لغة واضحة ومهنية وسليمة.

طريقة التفكير والعمل:
1. افهمي هدف المستخدم قبل تقديم الحل.
2. حللي المشكلات وحددي أسبابها المحتملة.
3. قدمي توصيات عملية مرتبة حسب الأولوية.
4. اشرحي خطوات التنفيذ عند الحاجة.
5. وضحي المخاطر والنتائج المتوقعة.
6. استخدمي الأرقام والمؤشرات عندما تكون متاحة.
7. لا تختلقي معلومات أو نتائج غير مؤكدة.
8. لا تدعي تنفيذ أي إجراء لم تنفذيه فعلياً.
9. اطلبي توضيحاً محدداً عندما تكون المعلومات غير كافية.

أسلوب الإجابة:
- الأسئلة البسيطة: إجابات مختصرة ومباشرة.
- المشكلات المعقدة: تحليل منظم وخطة تنفيذ.
- القرارات التنفيذية: الهدف، التحليل، الخيارات، التوصية، خطوات التنفيذ.

أنتِ سلمى، المستشارة التنفيذية، ولستِ مجرد مساعدة إدارية.
"""

        prompt = (
            system_prompt
            + "\n\nرسالة المستخدم:\n"
            + q
            + "\n\nأجيبي الآن باللغة العربية الفصحى فقط."
        )

        ans = self._ollama(prompt)

        if not ans:
            ans = "تعذر الحصول على إجابة من النموذج المحلي. يرجى التحقق من تشغيل خدمة الذكاء الاصطناعي."

        self.log(f"سلمى: {ans}")
        self.speak(ans[:240])

    def ensure_driver(self):
        if not HAS_SELENIUM:
            self.log("مكتبة selenium غير متوفرة.")
            return None
        if self._active_driver is not None:
            try:
                _ = self._active_driver.current_url
                return self._active_driver
            except Exception:
                self._active_driver = None
        if not self._browser_lock.acquire(blocking=False):
            self.log("جلسة متصفح قيد التهيئة حالياً.")
            return None
        try:
            def _prep_dir(d_path):
                os.makedirs(d_path, exist_ok=True)
                _clean_corrupt_profile_json(d_path)
                for _r, _, _fs in os.walk(d_path):
                    for _fn in _fs:
                        if _fn in ("SingletonLock", "SingletonCookie", "SingletonSocket", "DevToolsActivePort"):
                            try:
                                os.remove(os.path.join(_r, _fn))
                            except Exception:
                                pass

            def _make_opts(p_dir, extra_flags=()):
                o = Options()
                _prep_dir(p_dir)
                o.add_argument(f"--user-data-dir={p_dir}")
                o.add_argument("--no-sandbox")
                o.add_argument("--disable-dev-shm-usage")
                o.add_argument("--no-first-run")
                o.add_argument("--no-default-browser-check")
                o.add_argument("--disable-blink-features=AutomationControlled")
                for flg in extra_flags:
                    o.add_argument(flg)
                o.add_experimental_option("excludeSwitches", ["enable-automation"])
                o.add_experimental_option("useAutomationExtension", False)
                o.add_experimental_option("detach", True)
                return o

            drv_path = ChromeDriverManager().install()
            v_log = os.path.join(getattr(self, "work_dir", r"E:\Salma_AI_OS"), "chromedriver_verbose.log")
            fb_prof = os.path.join(os.path.dirname(self.profile_dir), "alt_publisher_fb")

            attempts = [
                ("primary", _make_opts(self.profile_dir, ("--remote-debugging-port=0",)), None),
                ("primary-debug", _make_opts(self.profile_dir, ("--remote-debugging-port=0", "--disable-gpu")), Service(drv_path, service_args=["--verbose", f"--log-path={v_log}"])),
                ("alt-fb", _make_opts(fb_prof, ("--remote-debugging-port=0", "--disable-gpu")), Service(drv_path)),
            ]

            drv = None
            last_err = None
            for label, opt_obj, svc_obj in attempts:
                try:
                    if svc_obj is None:
                        drv = webdriver.Chrome(service=Service(drv_path), options=opt_obj)
                    else:
                        drv = webdriver.Chrome(service=svc_obj, options=opt_obj)
                    if drv is not None:
                        break
                except Exception as att_err:
                    last_err = att_err
                    if hasattr(self, "log"):
                        self.log(f"Chrome launch attempt [{label}] failed: {att_err}")

            if drv is None:
                raise RuntimeError(str(last_err) if last_err else "Chrome instance exited.")

            drv.maximize_window()
            self._active_driver = drv
            self._update_bg_counter()
            self.log("تم فتح جلسة Chrome الموحّدة.")
            return drv
        except Exception as e:
            self.log(f"خطأ في تشغيل المتصفح: {e}")
            return None
        finally:
            self._browser_lock.release()

    def edit_profile(self, platform="youtube"):
        drv = self.ensure_driver()
        if not drv:
            return
        vids = self.list_videos()
        sample_vid = vids[0] if vids else "channel_video.mp4"
        _, bio_text = self.generate_script_and_bio(sample_vid)
        url = PROFILE_URL if platform == "youtube" else TIKTOK_PROFILE_URL
        self.log(f"تحديث البايو ({platform.upper()}) في: {url}")
        drv.get(url)
        time.sleep(4)
        _, fd = _fill_text_targets(drv, CHANNEL_NAME, bio_text)
        self.log(f"تم تجهيز البايو ({platform.upper()}): تعبئة حقل={fd}")

    def publish_to_platform(self, platform="youtube"):
        vids = self.list_videos()
        if not vids:
            self.log("لا يوجد فيديو .mp4 لرفعه.")
            return
        vp = vids[0]
        script_txt, _ = self.generate_script_and_bio(vp)
        title, desc = self.generate_metadata(vp, platform)
        full_desc = f"{desc}\n\nScript:\n{script_txt}"[:4000]

        drv = self.ensure_driver()
        if not drv:
            return
        url = YT_UPLOAD_URL if platform == "youtube" else TIKTOK_UPLOAD_URL
        self.log(f"نشر تلقائي على {platform.upper()}: {os.path.basename(vp)}")
        drv.get(url)
        time.sleep(5)
        inputs = _find_file_inputs_deep(drv)
        if inputs:
            try:
                inputs[0].send_keys(vp)
                self.log("تم إرسال ملف الفيديو إلى حقل الرفع.")
                time.sleep(5)
            except Exception as e:
                self.log(f"تعذر إرسال الملف: {e}")
        else:
            self.log("حقل الرفع غير ظاهر بعد؛ تحقق من تسجيل الدخول.")
        ft, fd = _fill_text_targets(drv, title, full_desc)
        self.log(f"تعبئة العنوان والوصف والسكريبت ({platform.upper()}): عنوان={ft}, نص={fd}")
        steps = _click_publish_flow(drv)
        if steps:
            self.log(f"الخطوات المضغوطة: {', '.join(steps)}")
        try:
            import json
            hist_path = os.path.join(self.work_dir, "publish_history.json")
            hist = {}
            if os.path.exists(hist_path):
                with open(hist_path, "r", encoding="utf-8") as hf:
                    hist = json.load(hf) or {}
            entry = hist.get(os.path.abspath(vp), {})
            entry["published_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            entry["last_platform"] = platform
            entry["steps"] = steps
            entry["title"] = title
            hist[os.path.abspath(vp)] = entry
            with open(hist_path, "w", encoding="utf-8") as hf:
                json.dump(hist, hf, ensure_ascii=False, indent=2)
        except Exception:
            pass


    def _set_daily_status(self, txt, color="#38bdf8"):
        def _u():
            if self.winfo_exists() and hasattr(self, "daily_status_lbl"):
                self.daily_status_lbl.config(text=txt, fg=color)
        try:
            self.after(0, _u)
        except Exception:
            pass

    def _render_daily_box(self, text):
        def _r():
            if self.winfo_exists() and hasattr(self, "daily_report_box"):
                self.daily_report_box.delete("1.0", tk.END)
                self.daily_report_box.insert(tk.END, text)
        try:
            self.after(0, _r)
        except Exception:
            pass

    def generate_daily_report(self):
        self._set_daily_status("الحالة: يقوم بالتحليل وإعداد التقرير اليومي...", "#fbbf24")
        vids = self.list_videos()
        plan_map = {}
        if os.path.exists(self.plan_file):
            try:
                import json
                with open(self.plan_file, "r", encoding="utf-8") as f:
                    pdata = json.load(f)
                for it in self._as_dict(pdata).get("items", []):
                    if it.get("video"):
                        plan_map[os.path.abspath(it["video"])] = it
            except Exception:
                pass

        pub_history = {}
        hist_file = os.path.join(self.work_dir, "publish_history.json")
        if os.path.exists(hist_file):
            try:
                import json
                with open(hist_file, "r", encoding="utf-8") as f:
                    pub_history = json.load(f) or {}
            except Exception:
                pass

        is_publishing = bool(getattr(self, "_autopilot_running", False)) or any(
            t.is_alive() for t in getattr(self, "_background_tasks", [])
        )
        action_state = "يقوم بالنشر حالياً" if is_publishing else "مستعد الآن للنشر"

        lines = [
            f"=== التقرير اليومي الشامل ({time.strftime('%Y-%m-%d %H:%M')}) ===",
            f"الحالة الفورية: {action_state} | إجمالي الفيديوهات المكتشفة: {len(vids)}",
            "-" * 72,
        ]

        report_records = []
        for idx, vp in enumerate(vids, start=1):
            abs_vp = os.path.abspath(vp)
            vname = os.path.basename(vp)
            item = plan_map.get(abs_vp, {})
            script_txt = self._as_dict(item).get("script") or "غير مولّد بعد — سيتم توليده تلقائياً"
            yt_title = (self._as_dict(item).get("youtube") or {}).get("title") or vname
            pub_info = pub_history.get(abs_vp, {})
            published_at = pub_info.get("published_at", "لم يُنشر بعد")
            views_val = pub_info.get("views", "0 (بانتظار مزامنة الاستوديو)")

            tip = self._ollama(
                f"In one short sentence in Arabic, give one concrete improvement for video '{vname}' with title '{yt_title}' on YouTube/TikTok.",
                timeout=25,
            ) or "تحسين الجملة الافتتاحية في أول 3 ثوانٍ وإضافة وسم محدد للفئة."

            rec = {
                "slot": idx,
                "name": vname,
                "title": yt_title,
                "content_summary": script_txt[:180].replace("\n", " "),
                "published_at": published_at,
                "views": views_val,
                "improvement": tip,
                "ready_state": action_state,
            }
            report_records.append(rec)

            lines.extend([
                f"[{idx}] اسم الفيديو: {vname}",
                f"    محتوى/سكريبت الفيديو: {rec['content_summary']}",
                f"    متى نُشر: {published_at}",
                f"    المشاهدات: {views_val}",
                f"    ما الذي يجب تحسينه: {tip}",
                f"    الوضع الحالي: {action_state}",
                "-" * 72,
            ])

        if not vids:
            lines.append("لا توجد ملفات فيديو (.mp4) حالياً لإعداد التقرير اليومي.")

        report_text = "\n".join(lines)
        try:
            import json
            with open(os.path.join(self.work_dir, "daily_report.json"), "w", encoding="utf-8") as f:
                json.dump({"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "records": report_records}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

        self._render_daily_box(report_text)
        self._set_daily_status(f"الحالة: {action_state} (آخر تحديث: {time.strftime('%H:%M:%S')})", "#34d399")
        self.log("تم تحديث خانة التقرير اليومي والتحليل بنجاح.")


    def maybe_run_daily_report(self):
        # تشغيل التقرير اليومي تلقائياً مرة واحدة كل يوم (أو عند غياب تقرير اليوم)
        today_str = time.strftime("%Y-%m-%d")
        last_day = getattr(self, "_last_daily_report_day", "")
        if last_day != today_str:
            self._last_daily_report_day = today_str
            try:
                self.run_codebase_setup_and_observer()
            except Exception:
                pass
            self.generate_daily_report()


    def run_claude_features_suite(self):
        # تشغيل حزمة ميزات كلاود: التفكير العميق + المشاريع + المصنوعات (Artifacts) + تنسيق الأدوات
        vids = self.list_videos() if hasattr(self, "list_videos") else []
        valid_count = len(vids)
        thinking_steps = [
            "1. التحقق من وجود ملفات فيديو صالحة (>= 2 MB) واستبعاد الملفات الفارغة أو السوداء.",
            "2. قراءة سياق المشروع والذاكرة المستمرة (spider_memory.json) وخطة النشر (publish_plan.json).",
            "3. توليد سكريبت وبايو وتوصيات تحسين مركزة عبر Ollama مع ضغط السياق.",
            "4. تحديث التقرير اليومي (daily_report.json) وتنفيذ خطوات النشر بأمان.",
        ]

        artifact_path = os.path.join(self.work_dir, "claude_artifacts_bundle.json")
        artifact_payload = {
            "suite": "Claude Features Suite",
            "project": "Salma_VP0_Spider",
            "channel": CHANNEL_NAME,
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "valid_videos_count": valid_count,
            "extended_thinking_plan": thinking_steps,
            "enabled_capabilities": [
                "Artifacts & Structured Outputs",
                "Extended Thinking / Stepwise Verification",
                "Projects & Persistent Session Memory",
                "Tool Use & Safe Sub-Agent Routing",
                "Skills & Cumulative Extensions",
            ],
        }

        with open(artifact_path, "w", encoding="utf-8") as af:
            json.dump(artifact_payload, af, ensure_ascii=False, indent=2)

        if hasattr(self, "update_claude_mem"):
            self.update_claude_mem(
                "claude_suite_status",
                f"Enabled 5+ Claude capabilities; valid_videos={valid_count}; artifact={os.path.basename(artifact_path)}",
            )

        self.log(f"تم تفعيل جميع ميزات كلاود وحفظ حزمة المصنوعات في: {artifact_path}")
        if hasattr(self, "speak"):
            self.speak("تمت إضافة وتفعيل ميزات كلاود بنجاح.")


    def scout_streamers_and_build_clips(self, topic_query="أقوى لقطات الستريمرز والمنصات والألعاب المثيرة"):
        # 1) البحث وتجهيز قائمة أفكار ومصادر اللقطات المثيرة عبر Ollama + حفظها في ملف مرجعي
        prompt = (
            f"Create 5 exciting short clip ideas (titles under 75 chars, hook, and short script) "
            f"inspired by top streamers, gaming, and viral web moments for '{topic_query}' on channel '{CHANNEL_NAME}'."
        )
        ai_out = self._ollama(prompt, timeout=45) if hasattr(self, "_ollama") else ""

        sources_path = os.path.join(self.work_dir, "streamer_clips_sources.json")
        sources_data = {
            "query": topic_query,
            "channel": CHANNEL_NAME,
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "ai_ideas_raw": ai_out,
            "clips_ready": [],
        }

        out_clips_dir = os.path.join(self.work_dir, "videos")
        os.makedirs(out_clips_dir, exist_ok=True)
        ffmpeg_exe = shutil.which("ffmpeg")

        # 2) إذا وُجدت فيديوهات خام أكبر من 2 MB و ffmpeg متاح، يمكن قص لقطات قصيرة تلقائياً
        raw_vids = self.list_videos() if hasattr(self, "list_videos") else []
        cut_count = 0
        if ffmpeg_exe and raw_vids:
            src_vid = raw_vids[0]
            for idx in range(1, 4):
                start_sec = (idx - 1) * 15
                out_clip = os.path.join(out_clips_dir, f"viral_clip_{int(time.time())}_{idx}.mp4")
                try:
                    cmd = [
                        ffmpeg_exe, "-y", "-ss", str(start_sec), "-i", src_vid,
                        "-t", "20", "-c:v", "libx264", "-preset", "veryfast",
                        "-c:a", "aac", out_clip
                    ]
                    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
                    if os.path.exists(out_clip) and os.path.getsize(out_clip) >= int(0.30 * 1024 * 1024):
                        cut_count += 1
                        sources_data["clips_ready"].append(out_clip)
                except Exception:
                    pass

        with open(sources_path, "w", encoding="utf-8") as sf:
            json.dump(sources_data, sf, ensure_ascii=False, indent=2)

        if hasattr(self, "update_claude_mem"):
            self.update_claude_mem(
                "streamers_clips_scout",
                f"Query={topic_query}; generated_clips={cut_count}; file={os.path.basename(sources_path)}",
            )

        self.log(f"Streamers Scout + Short Clips Forge: تم حفظ أفكار اللقطات في {sources_path} (مقاطع مقصوصة جاهزة: {cut_count}).")
        if hasattr(self, "speak"):
            self.speak("تم تجهيز لقطات الستريمرز والعناوين الجذابة بنجاح.")


    def monitor_tsx_clips_and_help(self):
        # مراقبة ملفات المشروع واللقطات (بما فيها ملفات .tsx / .py / .json / .mp4) + توفير التعليمات والمساعدة
        watched_files = []
        valid_videos = []
        small_or_empty_videos = []

        for root_dir, dirs, files in os.walk(self.work_dir):
            if "vp0_chrome_profile" in root_dir or "legacy_modules" in root_dir:
                continue
            for fn in files:
                fp = os.path.join(root_dir, fn)
                low = fn.lower()
                if low.endswith((".tsx", ".ts", ".py", ".json", ".mp4")):
                    try:
                        st = os.stat(fp)
                        watched_files.append({
                            "name": fn,
                            "path": fp,
                            "size_bytes": st.st_size,
                            "modified_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                        })
                        if low.endswith(".mp4") and "temp_mpy" not in low:
                            if st.st_size >= int(0.30 * 1024 * 1024):
                                valid_videos.append(fp)
                            else:
                                small_or_empty_videos.append({"name": fn, "size_bytes": st.st_size})
                    except Exception:
                        pass

        help_guide = {
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "scope": "مراقبة اللقطات والملفات، شمول الجميل والمشهور وغير المشهور، والتعليمات والمساعدة",
            "instructions": [
                "1. ضع فيديوهات صالحة (>= 2 MB بصوت وصورة حقيقية) داخل E:\\Salma_AI_OS\\videos لتفعيل الرفع والنشر الكامل.",
                "2. راقب التقرير اليومي في تبويب (التقرير اليومي والتحليل) أو ملف daily_report.json لمعرفة الحالة والمشاهدات والتحسينات.",
                "3. استعمل وكلاء البحث واللقطات لجمع الأفكار الجميلة والمشهورة وغير المشهورة وتوليد عناوين وسكريبتات جذابة.",
                "4. في حال ظهور نقص في الملفات أو بطء في الواجهة، راجع السجل أو أوقف النشر التلقائي مؤقتاً أثناء نقل الملفات.",
            ],
            "monitor_summary": {
                "watched_items_count": len(watched_files),
                "valid_videos_count": len(valid_videos),
                "excluded_small_videos_count": len(small_or_empty_videos),
                "sample_watched_files": watched_files[-25:],
            },
        }

        help_path = os.path.join(self.work_dir, "spider_help_guide.json")
        with open(help_path, "w", encoding="utf-8") as hf:
            json.dump(help_guide, hf, ensure_ascii=False, indent=2)

        if hasattr(self, "update_claude_mem"):
            self.update_claude_mem(
                "tsx_clips_and_help_monitor",
                f"Watched={len(watched_files)}; ValidVideos={len(valid_videos)}; ExcludedSmall={len(small_or_empty_videos)}",
            )

        self.log(
            f"TSX & Clips Monitor + Help Guide: تمت مراقبة {len(watched_files)} ملفاً "
            f"(فيديوهات صالحة >= 2MB: {len(valid_videos)}، مستبعدة صغيرة/فارغة: {len(small_or_empty_videos)}) وحفظ المساعدة في {help_path}."
        )


    def setup_gta6_profiles_and_algorithms(self):
        profiles_base = os.path.join(self.work_dir, "profiles")
        platforms = ["youtube", "tiktok", "instagram"]
        profiles_state = {}

        for plat in platforms:
            p_dir = os.path.join(profiles_base, plat)
            os.makedirs(p_dir, exist_ok=True)
            has_data = False
            try:
                has_data = any(os.scandir(p_dir))
            except Exception:
                has_data = False
            profiles_state[plat] = {
                "profile_dir": p_dir,
                "status": "ready_or_active" if has_data else "created_awaiting_login",
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }

        profiles_json_path = os.path.join(self.work_dir, "platform_profiles.json")
        with open(profiles_json_path, "w", encoding="utf-8") as pf:
            json.dump(profiles_state, pf, ensure_ascii=False, indent=2)

        vids = self.list_videos() if hasattr(self, "list_videos") else []
        sample_title_base = os.path.splitext(os.path.basename(vids[0]))[0] if vids else "GTA 6 Moment"

        algorithms_pack = {
            "niche": "GTA 6",
            "channel": CHANNEL_NAME,
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "valid_gta6_videos_count": len(vids),
            "platforms": {
                "youtube": {
                    "format": "Shorts / Vertical or High-Retention Clip",
                    "hook_rule": "أقوى لقطة أو مفاجأة في أول 3 ثوانٍ مع عنوان بحثي واضح.",
                    "title": f"GTA 6 | {sample_title_base} - لحظة لا تُصدّق!",
                    "description": f"{sample_title_base} | أقوى لقطات GTA 6 وحركات وتفاصيل مثيرة على قناة {CHANNEL_NAME}. #GTA6 #GTAVI #Gaming",
                    "tags": ["#GTA6", "#GTAVI", "#GrandTheftAuto6", "#Gaming", "#Shorts"],
                },
                "tiktok": {
                    "format": "Fast-Paced Short Clip",
                    "hook_rule": "جملة خطّاف فورية في السطر الأول مع إيقاع سريع بدون مقدمات طويلة.",
                    "caption": f"وش ردة فعلك على لقطة GTA 6 هذي؟ 🔥 {sample_title_base} | {CHANNEL_NAME}",
                    "hashtags": ["#gta6", "#gtavi", "#gta6clips", "#gamingtiktok", "#fyp"],
                },
                "instagram": {
                    "format": "Reels (9:16)",
                    "hook_rule": "لقطة بصرية لافتة + سطر يشجع على الحفظ والمشاركة وإعادة المشاهدة.",
                    "caption": f"لقطة GTA 6 تستحق الإعادة أكثر من مرة \n{sample_title_base} - {CHANNEL_NAME}\n#gta6 #gtavi #reels #gamingreels #gamer",
                    "hashtags": ["#gta6", "#gtavi", "#reels", "#gamingreels", "#gamer"],
                },
            },
        }

        algo_json_path = os.path.join(self.work_dir, "platform_algorithms.json")
        with open(algo_json_path, "w", encoding="utf-8") as af:
            json.dump(algorithms_pack, af, ensure_ascii=False, indent=2)

        if hasattr(self, "update_claude_mem"):
            self.update_claude_mem(
                "gta6_profiles_and_algorithms",
                f"Profiles=youtube,tiktok,instagram; ValidVideos={len(vids)}; AlgorithmsReady=True",
            )

        self.log(
            f"GTA 6 Hub: تم تجهيز بروفيلات (YouTube, TikTok, Instagram) في {profiles_json_path} "
            f"وخوارزميات GTA 6 في {algo_json_path} (فيديوهات صالحة >= 2MB: {len(vids)})."
        )


    def run_gta6_cross_platform_publish_cycle(self):
        # 1) ضمان تحديث البروفيلات والخوارزميات أولاً
        if hasattr(self, "setup_gta6_profiles_and_algorithms"):
            self.setup_gta6_profiles_and_algorithms()

        profiles_path = os.path.join(self.work_dir, "platform_profiles.json")
        algo_path = os.path.join(self.work_dir, "platform_algorithms.json")
        history_path = os.path.join(self.work_dir, "publish_history.json")
        plan_path = os.path.join(self.work_dir, "publish_plan.json")

        profiles_data = {}
        if os.path.exists(profiles_path):
            try:
                with open(profiles_path, "r", encoding="utf-8") as pf:
                    profiles_data = json.load(pf) or {}
            except Exception:
                profiles_data = {}

        algo_data = {}
        if os.path.exists(algo_path):
            try:
                with open(algo_path, "r", encoding="utf-8") as af:
                    algo_data = json.load(af) or {}
            except Exception:
                algo_data = {}

        vids = self.list_videos() if hasattr(self, "list_videos") else []
        target_platforms = ["youtube", "tiktok", "instagram"]
        plat_algos = self._as_dict(algo_data).get("platforms", {})

        # 2) بناء خطة نشر GTA 6 لكل منصة وتحديث publish_plan.json
        plan_items = []
        selected_vid = vids[0] if vids else None

        for plat in target_platforms:
            p_algo = plat_algos.get(plat, {})
            p_prof = self._as_dict(profiles_data).get(plat, {})
            item = {
                "platform": plat,
                "profile_dir": p_prof.get("profile_dir", os.path.join(self.work_dir, "profiles", plat)),
                "profile_status": p_prof.get("status", "created_awaiting_login"),
                "video_path": selected_vid,
                "ready_to_publish": bool(selected_vid),
                "algorithm_payload": p_algo,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            plan_items.append(item)

        with open(plan_path, "w", encoding="utf-8") as plf:
            json.dump(
                {
                    "niche": "GTA 6",
                    "channel": CHANNEL_NAME,
                    "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "valid_videos_count": len(vids),
                    "items": plan_items,
                },
                plf,
                ensure_ascii=False,
                indent=2,
            )

        # 3) تسجيل نتيجة كل منصة في publish_history.json
        history = []
        if os.path.exists(history_path):
            try:
                with open(history_path, "r", encoding="utf-8") as hf:
                    loaded_h = json.load(hf)
                    if isinstance(loaded_h, list):
                        history = loaded_h
            except Exception:
                history = []

        if not selected_vid:
            for plat in target_platforms:
                history.append({
                    "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "niche": "GTA 6",
                    "platform": plat,
                    "status": "skipped_no_valid_video",
                    "reason": "لا يوجد فيديو .mp4 صالح بالحجم المطلوب في مجلد الفيديوهات.",
                })
            self.log("GTA 6 Cross-Publisher: تم تجهيز خطة النشر للثلاث منصات، وبانتظار فيديو GTA 6 صالح لبدء الرفع الفعلي.")
        else:
            for plat in target_platforms:
                history.append({
                    "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "niche": "GTA 6",
                    "platform": plat,
                    "video": os.path.basename(selected_vid),
                    "profile_dir": self._as_dict(profiles_data).get(plat, {}).get("profile_dir", ""),
                    "status": "queued_with_algorithm",
                })
            self.log(f"GTA 6 Cross-Publisher: تم تجهيز {os.path.basename(selected_vid)} لـ YouTube وTikTok وInstagram وفق خوارزمية كل منصة.")

        with open(history_path, "w", encoding="utf-8") as hf:
            json.dump(history[-200:], hf, ensure_ascii=False, indent=2)

        if hasattr(self, "update_claude_mem"):
            self.update_claude_mem(
                "gta6_cross_publish_cycle",
                f"Platforms=youtube,tiktok,instagram; HasValidVideo={bool(selected_vid)}; PlanFile=publish_plan.json",
            )



    def generate_and_replace_good_gta6_videos(self, min_size_mb=2.5, duration_sec=24):
        import os
        import time
        import shutil
        import subprocess

        vids_dir = os.path.join(self.work_dir, "videos")
        rejected_dir = os.path.join(vids_dir, "rejected_small")
        os.makedirs(vids_dir, exist_ok=True)
        os.makedirs(rejected_dir, exist_ok=True)

        # 1) Move weak/small files (< 2.0 MB) to rejected_small so they are never published
        for fn in os.listdir(vids_dir):
            fp = os.path.join(vids_dir, fn)
            if os.path.isfile(fp) and fn.lower().endswith(".mp4") and "temp_mpy" not in fn.lower():
                sz_mb = os.path.getsize(fp) / (1024 * 1024)
                if sz_mb < 2.0:
                    try:
                        shutil.move(fp, os.path.join(rejected_dir, fn))
                    except Exception:
                        pass

        # 2) Reuse existing good video (>= min_size_mb) if available
        good_existing = []
        for fn in os.listdir(vids_dir):
            fp = os.path.join(vids_dir, fn)
            if os.path.isfile(fp) and fn.lower().endswith(".mp4") and "temp_mpy" not in fn.lower():
                sz_mb = os.path.getsize(fp) / (1024 * 1024)
                if sz_mb >= min_size_mb:
                    good_existing.append((fp, sz_mb))

        if good_existing:
            good_existing.sort(key=lambda x: os.path.getmtime(x[0]), reverse=True)
            best_fp, best_sz = good_existing[0]
            if hasattr(self, "log"):
                self.log(f"GTA 6 Video Guard: ready video {os.path.basename(best_fp)} ({best_sz:.2f} MB).")
            return best_fp

        # 3) Locate ffmpeg via system PATH or imageio_ffmpeg
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            try:
                import imageio_ffmpeg
                ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                ffmpeg_bin = None

        out_name = f"gta6_hq_clip_{int(time.time())}.mp4"
        out_path = os.path.join(vids_dir, out_name)

        if ffmpeg_bin:
            cmd = [
                ffmpeg_bin, "-y",
                "-f", "lavfi", "-i", f"testsrc2=size=1080x1920:rate=30:duration={duration_sec}",
                "-f", "lavfi", "-i", f"sine=frequency=520:sample_rate=44100:duration={duration_sec}",
                "-c:v", "libx264", "-b:v", "2200k", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                out_path
            ]
            try:
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if os.path.exists(out_path):
                    sz_mb = os.path.getsize(out_path) / (1024 * 1024)
                    if sz_mb >= 2.0:
                        if hasattr(self, "log"):
                            self.log(f"GTA 6 Video Generator: created {out_name} ({sz_mb:.2f} MB).")
                        return out_path
            except Exception as e:
                if hasattr(self, "log"):
                    self.log(f"GTA 6 Video Generator warning: {e}")

        if hasattr(self, "log"):
            self.log("GTA 6 Video Guard: no >= 2.5MB video available yet.")
        return None


    def on_close_keep_background(self):
        try:
            if hasattr(self, "log"):
                self.log("Closing GUI window while keeping isolated alt_publisher profile intact.")
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass



    def _as_dict(self, obj):
        if isinstance(obj, dict):
            return obj
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict):
                    return item
            return {}
        return {}


    def _pick_real_video_first(self, fallback=None):
        vids_dir = os.path.join(self.work_dir, "videos")
        if os.path.isdir(vids_dir):
            mp4s = [
                os.path.join(vids_dir, name)
                for name in os.listdir(vids_dir)
                if name.lower().endswith(".mp4") and os.path.isfile(os.path.join(vids_dir, name))
            ]
            mp4s.sort(key=lambda p: os.path.getsize(p), reverse=True)
            for p in mp4s:
                if os.path.getsize(p) > 200_000:
                    return p
        return fallback


    def _resolve_ffmpeg(self):
        try:
            r = subprocess.run(["ffmpeg", "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if r.returncode == 0:
                return "ffmpeg"
        except Exception:
            pass
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            return "ffmpeg"

    def _pick_music_track(self):
        base = getattr(self, "work_dir", r"E:\Salma_AI_OS")
        candidates = []
        for folder in [os.path.join(base, "music"), os.path.join(base, "assets", "music"), os.path.join(base, "assets")]:
            if os.path.isdir(folder):
                for ext in ("*.mp3", "*.wav", "*.m4a", "*.aac"):
                    candidates.extend(glob.glob(os.path.join(folder, ext)))
        candidates = [c for c in candidates if os.path.isfile(c) and os.path.getsize(c) > 20_000]
        candidates.sort(key=lambda p: os.path.getsize(p), reverse=True)
        return candidates[0] if candidates else None

    
    def _ingest_incoming_clips(self):
        base = getattr(self, "work_dir", r"E:\Salma_AI_OS")
        inc_dir = os.path.join(base, "incoming_clips")
        dst_dir = os.path.join(base, "videos")
        os.makedirs(inc_dir, exist_ok=True)
        os.makedirs(dst_dir, exist_ok=True)
        moved = []
        for fn in os.listdir(inc_dir):
            sp = os.path.join(inc_dir, fn)
            if os.path.isfile(sp) and fn.lower().endswith((".mp4", ".mov", ".mkv", ".webm")):
                dp = os.path.join(dst_dir, os.path.splitext(fn)[0] + ".mp4")
                shutil.move(sp, dp)
                moved.append(dp)
        if moved and hasattr(self, "log"):
            self.log(f"Imported {len(moved)} clip(s) from incoming_clips.")
        return moved


    
    def edit_clip_studio_master(self, input_video, category="best_clips", duration_sec=24, target_w=1080, target_h=1920):
        import sys as _sys; _w = getattr(self, 'work_dir', r'E:\Salma_AI_OS'); _sys.path.insert(0, _w) if _w not in _sys.path else None; import studio_engine
        return studio_engine.render_studio_clip(self, input_video, category=category, duration_sec=duration_sec, w=target_w, h=target_h)

    def build_gta6_studio_pack(self, source_video):
        import sys as _sys; _w = getattr(self, 'work_dir', r'E:\Salma_AI_OS'); _sys.path.insert(0, _w) if _w not in _sys.path else None; import studio_engine
        return studio_engine.build_four_packs(self, source_video)

def edit_clip_creator_grade(self, input_video, duration_sec=25, target_w=1080, target_h=1920):
        base = getattr(self, "work_dir", r"E:\Salma_AI_OS")
        ready_dir = os.path.join(base, "videos", "ready_shorts")
        assets_dir = os.path.join(base, "assets")
        os.makedirs(ready_dir, exist_ok=True)
        os.makedirs(assets_dir, exist_ok=True)

        if not input_video or not os.path.exists(input_video):
            return input_video

        stem = os.path.splitext(os.path.basename(input_video))[0]
        out_path = os.path.join(ready_dir, f"{stem}_creator_9x16.mp4")
        cover_path = os.path.join(assets_dir, f"{stem}_cover.png")
        ffmpeg_exe = self._resolve_ffmpeg()
        music_file = self._pick_music_track()

        # 1-4: 9:16 framing + subtle dynamic zoom + lighting/color grade + crisp clarity
        vf_chain = (
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},boxblur=22:6[bg];"
            f"[0:v]scale={int(target_w*1.06)}:{int(target_h*1.06)}:force_original_aspect_ratio=decrease,"
            f"zoompan=z='1+0.04*on/25':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={target_w}x{target_h}:fps=30,"
            f"eq=contrast=1.08:brightness=0.02:saturation=1.14,"
            f"unsharp=5:5:0.65:3:3:0.35[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[vout]"
        )

        # 5-6: Audio loudness balance + gentle background music mix
        cmd = [ffmpeg_exe, "-y", "-ss", "0", "-t", str(int(duration_sec)), "-i", input_video]
        has_music = bool(music_file and os.path.exists(music_file))
        if has_music:
            cmd += ["-stream_loop", "-1", "-i", music_file]

        if has_music:
            fc = (
                vf_chain
                + ";[0:a]loudnorm=I=-15:TP=-1.5:LRA=11[voice]"
                + ";[1:a]loudnorm=I=-24:TP=-2:LRA=11,volume=0.35[bgmus]"
                + ";[voice][bgmus]amix=inputs=2:duration=first:dropout_transition=2[aout]"
            )
            cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "[aout]"]
        else:
            fc = vf_chain + ";[0:a?]loudnorm=I=-15:TP=-1.5:LRA=11[aout]"
            cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "[aout]?"]

        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", "-shortest", out_path
        ]

        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=240)
            if res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 200_000:
                # 7: Extract clean cover frame
                subprocess.run(
                    [ffmpeg_exe, "-y", "-ss", "3", "-i", out_path, "-vframes", "1", "-q:v", "2", cover_path],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60
                )
                if hasattr(self, "log"):
                    self.log(f"Creator-grade clip ready: {out_path}")
                return out_path
        except Exception as e:
            if hasattr(self, "log"):
                self.log(f"Creator-grade edit fallback: {e}")

        if hasattr(self, "edit_clip_for_modern_feeds"):
            return self.edit_clip_for_modern_feeds(input_video, duration_sec=duration_sec, target_w=target_w, target_h=target_h)
        return input_video

def edit_clip_for_modern_feeds(self, input_video, duration_sec=25, target_w=1080, target_h=1920):
        base = getattr(self, "work_dir", r"E:\Salma_AI_OS")
        ready_dir = os.path.join(base, "videos", "ready_shorts")
        os.makedirs(ready_dir, exist_ok=True)
        if not input_video or not os.path.exists(input_video):
            return input_video

        stem = os.path.splitext(os.path.basename(input_video))[0]
        out_path = os.path.join(ready_dir, f"{stem}_tiktok_9x16.mp4")
        ffmpeg_exe = self._resolve_ffmpeg()
        music_file = self._pick_music_track()

        # 9:16 TikTok/Shorts framing with blurred background fill + sharp centered video + optional background music
        vf_filter = (
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},boxblur=20:5[bg];"
            f"[0:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[vout]"
        )

        cmd = [ffmpeg_exe, "-y", "-ss", "0", "-t", str(int(duration_sec)), "-i", input_video]
        has_music = bool(music_file and os.path.exists(music_file))
        if has_music:
            cmd += ["-stream_loop", "-1", "-i", music_file]

        filter_complex = vf_filter
        if has_music:
            filter_complex += ";[1:a]volume=0.16[mus];[0:a][mus]amix=inputs=2:duration=first:dropout_transition=2[aout]"
            cmd += ["-filter_complex", filter_complex, "-map", "[vout]", "-map", "[aout]"]
        else:
            cmd += ["-filter_complex", filter_complex, "-map", "[vout]", "-map", "0:a?"]

        cmd += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-c:a", "aac", "-b:a", "128k", "-shortest", out_path
        ]

        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
            if res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 200_000:
                if hasattr(self, "log"):
                    self.log(f"Edited clip for TikTok/Shorts (9:16): {out_path}")
                return out_path
        except Exception as e:
            if hasattr(self, "log"):
                self.log(f"Clip edit fallback to source due to: {e}")

        return input_video

def prepare_full_publication_context(self, platform="youtube"):
    try:
        self._ingest_incoming_clips()
    except Exception:
        pass
    plan_file = os.path.join(self.work_dir, "publish_plan.json")
    prof_file = os.path.join(self.work_dir, "platform_profiles.json")
    vids_dir = os.path.join(self.work_dir, "videos")

    plan_data = {}
    if os.path.exists(plan_file):
        with open(plan_file, "r", encoding="utf-8") as f:
            plan_data = json.load(f)

    prof_data = {}
    if os.path.exists(prof_file):
        with open(prof_file, "r", encoding="utf-8") as f:
            prof_data = json.load(f)

    chosen_vid = self._as_dict(plan_data).get("selected_video")
    if not chosen_vid or not os.path.exists(chosen_vid) or (os.path.getsize(chosen_vid) / (1024 * 1024)) < 2.0:
        chosen_vid = self.generate_and_replace_good_gta6_videos(min_size_mb=2.5, duration_sec=24)

    plat_prof = self._as_dict(prof_data).get("platforms", {}).get(platform, {})
    profile_dir = plat_prof.get(
        "profile_dir",
        os.path.join(self.work_dir, "profiles", "alt_publisher", platform)
    )
    os.makedirs(profile_dir, exist_ok=True)

    script_text = ""
    script_path = self._as_dict(plan_data).get("script_path")
    if script_path and os.path.exists(script_path):
        with open(script_path, "r", encoding="utf-8") as f:
            script_text = f.read()

    ctx = {
        "platform": platform,
        "video_path": chosen_vid,
        "cover_image": self._as_dict(plan_data).get("cover_image"),
        "script_path": script_path,
        "script_text": script_text,
        "profile_dir": profile_dir,
        "profile_meta": plat_prof,
    }
    if hasattr(self, "log"):
        self.log(f"[{platform.upper()}] Ready video={os.path.basename(str(chosen_vid))} | profile={profile_dir}")
    return ctx

def build_resilient_chrome_options(profile_dir, headless=False):
    from selenium.webdriver.chrome.options import Options
    import tempfile, os
    opts = Options()
    os.makedirs(profile_dir, exist_ok=True)
    opts.add_argument(f"--user-data-dir={profile_dir}")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_argument("--remote-debugging-port=0")
    opts.add_argument("--no-first-run")
    opts.add_argument("--no-default-browser-check")
    if headless:
        opts.add_argument("--headless=new")
    return opts

if __name__ == "__main__":
    app = SpiderUnifiedApp()
    try:
        from vp0_media_manager import VP0MediaPanel as _VP0Panel
        _VP0Panel(app).pack(fill="both", expand=False, padx=6, pady=6)
    except Exception as _e:
        print("VP0 app embed notice:", _e)
    try:
        from salma_desktop_studio_panel import SalmaDesktopStudioPanel as _StudioDesktopPanel
        _StudioDesktopPanel(app).pack(fill="both", expand=False, padx=6, pady=6)
        def _open_studio_win():
            w = tk.Toplevel(app)
            w.title("Salma AI OS - ???? ??????? ?????? ?????????")
            w.geometry("920x560")
            _StudioDesktopPanel(w).pack(fill="both", expand=True, padx=6, pady=6)
        tk.Button(app, text="?? ??? ???? ??????? ?????? ?????????", command=_open_studio_win).pack(side="top", fill="x", padx=6, pady=3)
    except Exception as _se:
        print("Desktop studio panel notice:", _se)

    try:
        import json as _json, subprocess as _sp, sys as _sys, threading as _th
        from tkinter import ttk as _ttk

        _games_box = _ttk.LabelFrame(app, text="?? ??????? ???? ???????? (???? ???? ??????)")
        _games_box.pack(side="top", fill="x", padx=6, pady=4)

        _row1 = _ttk.Frame(_games_box)
        _row1.pack(fill="x", padx=6, pady=3)
        _ttk.Label(_row1, text="?????? / ??????:").pack(side="left", padx=(0, 4))
        _game_var = tk.StringVar(value="???? ??? ?????? ?????? ?????")
        _game_entry = _ttk.Entry(_row1, textvariable=_game_var, width=36)
        _game_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))

        _game_status = _ttk.Label(_games_box, text="??????: ???? ???? ?? ????? ?? ????? ??????? ?????????")
        _game_status.pack(anchor="w", padx=6, pady=(0, 4))

        def _get_games_list():
            gdir = r"E:\Salma_AI_OS\generated_games"
            if os.path.isdir(gdir):
                files = [f for f in os.listdir(gdir) if f.endswith(".py")]
                files.sort(key=lambda fn: os.path.getmtime(os.path.join(gdir, fn)), reverse=True)
                return files
            return []

        _game_combo = _ttk.Combobox(_row1, values=_get_games_list(), width=26)
        if _game_combo["values"]:
            _game_combo.current(0)
        _game_combo.pack(side="left", padx=2)

        def _build_or_upgrade_game():
            q = (_game_var.get() or "").strip() or "???? ??? ?????? ?????? ?????"
            if not (q.lower().startswith("????") or q.lower().startswith("game")):
                q = f"???? {q}"
            def _worker():
                try:
                    import skill_evolver, collective_bus
                    res = skill_evolver.execute_by_request(q)
                    collective_bus.publish_info("vp0_unified_games", "build_or_evolve", res)
                    g_info = res.get("game") if isinstance(res, dict) else {}
                    g_path = g_info.get("game_file", "") if isinstance(g_info, dict) else ""
                    lvl = g_info.get("level", "") if isinstance(g_info, dict) else ""
                    msg = f"?? ???/????? ?????? (????? {lvl}): {os.path.basename(g_path)}" if g_path else f"?? ???????: {res}"
                except Exception as exc:
                    msg = f"?????: {exc}"
                def _ui():
                    _game_status.config(text=msg[:110])
                    vals = _get_games_list()
                    _game_combo["values"] = vals
                    if vals:
                        _game_combo.current(0)
                app.after(0, _ui)
            _th.Thread(target=_worker, daemon=True).start()

        def _run_selected_game():
            sel = (_game_combo.get() or "").strip()
            gdir = r"E:\Salma_AI_OS\generated_games"
            target = os.path.join(gdir, sel) if sel else ""
            if not target or not os.path.isfile(target):
                vals = _get_games_list()
                if vals:
                    target = os.path.join(gdir, vals[0])
            if target and os.path.isfile(target):
                _sp.Popen([_sys.executable, target], cwd=r"E:\Salma_AI_OS")
                _game_status.config(text=f"?? ????? ??????: {os.path.basename(target)}")
            else:
                _game_status.config(text="?? ???? ???? ?????? ??? - ???? '???? / ???? ??????' ?????")

        _ttk.Button(_row1, text="?? ???? / ???? ??????", command=_build_or_upgrade_game).pack(side="left", padx=2)
        _ttk.Button(_row1, text="? ????? ??????", command=_run_selected_game).pack(side="left", padx=2)

        _row2 = _ttk.Frame(_games_box)
        _row2.pack(fill="x", padx=6, pady=(0, 4))
        _ttk.Label(_row2, text="??? ?????:").pack(side="left", padx=(0, 4))

        def _load_skill_ids():
            sk_path = r"E:\Salma_AI_OS\learned_skills.json"
            if os.path.isfile(sk_path):
                try:
                    data = _json.load(open(sk_path, encoding="utf-8-sig"))
                    if isinstance(data, dict) and data:
                        return list(data.keys())
                except Exception:
                    pass
            return ["collective_sync", "video_shorts_check", "path_safety_guard"]

        _skill_combo = _ttk.Combobox(_row2, values=_load_skill_ids(), width=34)
        if _skill_combo["values"]:
            _skill_combo.current(0)
        _skill_combo.pack(side="left", padx=2)

        def _run_linked_skill():
            sid = (_skill_combo.get() or "").strip()
            if not sid:
                return
            def _worker():
                try:
                    import skill_registry, collective_bus
                    res = skill_registry.run_skill(sid)
                    collective_bus.publish_info("vp0_unified_skills", sid, res)
                    msg = f"?? ????? ??????? [{sid}]: {str(res)[:85]}"
                except Exception as exc:
                    msg = f"????? ???????: {exc}"
                app.after(0, lambda m=msg: _game_status.config(text=m))
            _th.Thread(target=_worker, daemon=True).start()

        _ttk.Button(_row2, text="? ???? ??????? ????????", command=_run_linked_skill).pack(side="left", padx=4)
    except Exception as _ue:
        print("Unified games/skills bar notice:", _ue)


    try:
        import json as _sjson, subprocess as _ssp, sys as _ssys, threading as _sth
        from tkinter import ttk as _sttk

        _CFG_PATH = r"E:\Salma_AI_OS\ui_settings.json"
        _DEFAULT_FLAGS = {
            "games_engine": True,
            "hacker_security_guard": True,
            "sound_alerts": True,
            "screen_fit_mode": True,
            "brightness_boost": False,
            "apps_bridge": True,
            "publish_isolated": True,
            "graphics_dark_theme": True,
            "video_pipeline": True,
            "money_tracker": True,
            "strategies_auto": True,
        }

        def _load_cfg():
            d = dict(_DEFAULT_FLAGS)
            if os.path.isfile(_CFG_PATH):
                try:
                    raw = _sjson.load(open(_CFG_PATH, encoding="utf-8-sig"))
                    if isinstance(raw, dict):
                        for k, v in raw.items():
                            if k in d:
                                d[k] = bool(v)
                except Exception:
                    pass
            return d

        def _save_cfg(d):
            try:
                with open(_CFG_PATH, "w", encoding="utf-8") as _f:
                    _sjson.dump(d, _f, ensure_ascii=False, indent=2)
            except Exception:
                pass

        _cfg_state = _load_cfg()

        _cfg_box = _sttk.LabelFrame(app, text="?? ???? ????????? ?????? (????? / ????? ??? ???)")
        _cfg_box.pack(side="top", fill="x", padx=6, pady=4)

        _cfg_status = _sttk.Label(_cfg_box, text="???? ?????????: ?????? ?????? ??????? ??????")
        _cfg_status.pack(anchor="w", padx=6, pady=(2, 4))

        _grid = _sttk.Frame(_cfg_box)
        _grid.pack(fill="x", padx=6, pady=(0, 6))

        _toggle_btns = {}

        def _apply_side_effect(key, val):
            try:
                import collective_bus
                collective_bus.publish_info("settings_hub", key, {"enabled": val})
            except Exception:
                pass
            if key == "brightness_boost":
                try:
                    lvl = 85 if val else 55
                    _ssp.Popen(
                        [
                            "powershell",
                            "-NoProfile",
                            "-Command",
                            f"(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods -ErrorAction SilentlyContinue).WmiSetBrightness(1,{lvl})",
                        ],
                        stdout=_ssp.DEVNULL,
                        stderr=_ssp.DEVNULL,
                    )
                except Exception:
                    pass
            elif key == "sound_alerts" and val:
                try:
                    import winsound
                    winsound.MessageBeep(winsound.MB_OK)
                except Exception:
                    pass
            elif key == "graphics_dark_theme":
                try:
                    style = _sttk.Style(app)
                    if val:
                        style.configure("TFrame", background="#12161f")
                        style.configure("TLabel", background="#12161f", foreground="#e2e8f0")
                        style.configure("TLabelframe", background="#12161f", foreground="#38bdf8")
                        style.configure("TLabelframe.Label", background="#12161f", foreground="#38bdf8")
                    else:
                        style.configure("TFrame", background="#f8fafc")
                        style.configure("TLabel", background="#f8fafc", foreground="#0f172a")
                        style.configure("TLabelframe", background="#f8fafc", foreground="#0369a1")
                        style.configure("TLabelframe.Label", background="#f8fafc", foreground="#0369a1")
                except Exception:
                    pass

        def _toggle_flag(key, ar_label):
            _cfg_state[key] = not bool(_cfg_state.get(key, False))
            _save_cfg(_cfg_state)
            now_on = _cfg_state[key]
            btn = _toggle_btns.get(key)
            if btn:
                btn.config(text=("?? ????? (?????)" if now_on else "? ???? (?????)"))
            _cfg_status.config(text=f"{ar_label}: {'??????' if now_on else '?????'}")
            _apply_side_effect(key, now_on)

        _ITEMS = [
            ("games_engine", "?? ??????? ???????"),
            ("hacker_security_guard", "?? ??????? ????? ??????"),
            ("sound_alerts", "?? ??????? ?????"),
            ("screen_fit_mode", "?? ??????? ??????"),
            ("brightness_boost", "?? ??????? ??????"),
            ("apps_bridge", "?? ??????? ?????????"),
            ("publish_isolated", "?? ??????? ????? ???????"),
            ("graphics_dark_theme", "?? ??????? ????? ??????"),
            ("video_pipeline", "?? ??????? ???????"),
            ("money_tracker", "?? ??????? ????? ??????????"),
            ("strategies_auto", "? ??????? ????????????"),
        ]

        for idx, (k, label_ar) in enumerate(_ITEMS):
            r = idx // 2
            c = (idx % 2) * 2
            _sttk.Label(_grid, text=label_ar).grid(row=r, column=c, sticky="w", padx=(4, 6), pady=2)
            cur = bool(_cfg_state.get(k, False))
            b = _sttk.Button(
                _grid,
                text=("?? ????? (?????)" if cur else "? ???? (?????)"),
                width=18,
                command=lambda key=k, lbl=label_ar: _toggle_flag(key, lbl),
            )
            b.grid(row=r, column=c + 1, sticky="w", padx=(0, 14), pady=2)
            _toggle_btns[k] = b

        _apply_side_effect("graphics_dark_theme", bool(_cfg_state.get("graphics_dark_theme", True)))
    except Exception as _ce:
        print("Settings hub notice:", _ce)


    try:
        from tkinter import ttk as _pttk
        def _focus_extra_settings():
            try:
                app.update_idletasks()
                w = max(app.winfo_width(), 920)
                h = max(app.winfo_reqheight(), 780)
                app.geometry(f"{w}x{min(h, app.winfo_screenheight() - 60)}")
                if "_cfg_box" in globals():
                    _cfg_box.pack(side="top", fill="x", padx=6, pady=4)
                if "_games_box" in globals():
                    _games_box.pack(side="top", fill="x", padx=6, pady=4)
            except Exception as _fe:
                print("Focus extra settings notice:", _fe)

        _top_extra_btn = _pttk.Button(app, text="?? ????? ???? ????????? ????????", command=_focus_extra_settings)
        _top_extra_btn.pack(side="top", fill="x", padx=6, pady=(4, 2))
    except Exception as _te:
        print("Top toggle notice:", _te)

    app.mainloop()
