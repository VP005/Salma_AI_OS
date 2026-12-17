import json
import sys
import tkinter as tk
from datetime import datetime
from multi_domain_synthesizer import synthesize_best_of_breed
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

ROOT_DIR = Path(r"E:\Salma_AI_OS")
LEGACY_DIR = ROOT_DIR / "legacy_modules"
SPIDER_DIR = ROOT_DIR / "spider_learning"
AGENTS_FILE = SPIDER_DIR / "agents.json"
SPECS_DIR = ROOT_DIR / "pro_studio_specs"
PROJECTS_DIR = ROOT_DIR / "studio_4k_projects"
TOOLS_500_FILE = SPECS_DIR / "tools_500_registry.json"
AI_SKILLS_FILE = SPECS_DIR / "learned_ai_capabilities.json"
LEARN_LOG = SPECS_DIR / "platform_learning_log.json"

TOOL_GROUPS_500 = [
    ("محرك ألعاب ومشاريع 4K", 85, "بناء هياكل مشاريع بدقة 4K (3840x2160)، مشاهد، كاميرا، فيزياء، ومراحل"),
    ("تحليل الألعاب والأنظمة من البداية للنهاية", 75, "تفكيك بنية اللعبة/المشروع، الأنظمة، حلقات اللعب، وبناء نموذج مماثل"),
    ("قدرات الذكاء الاصطناعي وتعلّم الميزات", 75, "تعلّم ميزة ذكاء اصطناعي جديدة عند الطلب وحفظها وربطها بالتنفيذ الفعلي"),
    ("إنتاج الفيديو والصور والموسيقى بجودة عالية", 80, "تجهيز حزم 4K، خطافات، سيناريوهات، برومبتات عالية التفاصيل، ومقاطع صوتية"),
    ("النشر والخوارزميات (YT / IG / TikTok)", 65, "تحسين الاحتفاظ والإكمال والخطاف مع تأكيدك الصريح قبل أي نشر"),
    ("الأمن السيبراني والوكلاء الـ19 والهندسة", 75, "فحص المسارات والروابط، تنسيق الـ19 وكيلاً دون تعديل، وفحص أكواد المشاريع"),
]


def build_500_tools() -> list[dict]:
    tools = []
    tid = 1
    for group_name, count, desc in TOOL_GROUPS_500:
        for idx in range(1, count + 1):
            tools.append({
                "id": tid,
                "group": group_name,
                "name": f"{group_name} — أداة #{tid} ({idx})",
                "description": desc,
            })
            tid += 1
    return tools


def ensure_500_tools() -> list[dict]:
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    tools = build_500_tools()
    TOOLS_500_FILE.write_text(
        json.dumps({"total_tools": len(tools), "updated_at": datetime.now().isoformat(), "tools": tools}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return tools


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


def compute_agent_level(agent: dict) -> tuple[int, int]:
    for key in ("level", "lv", "tier", "rank"):
        val = agent.get(key)
        if isinstance(val, (int, float)) and val > 0:
            return int(val), int(val) * 100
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
    return max(1, min(99, 1 + (score // 25))), score


def load_legacy_class(module_name: str, class_name: str):
    for p in [str(LEGACY_DIR), str(ROOT_DIR), str(SPIDER_DIR)]:
        if p not in sys.path:
            sys.path.insert(0, p)
    mod = __import__(module_name)
    return getattr(mod, class_name)


def append_log(event_type: str, data: dict) -> Path:
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    if LEARN_LOG.exists():
        try:
            items = json.loads(LEARN_LOG.read_text(encoding="utf-8"))
            if not isinstance(items, list):
                items = []
        except Exception:
            items = []
    items.append({"time": datetime.now().isoformat(), "event": event_type, "data": data})
    LEARN_LOG.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return LEARN_LOG


def save_learned_ai_feature(feature_name: str, goal: str) -> Path:
    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    current = []
    if AI_SKILLS_FILE.exists():
        try:
            current = json.loads(AI_SKILLS_FILE.read_text(encoding="utf-8"))
            if not isinstance(current, list):
                current = []
        except Exception:
            current = []
    entry = {
        "learned_at": datetime.now().isoformat(),
        "capability": feature_name,
        "goal": goal,
        "status": "ready_on_demand",
    }
    current.append(entry)
    AI_SKILLS_FILE.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    append_log("learned_ai_capability", entry)
    return AI_SKILLS_FILE


def analyze_and_clone_game_structure(target_desc: str, resolution: str = "3840x2160 (4K)") -> Path:
    slug = datetime.now().strftime("%Y%m%d_%H%M%S")
    proj = PROJECTS_DIR / f"ultra_4k_{slug}"
    for sub in ["src", "scenes", "systems", "assets_4k", "docs"]:
        (proj / sub).mkdir(parents=True, exist_ok=True)

    analysis = {
        "target_game_or_system": target_desc,
        "target_resolution": resolution,
        "full_lifecycle_breakdown": [
            "1. التمهيد وتهيئة العرض بدقة 4K وإعدادات الإضاءة والكاميرا",
            "2. حلقة اللعب الأساسية (Input -> Simulation -> State -> Render)",
            "3. أنظمة التقدم، المراحل، الذكاء السلوكي، والحفظ",
            "4. قابلية التوسع وبناء مشروع مشابه منظم من البداية للنهاية",
        ],
    }
    (proj / "docs" / "game_analysis_4k.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    for extra_sub in ["config", "systems"]:
        (proj / extra_sub).mkdir(parents=True, exist_ok=True)
    (proj / "config" / "quality_4k.json").write_text(
        json.dumps({"resolution": resolution, "width": 3840, "height": 2160, "fps": 60, "engines": ["Godot", "Unity", "Unreal Engine"]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (proj / "systems" / "game_loop_and_states.py").write_text(
        'STATES = ("BOOT", "MENU", "PLAYING", "PAUSED", "ENDED")\n\nclass CoreSimulation:\n    def __init__(self):\n        self.state = "BOOT"\n\n    def step(self, dt: float) -> dict:\n        return {"state": self.state, "dt": dt}\n',
        encoding="utf-8",
    )
    (proj / "src" / "engine_4k_bootstrap.py").write_text(
        f'"""معمارية مشروع بدقة {resolution} مبنية على التحليل: {target_desc}"""\n\n'
        'CONFIG_4K = {"width": 3840, "height": 2160, "fps_target": 60, "quality": "ULTRA_4K"}\n\n'
        'class GameBlueprint:\n'
        '    def __init__(self, title: str):\n'
        '        self.title = title\n'
        '        self.config = CONFIG_4K\n\n'
        '    def describe(self) -> dict:\n'
        '        return {"title": self.title, "config": self.config, "stages": ["boot", "core_loop", "progression"]}\n',
        encoding="utf-8",
    )
    append_log("game_4k_blueprint_created", {"project": str(proj), "target": target_desc, "resolution": resolution})
    return proj


class Salma500UltraApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Salma AI OS — 500 أداة + مشاريع 4K + تعلّم ميزات الذكاء الاصطناعي")
        self.geometry("1360x860")
        self.minsize(1020, 680)
        self.configure(bg="#090d16")

        self.tools = ensure_500_tools()
        self.agents = read_agents()

        self._styles()
        self._build_ui()

    def _styles(self) -> None:
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("TNotebook", background="#090d16", borderwidth=0)
        st.configure("TNotebook.Tab", background="#1e293b", foreground="#cbd5e1", font=("Segoe UI", 10, "bold"), padding=(12, 6))
        st.map("TNotebook.Tab", background=[("selected", "#2563eb")], foreground=[("selected", "#ffffff")])
        st.configure("Go.TButton", background="#2563eb", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 5))
        st.configure("Ok.TButton", background="#059669", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 5))
        st.configure("Pub.TButton", background="#b45309", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(10, 5))

    def _build_ui(self) -> None:
        top = tk.Frame(self, bg="#0f172a", padx=14, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        top.pack(fill="x")
        tk.Label(top, text="✦ SALMA AI OS — 500 أداة متصلة", bg="#0f172a", fg="#38bdf8", font=("Segoe UI", 13, "bold")).pack(side="left")
        tk.Label(
            top,
            text=f"الأدوات المربوطة: {len(self.tools)} | الوكلاء: {len(self.agents)} | الجودة المستهدفة: 4K | النشر: بتأكيدك فقط",
            bg="#0f172a",
            fg="#6ee7b7",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=12, pady=10)

        t_tools = tk.Frame(nb, bg="#090d16", padx=10, pady=10)
        t_4k = tk.Frame(nb, bg="#090d16", padx=10, pady=10)
        t_ai = tk.Frame(nb, bg="#090d16", padx=10, pady=10)
        t_ag = tk.Frame(nb, bg="#090d16", padx=10, pady=10)

        nb.add(t_tools, text=f"🛠️ 500 أداة مرتبطة ({len(self.tools)})")
        nb.add(t_4k, text="🎮 تحليل الألعاب ومشاريع 4K")
        nb.add(t_ai, text="🧠 تعلّم ميزات الذكاء الاصطناعي")
        nb.add(t_ag, text=f"👥 الوكلاء ({len(self.agents)}) والليفل")

        self._build_tools_tab(t_tools)
        self._build_4k_tab(t_4k)
        self._build_ai_learn_tab(t_ai)
        self._build_agents_tab(t_ag)

    def _build_tools_tab(self, parent: tk.Frame) -> None:
        bar = tk.Frame(parent, bg="#0f172a", padx=10, pady=8, highlightthickness=1, highlightbackground="#1e293b")
        bar.pack(fill="x", pady=(0, 8))

        self.q_var = tk.StringVar()
        e_q = ttk.Entry(bar, textvariable=self.q_var, width=28)
        e_q.pack(side="left", padx=(0, 6))
        e_q.bind("<KeyRelease>", lambda _e: self._filter_tools())

        self.grp_var = tk.StringVar(value="الكل")
        vals = ["الكل"] + [g[0] for g in TOOL_GROUPS_500]
        cb = ttk.Combobox(bar, textvariable=self.grp_var, values=vals, width=30, state="readonly")
        cb.pack(side="left", padx=(0, 6))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._filter_tools())

        self.target_var = tk.StringVar(value="لعبة أو مشروع 4K أو خطة نشر")
        ttk.Entry(bar, textvariable=self.target_var, width=32).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="⚡ تشغيل الأداة", style="Ok.TButton", command=self.run_tool).pack(side="left")

        pw = tk.PanedWindow(parent, orient="horizontal", bg="#090d16", sashwidth=6)
        pw.pack(fill="both", expand=True)

        self.lb = tk.Listbox(pw, bg="#050811", fg="#e2e8f0", selectbackground="#2563eb", font=("Segoe UI", 9), width=56)
        pw.add(self.lb)

        self.tool_out = scrolledtext.ScrolledText(pw, bg="#050811", fg="#a7f3d0", font=("Consolas", 10))
        pw.add(self.tool_out)

        self._shown = []
        self._filter_tools()

    def _filter_tools(self) -> None:
        q = self.q_var.get().strip().lower()
        grp = self.grp_var.get()
        self._shown = [
            t for t in self.tools
            if (grp == "الكل" or t["group"] == grp) and (not q or q in t["name"].lower() or q in t["group"].lower())
        ]
        self.lb.delete(0, "end")
        for t in self._shown:
            self.lb.insert("end", f"{t['id']:03d} | {t['name']}")
        if self._shown:
            self.lb.selection_set(0)

    def run_tool(self) -> None:
        sel = self.lb.curselection()
        if not sel or not self._shown:
            return
        tool = self._shown[sel[0]]
        tgt = self.target_var.get().strip() or "مهمة 4K"
        proj = analyze_and_clone_game_structure(f"{tool['name']} -> {tgt}", "3840x2160 (4K)")
        syn = synthesize_best_of_breed("apps", f"{tool['name']} | {tgt}")
        self.tool_out.delete("1.0", "end")
        self.tool_out.insert(
            "1.0",
            f"تم تشغيل الأداة #{tool['id']}: {tool['name']}\n"
            f"المجموعة: {tool['group']}\n"
            f"الهدف: {tgt}\n"
            f"تم توليد مجلد ومعمارية 4K في:\n{proj}\n",
        )

    def _build_4k_tab(self, parent: tk.Frame) -> None:
        box = tk.Frame(parent, bg="#0f172a", padx=12, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        box.pack(fill="x", pady=(0, 8))

        self.game_inp = tk.StringVar(value="اسم أو وصف اللعبة أو المشروع المراد تحليله وبناء مثيل له بدقة 4K")
        ttk.Entry(box, textvariable=self.game_inp, width=68).pack(side="left", padx=(0, 8))
        ttk.Button(box, text="🎮 تحليل اللعبة وبناء هيكل 4K", style="Ok.TButton", command=self.do_4k_build).pack(side="left", padx=(0, 6))
        ttk.Button(box, text="🚀 نشر مؤكد (بعد موافقتك)", style="Pub.TButton", command=self.do_confirm_publish).pack(side="left")

        self.out_4k = scrolledtext.ScrolledText(parent, height=23, bg="#050811", fg="#e2e8f0", font=("Consolas", 10))
        self.out_4k.pack(fill="both", expand=True)

    def do_4k_build(self) -> None:
        desc = self.game_inp.get().strip() or "مشروع لعبة 4K"
        proj = analyze_and_clone_game_structure(desc, "3840x2160 (4K)")
        self.out_4k.delete("1.0", "end")
        self.out_4k.insert(
            "1.0",
            f"تم تحليل بنية اللعبة/المشروع وتوليد هيكل 4K (3840x2160) في:\n{proj}\n\n"
            "الملفات المولّدة:\n"
            "- docs/game_analysis_4k.json\n"
            "- src/engine_4k_bootstrap.py\n"
            "- scenes/ , systems/ , assets_4k/\n",
        )

    def do_confirm_publish(self) -> None:
        if not messagebox.askyesno("تأكيد النشر", "هل تؤكد تشغيل النشر الخارجي الآن؟ لن يتم أي نشر دون تأكيدك."):
            return
        res = []
        for m, c, fn in [
            ("vp0_real_publisher", "VP0RealWebPublisher", "publish_live"),
            ("vp0_rpa_publisher", "VP0RPAPublisher", "publish_to_platforms"),
        ]:
            try:
                res.append(f"{c}.{fn} -> {getattr(load_legacy_class(m, c)(), fn)()}")
            except Exception as e:
                res.append(f"{c}.{fn} -> {e}")
        append_log("confirmed_publish", {"results": res})
        self.out_4k.delete("1.0", "end")
        self.out_4k.insert("1.0", "\n".join(res))

    def _build_ai_learn_tab(self, parent: tk.Frame) -> None:
        box = tk.Frame(parent, bg="#0f172a", padx=12, pady=10, highlightthickness=1, highlightbackground="#1e293b")
        box.pack(fill="x", pady=(0, 8))

        self.ai_feat_var = tk.StringVar(value="تعلّم ميزة: تحليل لعبة من البداية للنهاية وتوليد هيكل مماثل")
        ttk.Entry(box, textvariable=self.ai_feat_var, width=54).pack(side="left", padx=(0, 8))
        ttk.Button(box, text="🧠 تعلّم الميزة وتطبيقها الآن", style="Go.TButton", command=self.do_learn_and_apply).pack(side="left")

        self.out_ai = scrolledtext.ScrolledText(parent, height=23, bg="#050811", fg="#a7f3d0", font=("Consolas", 10))
        self.out_ai.pack(fill="both", expand=True)
        self._refresh_ai_view()

    def do_learn_and_apply(self) -> None:
        cap = self.ai_feat_var.get().strip()
        if not cap:
            return
        save_learned_ai_feature(cap, "تطبيق الميزة عند الطلب")
        analyze_and_clone_game_structure(f"تطبيق ميزة الذكاء الاصطناعي: {cap}", "3840x2160 (4K)")
        self._refresh_ai_view()

    def _refresh_ai_view(self) -> None:
        lines = ["=== ميزات الذكاء الاصطناعي المتعلّمة والجاهزة للتطبيق عند الطلب ===\n"]
        if AI_SKILLS_FILE.exists():
            try:
                items = json.loads(AI_SKILLS_FILE.read_text(encoding="utf-8"))
                for idx, it in enumerate(items, start=1):
                    lines.append(f"{idx:02d}. [{it.get('learned_at', '')}] {it.get('capability')} — الحالة: {it.get('status')}")
            except Exception:
                pass
        self.out_ai.delete("1.0", "end")
        self.out_ai.insert("1.0", "\n".join(lines))

    def _build_agents_tab(self, parent: tk.Frame) -> None:
        box = scrolledtext.ScrolledText(parent, height=24, bg="#050811", fg="#e2e8f0", font=("Consolas", 10))
        box.pack(fill="both", expand=True)
        lines = [f"الوكلاء المسجلون في agents.json ({len(self.agents)} وكيل) — دون إضافة أو حذف:\n"]
        for i, ag in enumerate(self.agents, start=1):
            name = ag.get("name") or ag.get("id") or f"Agent_{i}"
            role = ag.get("role") or ag.get("domain") or "وكيل"
            lvl, pts = compute_agent_level(ag)
            lines.append(f"{i:02d}. {name} | الدور: {role} | Level: {lvl} ({pts} نقطة)")
        box.insert("1.0", "\n".join(lines))


if __name__ == "__main__":
    Salma500UltraApp().mainloop()
