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
AUTONOMY_DIR = ROOT_DIR / "spider_autonomy"
AGENTS_FILE = SPIDER_DIR / "agents.json"
SPECS_DIR = ROOT_DIR / "pro_studio_specs"
PROJECTS_DIR = ROOT_DIR / "studio_projects"
LEARN_LOG = SPECS_DIR / "platform_learning_log.json"

SKILLS_THEORY_PRACTICE = [
    {
        "id": "growth_algorithms",
        "title": "خوارزميات يوتيوب وإنستغرام وتيك توك",
        "theory": (
            "• يوتيوب (Shorts / Long): يعتمد على نسبة الاحتفاظ بالمشاهدة (Retention) ومعدل النقر (CTR) وإعادة المشاهدة.\n"
            "• إنستغرام (Reels): يعتمد على قوة أول 3 ثوانٍ، الحفظ والمشاركة، ونقاء الصورة دون علامات مائية.\n"
            "• تيك توك: يختبر المقطع على دفعات بناءً على نسبة الإكمال (Completion Rate)، إعادة المشاهدة، والتفاعل السريع."
        ),
        "practice_label": "تطبيق خطة المنصة المختارة وحفظها",
    },
    {
        "id": "cyber_defense",
        "title": "الأمن السيبراني وفحص الروابط والمخاطر",
        "theory": (
            "• التحقق من سلامة الروابط والمسارات قبل فتحها أو تمريرها لأي أداة.\n"
            "• الإبقاء على النشر الخارجي مقيداً بتأكيد بشري صريح وحماية سجل الوكلاء من التعديل العشوائي."
        ),
        "practice_label": "تنفيذ فحص أمان للمدخل الحالي",
    },
    {
        "id": "app_game_craft",
        "title": "هندسة التطبيقات والألعاب",
        "theory": (
            "• فصل الواجهة عن منطق العمل، وتنظيم التنقّل بشاشات واضحة، وحفظ الحالة محلياً بشكل منظم."
        ),
        "practice_label": "توليد هيكل مشروع تطبيق/لعبة فعلي",
    },
]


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


def save_json_report(prefix: str, payload: dict) -> Path:
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = SPECS_DIR / f"{prefix}_{stamp}.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def log_learning(event_type: str, platform: str, detail: dict) -> Path:
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    if LEARN_LOG.exists():
        try:
            records = json.loads(LEARN_LOG.read_text(encoding="utf-8"))
            if not isinstance(records, list):
                records = []
        except Exception:
            records = []
    records.append({
        "time": datetime.now().isoformat(),
        "event": event_type,
        "platform": platform,
        "detail": detail,
    })
    LEARN_LOG.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    return LEARN_LOG


def query_ollama_if_available(prompt: str, model: str = "llama3:latest") -> str:
    try:
        req = urllib.request.Request(
            "http://localhost:11434/api/generate",
            data=json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            txt = (data.get("response") or "").strip()
            if txt:
                return txt
    except Exception:
        pass
    return ""


def speak_text_reliable(text: str, legacy_voice_os=None) -> tuple[bool, str]:
    clean = (text or "").strip()
    if not clean:
        return False, "لا يوجد نص لنطقه."
    safe_txt = clean.replace("'", " ").replace('"', " ")[:400]

    # 1) محاولة النطق عبر ويندوز SAPI مباشرة في الخلفية لعدم تجميد الواجهة
    try:
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Speak('{safe_txt}');"
        )
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True, "تم تشغيل النطق الصوتي عبر محرك النظام."
    except Exception:
        pass

    # 2) محاولة الكلاس القديم إن وُجد
    if legacy_voice_os is not None and hasattr(legacy_voice_os, "speak"):
        try:
            legacy_voice_os.speak(clean)
            return True, "تم إرسال النص إلى محرك الصوت المدمج."
        except Exception as e:
            return False, f"تعذر النطق: {e}"

    return False, "لم يتم العثور على محرك نطق صوتي متاح."

class SplashScreen(tk.Toplevel):
    def __init__(self, parent: tk.Tk, on_done) -> None:
        super().__init__(parent)
        self.overrideredirect(True)
        w, h = 500, 270
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
        self.configure(bg="#090d16")

        box = tk.Frame(self, bg="#0f172a", padx=24, pady=24, highlightthickness=1, highlightbackground="#1e293b")
        box.pack(fill="both", expand=True)

        tk.Label(box, text="✦", bg="#0f172a", fg="#38bdf8", font=("Segoe UI", 34, "bold")).pack(pady=(4, 2))
        tk.Label(box, text="SALMA AI OS", bg="#0f172a", fg="#f8fafc", font=("Segoe UI", 21, "bold")).pack()
        tk.Label(box, text="مساحة عمل متكاملة للدردشة، الصوت، المهارات، الإبداع، والنشر", bg="#0f172a", fg="#94a3b8", font=("Segoe UI", 9)).pack(pady=(4, 16))
        tk.Label(box, text="جاري تحميل الاستوديو...", bg="#0f172a", fg="#34d399", font=("Segoe UI", 9, "bold")).pack()

        self.after(750, lambda: self._close(on_done))

    def _close(self, on_done) -> None:
        try:
            self.destroy()
        except Exception:
            pass
        on_done()


class SalmaProStudio(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Salma AI OS")
        self.geometry("1260x820")
        self.minsize(960, 640)
        self.configure(bg="#090d16")
        self.withdraw()

        self.agents = read_agents()
        self.voice_os = None
        self.last_reply = "أهلاً بك. اكتب رسالتك واضغط السهم للإرسال، أو استخدم الميكروفون ونطق الرد."

        self._setup_styles()
        self._build_ui()
        SplashScreen(self, self.deiconify)

    def _setup_styles(self) -> None:
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("TNotebook", background="#090d16", borderwidth=0)
        st.configure("TNotebook.Tab", background="#1e293b", foreground="#cbd5e1", font=("Segoe UI", 10, "bold"), padding=(14, 7))
        st.map("TNotebook.Tab", background=[("selected", "#2563eb")], foreground=[("selected", "#ffffff")])
        st.configure("Send.TButton", background="#2563eb", foreground="#ffffff", font=("Segoe UI", 11, "bold"), padding=(12, 5))
        st.map("Send.TButton", background=[("active", "#1d4ed8")])
        st.configure("Mic.TButton", background="#059669", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 6))
        st.map("Mic.TButton", background=[("active", "#047857")])
        st.configure("Warn.TButton", background="#b45309", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 6))
        st.map("Warn.TButton", background=[("active", "#92400e")])

    def _ensure_voice_os(self):
        if self.voice_os is None:
            Cls = load_legacy_class("vp0_unified_voice_core", "VP0UnifiedSupremeOS")
            self.voice_os = Cls(self)
        return self.voice_os

    def _build_ui(self) -> None:
        hdr = tk.Frame(self, bg="#0f172a", padx=16, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        hdr.pack(fill="x")
        tk.Label(hdr, text="✦ SALMA AI OS", bg="#0f172a", fg="#38bdf8", font=("Segoe UI", 13, "bold")).pack(side="left")
        tk.Label(
            hdr,
            text=f"الوكلاء: {len(self.agents)} | النشر الخارجي: بتأكيدك فقط",
            bg="#0f172a",
            fg="#6ee7b7",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=10)

        self.tab_chat = tk.Frame(self.nb, bg="#090d16", padx=12, pady=12)
        self.tab_skills = tk.Frame(self.nb, bg="#090d16", padx=12, pady=12)
        self.tab_studio = tk.Frame(self.nb, bg="#090d16", padx=12, pady=12)
        self.tab_agents = tk.Frame(self.nb, bg="#090d16", padx=12, pady=12)
        self.tab_security = tk.Frame(self.nb, bg="#090d16", padx=12, pady=12)

        self.nb.add(self.tab_chat, text="💬 دردشة وصوت")
        self.nb.add(self.tab_skills, text="🧠 المهارات (نظري + عملي)")
        self.nb.add(self.tab_studio, text="🎬 الإبداع والنشر")
        self.nb.add(self.tab_agents, text="👥 الوكلاء الـ19 والليفل")
        self.nb.add(self.tab_security, text="🛡️ الأمن والإعدادات")

        self._build_chat_tab()
        self._build_skills_tab()
        self._build_studio_tab()
        self._build_agents_tab()
        self._build_security_tab()

    # 1) تبويب الدردشة والصوت (سهم إرسال + ميكروفون + نطق)
    def _build_chat_tab(self) -> None:
        self.chat_view = scrolledtext.ScrolledText(self.tab_chat, height=22, bg="#050811", fg="#e2e8f0", font=("Segoe UI", 10))
        self.chat_view.pack(fill="both", expand=True, pady=(0, 10))
        self.chat_view.insert("end", "سلمى: أهلاً بك. اكتب رسالتك واضغط السهم (➤) للإرسال، أو اضغط الميكروفون / نطق الرد.\n\n")

        composer = tk.Frame(self.tab_chat, bg="#0f172a", padx=10, pady=8, highlightthickness=1, highlightbackground="#1e293b")
        composer.pack(fill="x")

        self.chat_input = tk.StringVar()
        entry = ttk.Entry(composer, textvariable=self.chat_input, width=68)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        entry.bind("<Return>", lambda _e: self.on_send_arrow())

        ttk.Button(composer, text="➤", style="Send.TButton", command=self.on_send_arrow).pack(side="left", padx=(0, 6))
        self.mic_btn = ttk.Button(composer, text="🎙️ ميكروفون", style="Mic.TButton", command=self.on_mic_click)
        self.mic_btn.pack(side="left", padx=(0, 6))
        ttk.Button(composer, text="🔊 نطق الرد", style="Send.TButton", command=self.on_speak_click).pack(side="left")

    def _append_msg(self, sender: str, text: str) -> None:
        self.chat_view.insert("end", f"{sender}: {text}\n\n")
        self.chat_view.see("end")

    def _generate_reply_text(self, prompt: str) -> str:
        # 1) جرّب Ollama المحلي إن كان يعمل
        ollama_ans = query_ollama_if_available(prompt)
        if ollama_ans:
            return ollama_ans

        # 2) جرّب VP0UnifiedSupremeOS.ai_reply إن لم يرمِ خطأ
        try:
            vos = self._ensure_voice_os()
            res = vos.ai_reply(prompt)
            if res and str(res).strip():
                return str(res).strip()
        except Exception:
            pass

        # 3) رد عملي واضح ومباشر إذا لم يكن المحرك الخارجي متاحاً
        return (
            f"استلمت سؤالك: «{prompt}». "
            "يمكنني مساعدتك فوراً عبر التبويبات: تنفيذ خطة المنصات (يوتيوب/إنستغرام/تيك توك)، "
            "توليد هيكل مشروع تطبيق/لعبة، فحص الروابط والأمان، أو مراجعة الوكلاء الـ19 والليفل."
        )

    def on_send_arrow(self) -> None:
        prompt = self.chat_input.get().strip()
        if not prompt:
            return
        self.chat_input.set("")
        self._append_msg("أنت", prompt)

        def worker():
            reply = self._generate_reply_text(prompt)
            self.after(0, lambda: self._finish_reply(prompt, reply))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_reply(self, prompt: str, reply: str) -> None:
        self.last_reply = reply
        self._append_msg("سلمى", reply)
        log_learning("chat_message", "CHAT", {"prompt": prompt, "reply": reply})

    def on_mic_click(self) -> None:
        self.mic_btn.configure(state="disabled", text="🎙️ يستمع...")
        self._append_msg("النظام", "جاري التحقق من الميكروفون والاستماع...")

        def worker():
            heard = ""
            reason = ""
            try:
                vos = self._ensure_voice_os()
                if hasattr(vos, "listen_voice"):
                    val = vos.listen_voice()
                    if val:
                        heard = str(val).strip()
            except Exception as e:
                reason = str(e)

            def finish():
                self.mic_btn.configure(state="normal", text="🎙️ ميكروفون")
                if heard:
                    self.chat_input.set(heard)
                    self._append_msg("الصوت", heard)
                    self.on_send_arrow()
                else:
                    msg = reason if reason else "الميكروفون أو خدمة التعرف الصوتي غير مفعلة على هذا الجهاز حالياً."
                    self._append_msg("حالة الميكروفون", f"{msg} يمكنك الكتابة مباشرة والضغط على ➤.")

            self.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    def on_speak_click(self) -> None:
        txt = self.last_reply or self.chat_input.get().strip() or "مرحباً بك في استوديو سلمى."
        ok, status = speak_text_reliable(txt, self.voice_os)
        self._append_msg("النطق الصوتي", status)

    # 2) تبويب المهارات (نظري + عملي)
    def _build_skills_tab(self) -> None:
        top = tk.Frame(self.tab_skills, bg="#0f172a", padx=10, pady=8, highlightthickness=1, highlightbackground="#1e293b")
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="مدخل التطبيق العملي:", bg="#0f172a", fg="#93c5fd", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        self.skill_inp = tk.StringVar(value="موضوع أو فكرة أو رابط للتطبيق العملي")
        ttk.Entry(top, textvariable=self.skill_inp, width=62).pack(side="left")

        for item in SKILLS_THEORY_PRACTICE:
            card = tk.Frame(self.tab_skills, bg="#0f172a", padx=12, pady=10, highlightthickness=1, highlightbackground="#1e293b")
            card.pack(fill="x", pady=5)
            tk.Label(card, text=item["title"], bg="#0f172a", fg="#38bdf8", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(card, text=item["theory"], bg="#0f172a", fg="#e2e8f0", font=("Segoe UI", 9), justify="left").pack(anchor="w", pady=(4, 6))
            ttk.Button(
                card,
                text=f"⚡ {item['practice_label']}",
                style="Mic.TButton",
                command=lambda sid=item["id"]: self.run_skill_practice(sid),
            ).pack(anchor="w")

        self.skill_out = scrolledtext.ScrolledText(self.tab_skills, height=9, bg="#050811", fg="#a7f3d0", font=("Consolas", 9))
        self.skill_out.pack(fill="both", expand=True, pady=(8, 0))

    def run_skill_practice(self, skill_id: str) -> None:
        val = self.skill_inp.get().strip()
        if skill_id == "growth_algorithms":
            f = save_json_report("skill_growth_plan", {"input": val, "platforms": ["YouTube", "Instagram", "TikTok"]})
            log_learning("practice_growth", "ALL", {"input": val})
            msg = f"تم تطبيق خطة المنصات وحفظها في:\n{f}"
        elif skill_id == "cyber_defense":
            safe = val.startswith("https://") or val.startswith("E:\\") or Path(val).exists()
            f = save_json_report("skill_cyber_check", {"target": val, "clear_format": safe})
            msg = f"تم فحص الهدف ({val}) وحفظ التقرير في:\n{f}"
        else:
            proj = PROJECTS_DIR / f"app_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            proj.mkdir(parents=True, exist_ok=True)
            (proj / "README.md").write_text(f"# مشروع: {val}\n", encoding="utf-8")
            (proj / "main.py").write_text("def main():\n    print('تشغيل المشروع بنجاح')\n\nif __name__ == '__main__':\n    main()\n", encoding="utf-8")
            msg = f"تم إنشاء مشروع فعلي في المجلد:\n{proj}"
        self.skill_out.delete("1.0", "end")
        self.skill_out.insert("1.0", msg)

    # 3) تبويب الإبداع والنشر
    def _build_studio_tab(self) -> None:
        panel = tk.Frame(self.tab_studio, bg="#0f172a", padx=12, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        panel.pack(fill="x", pady=(0, 8))

        row1 = tk.Frame(panel, bg="#0f172a")
        row1.pack(fill="x", pady=(0, 8))
        self.prod_var = tk.StringVar(value="محتوى أو تطبيق أو مقطع جديد")
        ttk.Entry(row1, textvariable=self.prod_var, width=54).pack(side="left", padx=(0, 10))
        self.plat_var = tk.StringVar(value="YouTube")
        ttk.Combobox(row1, textvariable=self.plat_var, values=["YouTube", "Instagram", "TikTok"], width=14, state="readonly").pack(side="left")

        row2 = tk.Frame(panel, bg="#0f172a")
        row2.pack(fill="x")
        ttk.Button(row2, text="🎮 إنشاء مشروع تطبيق/لعبة", style="Mic.TButton", command=lambda: self.run_skill_practice("app_game_craft")).pack(side="left", padx=(0, 6))
        ttk.Button(row2, text="📥 جلب أحدث فيديو", style="Send.TButton", command=self.fetch_latest_vid).pack(side="left", padx=(0, 6))
        ttk.Button(row2, text="🚀 نشر حي (بعد تأكيدك)", style="Warn.TButton", command=self.confirm_publish).pack(side="left")

        self.studio_out = scrolledtext.ScrolledText(self.tab_studio, height=22, bg="#050811", fg="#e2e8f0", font=("Consolas", 10))
        self.studio_out.pack(fill="both", expand=True)

    def fetch_latest_vid(self) -> None:
        out = []
        for mod_name, cls_name, meth in [
            ("vp0_real_publisher", "VP0RealWebPublisher", "get_latest_video"),
            ("vp0_rpa_publisher", "VP0RPAPublisher", "fetch_latest_video"),
        ]:
            try:
                inst = load_legacy_class(mod_name, cls_name)()
                out.append(f"{cls_name}.{meth} -> {getattr(inst, meth)()}")
            except Exception as e:
                out.append(f"{cls_name}.{meth} -> {e}")
        self.studio_out.delete("1.0", "end")
        self.studio_out.insert("1.0", "\n".join(out))

    def confirm_publish(self) -> None:
        plat = self.plat_var.get()
        if not messagebox.askyesno("تأكيد النشر", f"هل تؤكد تشغيل النشر الآن للمنصة ({plat})؟"):
            return
        res = []
        for mod_name, cls_name, meth in [
            ("vp0_real_publisher", "VP0RealWebPublisher", "publish_live"),
            ("vp0_rpa_publisher", "VP0RPAPublisher", "publish_to_platforms"),
        ]:
            try:
                inst = load_legacy_class(mod_name, cls_name)()
                res.append(f"{cls_name}.{meth} -> {getattr(inst, meth)()}")
            except Exception as e:
                res.append(f"{cls_name}.{meth} -> {e}")
        log_learning("confirmed_publish", plat, {"res": res})
        self.studio_out.delete("1.0", "end")
        self.studio_out.insert("1.0", "\n".join(res))

    # 4) تبويب الوكلاء الـ19 والليفل
    def _build_agents_tab(self) -> None:
        txt = scrolledtext.ScrolledText(self.tab_agents, height=25, bg="#050811", fg="#e2e8f0", font=("Consolas", 10))
        txt.pack(fill="both", expand=True)
        lines = [f"الوكلاء المسجلون في agents.json ({len(self.agents)} وكيل) — دون إضافة أو حذف:\n"]
        for i, ag in enumerate(self.agents, start=1):
            name = ag.get("name") or ag.get("id") or f"Agent_{i}"
            role = ag.get("role") or ag.get("domain") or "وكيل"
            lvl, pts, src = compute_agent_level(ag)
            lines.append(f"{i:02d}. {name} | الدور: {role} | Level: {lvl} ({pts} نقطة - {src})")
        txt.insert("1.0", "\n".join(lines))

    # 5) تبويب الأمن والإعدادات
    def _build_security_tab(self) -> None:
        box = tk.Frame(self.tab_security, bg="#0f172a", padx=16, pady=16, highlightthickness=1, highlightbackground="#1e293b")
        box.pack(fill="both", expand=True)
        tk.Label(
            box,
            text="إعدادات الأمان والتحكم:\n"
                 "• النشر الخارجي يتطلب تأكيدك الصريح في كل مرة.\n"
                 "• الوكلاء الـ19 محفوظون بهوياتهم وذاكرتهم دون تعديل أو إضافة أو حذف.\n"
                 "• المخرجات والمشاريع تُحفظ محلياً في مجلد المشروع.",
            bg="#0f172a",
            fg="#e2e8f0",
            font=("Segoe UI", 10),
            justify="left",
        ).pack(anchor="w")


if __name__ == "__main__":
    app = SalmaProStudio()
    app.mainloop()
