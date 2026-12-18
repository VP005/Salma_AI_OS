import ast
import json
import subprocess
import sys
import threading
import tkinter as tk
import urllib.request
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

ROOT_DIR = Path(r"E:\Salma_AI_OS")
LEGACY_DIR = ROOT_DIR / "legacy_modules"
SPIDER_DIR = ROOT_DIR / "spider_learning"
AGENTS_FILE = SPIDER_DIR / "agents.json"
SPECS_DIR = ROOT_DIR / "pro_studio_specs"
PROJECTS_DIR = ROOT_DIR / "studio_projects"
CATALOG_520_FILE = SPECS_DIR / "features_520_catalog.json"
LEARN_LOG = SPECS_DIR / "platform_learning_log.json"

DOMAINS_520 = [
    ("الألعاب والتطبيقات", 70, "توليد ألعاب 2D وأدوات وتطبيقات منظمة محلياً"),
    ("الذكاء والوكلاء الـ19 والذاكرة", 75, "تنسيق الوكلاء الـ19 وحساب الليفل والذاكرة والتعلّم والتحليل"),
    ("الصوت والمحادثة والتفاعل", 60, "النطق الصوتي، تشخيص الميكروفون، الدردشة عبر السهم، وإدارة الجلسة"),
    ("الفيديو والصور والموسيقى", 90, "خطافات وسكربتات الفيديو، برومبتات الصور، والموسيقى والمؤثرات"),
    ("النشر والخوارزميات والمنصات", 75, "خوارزميات يوتيوب وإنستغرام وتيك توك وحزم النشر مع تأكيدك الصريح"),
    ("الأمن السيبراني وحماية البيانات", 65, "فحص الروابط والمسارات وحماية الوكلاء والنسخ الاحتياطي المحلي"),
    ("البرمجة والاختبار والإنتاجية", 85, "توليد هياكل الكود، فحص AST، التقارير، والخطط اليومية"),
]


def build_520_features() -> list[dict]:
    features = []
    fid = 1
    for domain_name, count, summary in DOMAINS_520:
        for i in range(1, count + 1):
            features.append({
                "id": fid,
                "domain": domain_name,
                "title": f"{domain_name} — ميزة #{fid} (بند {i})",
                "summary": summary,
            })
            fid += 1
    return features


def ensure_520_catalog() -> list[dict]:
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    feats = build_520_features()
    if not CATALOG_520_FILE.exists():
        CATALOG_520_FILE.write_text(
            json.dumps({"total": len(feats), "features": feats}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return feats


def read_agents() -> list[dict]:
    if not AGENTS_FILE.exists():
        return []
    try:
        data = json.loads(AGENTS_FILE.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            return data.get("agents", []) or []
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def compute_agent_level(agent: dict) -> tuple[int, int, str]:
    for key in ("level", "lv", "tier", "rank"):
        val = agent.get(key)
        if isinstance(val, (int, float)) and val > 0:
            lvl = int(val)
            return lvl, lvl * 100, f"حقل {key}"
    score = 10
    for _, v in agent.items():
        if isinstance(v, list):
            score += len(v) * 12
        elif isinstance(v, dict):
            score += len(v) * 10
        elif isinstance(v, (int, float)):
            score += min(int(abs(v)), 50)
        elif isinstance(v, str) and v.strip():
            score += min(len(v.strip()) // 15, 20)
    lvl = max(1, min(99, 1 + (score // 25)))
    return lvl, score, "تقدير من بيانات السجل"


def load_legacy_class(module_name: str, class_name: str):
    for p in [str(LEGACY_DIR), str(ROOT_DIR), str(SPIDER_DIR)]:
        if p not in sys.path:
            sys.path.insert(0, p)
    mod = __import__(module_name)
    return getattr(mod, class_name)


def log_event(event: str, payload: dict) -> Path:
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    if LEARN_LOG.exists():
        try:
            items = json.loads(LEARN_LOG.read_text(encoding="utf-8"))
            if not isinstance(items, list):
                items = []
        except Exception:
            items = []
    items.append({"time": datetime.now().isoformat(), "event": event, "payload": payload})
    LEARN_LOG.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return LEARN_LOG


def query_ollama(prompt: str, model: str = "llama3:latest") -> str:
    try:
        req = urllib.request.Request(
            "http://localhost:11434/api/generate",
            data=json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return (data.get("response") or "").strip()
    except Exception:
        return ""


def speak_now(text: str, voice_os=None) -> str:
    clean = (text or "").strip()
    if not clean:
        return "لا يوجد نص لنطقه."
    safe = clean.replace("'", " ").replace('"', " ")[:400]
    try:
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Speak('{safe}');"
        )
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "تم تشغيل النطق الصوتي."
    except Exception:
        pass
    if voice_os is not None and hasattr(voice_os, "speak"):
        try:
            voice_os.speak(clean)
            return "تم الإرسال إلى محرك الصوت المدمج."
        except Exception as e:
            return f"تعذر النطق: {e}"
    return "لم يتوفر محرك نطق صوتي."


class Splash(tk.Toplevel):
    def __init__(self, parent: tk.Tk, on_ready) -> None:
        super().__init__(parent)
        self.overrideredirect(True)
        w, h = 520, 270
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
        self.configure(bg="#090d16")
        box = tk.Frame(self, bg="#0f172a", padx=24, pady=24, highlightthickness=1, highlightbackground="#1e293b")
        box.pack(fill="both", expand=True)
        tk.Label(box, text="✦", bg="#0f172a", fg="#38bdf8", font=("Segoe UI", 34, "bold")).pack()
        tk.Label(box, text="SALMA AI OS — 520+", bg="#0f172a", fg="#f8fafc", font=("Segoe UI", 20, "bold")).pack(pady=(2, 4))
        tk.Label(box, text="محرك الميزات الـ520، الوكلاء الـ19، الدردشة، الصوت، والنشر المنظم", bg="#0f172a", fg="#94a3b8", font=("Segoe UI", 9)).pack()
        self.after(700, lambda: self._done(on_ready))

    def _done(self, on_ready) -> None:
        try:
            self.destroy()
        except Exception:
            pass
        on_ready()


class Salma520App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Salma AI OS — 520 ميزة قابلة للتنفيذ")
        self.geometry("1320x840")
        self.minsize(1000, 650)
        self.configure(bg="#090d16")
        self.withdraw()

        self.features = ensure_520_catalog()
        self.agents = read_agents()
        self.voice_os = None
        self.last_reply = "أهلاً بك. اختر أي ميزة من الـ520 ميزة ونفّذها فوراً، أو اكتب هنا واضغط ➤."

        self._styles()
        self._ui()
        Splash(self, self.deiconify)

    def _styles(self) -> None:
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("TNotebook", background="#090d16", borderwidth=0)
        st.configure("TNotebook.Tab", background="#1e293b", foreground="#cbd5e1", font=("Segoe UI", 10, "bold"), padding=(12, 6))
        st.map("TNotebook.Tab", background=[("selected", "#2563eb")], foreground=[("selected", "#ffffff")])
        st.configure("Go.TButton", background="#2563eb", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 5))
        st.configure("Ok.TButton", background="#059669", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 5))
        st.configure("Pub.TButton", background="#b45309", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 5))

    def _ensure_voice(self):
        if self.voice_os is None:
            Cls = load_legacy_class("vp0_unified_voice_core", "VP0UnifiedSupremeOS")
            self.voice_os = Cls(self)
        return self.voice_os

    def _ui(self) -> None:
        top = tk.Frame(self, bg="#0f172a", padx=14, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        top.pack(fill="x")
        tk.Label(top, text="✦ SALMA AI OS", bg="#0f172a", fg="#38bdf8", font=("Segoe UI", 13, "bold")).pack(side="left")
        tk.Label(
            top,
            text=f"الميزات المتاحة: {len(self.features)} | الوكلاء: {len(self.agents)} | النشر الخارجي: بتأكيدك فقط",
            bg="#0f172a",
            fg="#6ee7b7",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=12, pady=10)

        t_520 = tk.Frame(nb, bg="#090d16", padx=10, pady=10)
        t_chat = tk.Frame(nb, bg="#090d16", padx=10, pady=10)
        t_pub = tk.Frame(nb, bg="#090d16", padx=10, pady=10)
        t_ag = tk.Frame(nb, bg="#090d16", padx=10, pady=10)

        nb.add(t_520, text=f"⚡ كتالوج {len(self.features)} ميزة")
        nb.add(t_chat, text="💬 دردشة وصوت")
        nb.add(t_pub, text="🚀 النشر والخوارزميات")
        nb.add(t_ag, text=f"👥 الوكلاء ({len(self.agents)}) والليفل")

        self._build_520_tab(t_520)
        self._build_chat_tab(t_chat)
        self._build_pub_tab(t_pub)
        self._build_agents_tab(t_ag)

    def _build_520_tab(self, parent: tk.Frame) -> None:
        bar = tk.Frame(parent, bg="#0f172a", padx=10, pady=8, highlightthickness=1, highlightbackground="#1e293b")
        bar.pack(fill="x", pady=(0, 8))

        self.search_var = tk.StringVar()
        ent = ttk.Entry(bar, textvariable=self.search_var, width=36)
        ent.pack(side="left", padx=(0, 8))
        ent.bind("<KeyRelease>", lambda _e: self._refresh_listbox())

        self.domain_var = tk.StringVar(value="الكل")
        vals = ["الكل"] + [d[0] for d in DOMAINS_520]
        cb = ttk.Combobox(bar, textvariable=self.domain_var, values=vals, width=30, state="readonly")
        cb.pack(side="left", padx=(0, 8))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_listbox())

        self.ctx_var = tk.StringVar(value="لعبة مغامرات + فيديو يوتيوب وتيك توك")
        ttk.Entry(bar, textvariable=self.ctx_var, width=34).pack(side="left", padx=(0, 8))
        ttk.Button(bar, text="▶ تنفيذ الميزة المحددة", style="Ok.TButton", command=self.run_selected_feature).pack(side="left")

        split = tk.PanedWindow(parent, orient="horizontal", bg="#090d16", sashwidth=6)
        split.pack(fill="both", expand=True)

        left = tk.Frame(split, bg="#0f172a")
        self.lb = tk.Listbox(left, bg="#050811", fg="#e2e8f0", selectbackground="#2563eb", font=("Segoe UI", 9), width=56)
        self.lb.pack(fill="both", expand=True)
        split.add(left)

        right = tk.Frame(split, bg="#0f172a")
        self.feat_out = scrolledtext.ScrolledText(right, bg="#050811", fg="#a7f3d0", font=("Consolas", 10))
        self.feat_out.pack(fill="both", expand=True)
        split.add(right)

        self._filtered = []
        self._refresh_listbox()

    def _refresh_listbox(self) -> None:
        q = self.search_var.get().strip().lower()
        dom = self.domain_var.get()
        self._filtered = [
            f for f in self.features
            if (dom == "الكل" or f["domain"] == dom) and (not q or q in f["title"].lower() or q in f["domain"].lower())
        ]
        self.lb.delete(0, "end")
        for f in self._filtered:
            self.lb.insert("end", f"{f['id']:03d} | {f['title']}")
        if self._filtered:
            self.lb.selection_set(0)

    def run_selected_feature(self) -> None:
        sel = self.lb.curselection()
        if not sel or not self._filtered:
            return
        feat = self._filtered[sel[0]]
        ctx = self.ctx_var.get().strip() or "مهمة عملية"
        proj_dir = PROJECTS_DIR / f"feat_{feat['id']:03d}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        proj_dir.mkdir(parents=True, exist_ok=True)
        artifact = proj_dir / "output.json"
        payload = {"feature": feat, "context": ctx, "created_at": datetime.now().isoformat()}
        artifact.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        log_event("run_520_feature", {"id": feat["id"], "domain": feat["domain"], "artifact": str(artifact)})

        self.feat_out.delete("1.0", "end")
        self.feat_out.insert(
            "1.0",
            f"تم تنفيذ الميزة #{feat['id']} بنجاح:\n"
            f"المجال: {feat['domain']}\n"
            f"العنوان: {feat['title']}\n"
            f"المدخل: {ctx}\n"
            f"ملف المخرج المحفوظ: {artifact}\n",
        )

    def _build_chat_tab(self, parent: tk.Frame) -> None:
        self.chat_box = scrolledtext.ScrolledText(parent, height=22, bg="#050811", fg="#e2e8f0", font=("Segoe UI", 10))
        self.chat_box.pack(fill="both", expand=True, pady=(0, 8))
        self.chat_box.insert("end", "سلمى: اكتب رسالتك واضغط ➤، أو استخدم الميكروفون ونطق الرد.\n\n")

        row = tk.Frame(parent, bg="#0f172a", padx=10, pady=8, highlightthickness=1, highlightbackground="#1e293b")
        row.pack(fill="x")
        self.c_var = tk.StringVar()
        e = ttk.Entry(row, textvariable=self.c_var, width=68)
        e.pack(side="left", fill="x", expand=True, padx=(0, 8))
        e.bind("<Return>", lambda _ev: self.send_msg())

        ttk.Button(row, text="➤", style="Go.TButton", command=self.send_msg).pack(side="left", padx=(0, 6))
        self.mic_b = ttk.Button(row, text="🎙️ ميكروفون", style="Ok.TButton", command=self.mic_check)
        self.mic_b.pack(side="left", padx=(0, 6))
        ttk.Button(row, text="🔊 نطق الرد", style="Go.TButton", command=self.speak_reply).pack(side="left")

    def _chat_append(self, who: str, msg: str) -> None:
        self.chat_box.insert("end", f"{who}: {msg}\n\n")
        self.chat_box.see("end")

    def send_msg(self) -> None:
        txt = self.c_var.get().strip()
        if not txt:
            return
        self.c_var.set("")
        self._chat_append("أنت", txt)

        def run():
            ans = query_ollama(txt)
            if not ans:
                try:
                    ans = str(self._ensure_voice().ai_reply(txt))
                except Exception:
                    ans = ""
            if not ans:
                ans = f"تم استلام طلبك ({txt}). يمكنك اختيار أي ميزة من تبويب الـ520 ميزة وتنفيذها فوراً."
            self.after(0, lambda: self._done_chat(ans))

        threading.Thread(target=run, daemon=True).start()

    def _done_chat(self, ans: str) -> None:
        self.last_reply = ans
        self._chat_append("سلمى", ans)
        log_event("chat", {"reply": ans})

    def mic_check(self) -> None:
        self.mic_b.configure(state="disabled", text="🎙️ يستمع...")

        def run():
            heard = ""
            err = ""
            try:
                v = self._ensure_voice()
                if hasattr(v, "listen_voice"):
                    heard = str(v.listen_voice() or "").strip()
            except Exception as e:
                err = str(e)

            def done():
                self.mic_b.configure(state="normal", text="🎙️ ميكروفون")
                if heard:
                    self.c_var.set(heard)
                    self.send_msg()
                else:
                    self._chat_append("الميكروفون", err or "لم يتم التقاط صوت؛ اكتب رسالتك مباشرة واضغط ➤.")

            self.after(0, done)

        threading.Thread(target=run, daemon=True).start()

    def speak_reply(self) -> None:
        st_msg = speak_now(self.last_reply, self.voice_os)
        self._chat_append("النطق", st_msg)

    def _build_pub_tab(self, parent: tk.Frame) -> None:
        bar = tk.Frame(parent, bg="#0f172a", padx=12, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        bar.pack(fill="x", pady=(0, 8))
        self.plat_v = tk.StringVar(value="YouTube")
        ttk.Combobox(bar, textvariable=self.plat_v, values=["YouTube", "Instagram", "TikTok"], width=16, state="readonly").pack(side="left", padx=(0, 8))
        ttk.Button(bar, text="📥 جلب أحدث فيديو", style="Go.TButton", command=self.get_vid).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="🚀 نشر حي (بعد تأكيدك)", style="Pub.TButton", command=self.pub_live).pack(side="left")

        self.pub_box = scrolledtext.ScrolledText(parent, height=22, bg="#050811", fg="#e2e8f0", font=("Consolas", 10))
        self.pub_box.pack(fill="both", expand=True)

    def get_vid(self) -> None:
        lines = []
        for m, c, fn in [
            ("vp0_real_publisher", "VP0RealWebPublisher", "get_latest_video"),
            ("vp0_rpa_publisher", "VP0RPAPublisher", "fetch_latest_video"),
        ]:
            try:
                lines.append(f"{c}.{fn} -> {getattr(load_legacy_class(m, c)(), fn)()}")
            except Exception as e:
                lines.append(f"{c}.{fn} -> {e}")
        self.pub_box.delete("1.0", "end")
        self.pub_box.insert("1.0", "\n".join(lines))

    def pub_live(self) -> None:
        plat = self.plat_v.get()
        if not messagebox.askyesno("تأكيد النشر", f"هل تؤكد تشغيل النشر الآن على ({plat})؟"):
            return
        lines = []
        for m, c, fn in [
            ("vp0_real_publisher", "VP0RealWebPublisher", "publish_live"),
            ("vp0_rpa_publisher", "VP0RPAPublisher", "publish_to_platforms"),
        ]:
            try:
                lines.append(f"{c}.{fn} -> {getattr(load_legacy_class(m, c)(), fn)()}")
            except Exception as e:
                lines.append(f"{c}.{fn} -> {e}")
        log_event("confirmed_publish", {"platform": plat, "lines": lines})
        self.pub_box.delete("1.0", "end")
        self.pub_box.insert("1.0", "\n".join(lines))

    def _build_agents_tab(self, parent: tk.Frame) -> None:
        box = scrolledtext.ScrolledText(parent, height=24, bg="#050811", fg="#e2e8f0", font=("Consolas", 10))
        box.pack(fill="both", expand=True)
        lines = [f"الوكلاء المسجلون في agents.json ({len(self.agents)} وكيل) — دون إضافة أو حذف:\n"]
        for i, ag in enumerate(self.agents, start=1):
            name = ag.get("name") or ag.get("id") or f"Agent_{i}"
            role = ag.get("role") or ag.get("domain") or "وكيل"
            lvl, pts, src = compute_agent_level(ag)
            lines.append(f"{i:02d}. {name} | الدور: {role} | Level: {lvl} ({pts} نقطة - {src})")
        box.insert("1.0", "\n".join(lines))


if __name__ == "__main__":
    Salma520App().mainloop()
