# -*- coding: utf-8 -*-
import json, os, subprocess, sys, threading, tkinter as tk
from tkinter import ttk

BASE = r"E:\Salma_AI_OS"
SK_FILE = os.path.join(BASE, "learned_skills.json")

CLEAN_TITLES = {
    "playbook_sync": "مزامنة خطة النشر والوصف الفرنسي",
    "media_hooks": "تشغيل خطافات تجهيز واستيراد المقاطع",
    "security_path_guard": "فحص سلامة المسارات والملفات المحلية",
    "llm_bridge": "جسر النماذج (Ollama / Gemini API)",
    "game_builder_stars": "صناعة وتطوير: لعبة صيد النجوم وتفادي الخطر",
    "game_builder_race": "صناعة وتطوير: لعبة سباق وتفادي العوائق",
    "game_builder_orbs": "صناعة وتطوير: لعبة جمع الكرات الذهبية",
    "collective_sync": "تعاون المهارات وتحديث الذاكرة المشتركة",
    "video_shorts_check": "فحص مقاطع الفيديو الجاهزة وخطط النشر",
    "path_safety_guard": "فحص سلامة المسارات والملفات المعزولة",
}

EXTRA_ACTIONS = {
    "صناعة/تطوير: لعبة صيد النجوم وتفادي الخطر [cmd]": ("cmd", "لعبة صيد النجوم وتفادي الخطر"),
    "صناعة/تطوير: لعبة سباق وتفادي العوائق [cmd]": ("cmd", "لعبة سباق وتفادي العوائق"),
    "صناعة/تطوير: لعبة جمع الكرات الذهبية [cmd]": ("cmd", "لعبة جمع الكرات الذهبية"),
    "تعاون المهارات وتحديث الذاكرة المشتركة [cmd]": ("cmd", "تشغيل دورة التعاون والمزامنة"),
    "فحص مقاطع الفيديو الجاهزة وخطط النشر [cmd]": ("cmd", "مزامنة خطة النشر والمقاطع"),
    "فحص سلامة المسارات والملفات المعزولة [cmd]": ("cmd", "فحص سلامة المسارات"),
}

def repair_skills_file():
    data = {}
    if os.path.isfile(SK_FILE):
        try:
            loaded = json.load(open(SK_FILE, encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    for sid, title in CLEAN_TITLES.items():
        if sid not in data or not isinstance(data[sid], dict):
            data[sid] = {"title": title, "kind": "builtin"}
        else:
            data[sid]["title"] = title
    with open(SK_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data

def load_choices():
    data = repair_skills_file()
    mapping = {}
    for sid, spec in data.items():
        title = spec.get("title", sid) if isinstance(spec, dict) else str(spec)
        mapping[f"{title} [{sid}]"] = ("skill_id", sid)
    for lbl, payload in EXTRA_ACTIONS.items():
        if lbl not in mapping:
            mapping[lbl] = payload
    return mapping

class SkillControlCenter(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("مركز المهارات والألعاب - Salma AI OS")
        self.geometry("820x480")
        self.choices = load_choices()

        ttk.Label(self, text="1) اختر أي مهارة أو لعبة من القائمة لتشغيلها أو تطويرها:").pack(anchor="w", padx=10, pady=(10, 4))
        top_f = ttk.Frame(self)
        top_f.pack(fill="x", padx=10)

        self.combo = ttk.Combobox(top_f, values=list(self.choices.keys()), width=74)
        if self.combo["values"]:
            self.combo.current(0)
        self.combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(top_f, text="▶ تشغيل المختار", command=self.run_selected).pack(side="left", padx=2)
        ttk.Button(top_f, text="🔄 تحديث القائمة", command=self.reload_list).pack(side="left", padx=2)

        ttk.Label(self, text="2) أو اكتب فكرة لعبة جديدة أو مهارة جديدة:").pack(anchor="w", padx=10, pady=(12, 4))
        cmd_f = ttk.Frame(self)
        cmd_f.pack(fill="x", padx=10)
        self.entry = ttk.Entry(cmd_f)
        self.entry.insert(0, "لعبة صيد النجوم وتفادي الخطر")
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(cmd_f, text="⚡ صنع / تنفيذ", command=self.run_custom).pack(side="left", padx=2)
        ttk.Button(cmd_f, text="🎮 تشغيل آخر لعبة", command=self.run_latest_game).pack(side="left", padx=2)

        ttk.Label(self, text="جميع المهارات المتاحة وسجل التنفيذ:").pack(anchor="w", padx=10, pady=(12, 4))
        self.log = tk.Text(self, height=14, wrap="word")
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._show_available()

    def _append(self, txt):
        self.log.insert("end", txt + "\n")
        self.log.see("end")

    def _show_available(self):
        self.log.delete("1.0", "end")
        self._append("المهارات والقدرات المتاحة حالياً:\n- " + "\n- ".join(self.choices.keys()) + "\n")

    def reload_list(self):
        self.choices = load_choices()
        vals = list(self.choices.keys())
        self.combo["values"] = vals
        if vals:
            self.combo.current(0)
        self._show_available()

    def _exec_payload(self, mode, val):
        def _work():
            try:
                import collective_bus, skill_evolver, skill_registry
                if mode == "skill_id":
                    res = skill_registry.run_skill(val)
                else:
                    res = skill_evolver.execute_by_request(val)
                collective_bus.publish_info("control_center", "manual_run", res)
                self.after(0, lambda r=res: self._append(f"النتيجة: {r}"))
                self.after(0, self.reload_list)
            except Exception as e:
                self.after(0, lambda err=str(e): self._append(f"تنبيه: {err}"))
        threading.Thread(target=_work, daemon=True).start()

    def run_selected(self):
        sel = self.combo.get().strip()
        if sel in self.choices:
            mode, val = self.choices[sel]
            self._append(f"تشغيل: {sel}")
            self._exec_payload(mode, val)

    def run_custom(self):
        q = self.entry.get().strip()
        if q:
            self._append(f"تنفيذ: {q}")
            self._exec_payload("cmd", q)

    def run_latest_game(self):
        gdir = os.path.join(BASE, "generated_games")
        if os.path.isdir(gdir):
            files = [os.path.join(gdir, f) for f in os.listdir(gdir) if f.endswith(".py")]
            if files:
                files.sort(key=os.path.getmtime, reverse=True)
                subprocess.Popen([sys.executable, files[0]], cwd=BASE)
                self._append(f"تم فتح اللعبة: {os.path.basename(files[0])}")
                return
        self._append("لا يوجد ملف لعبة جاهز بعد. اضغط '⚡ صنع / تنفيذ' لإنشاء لعبة أولاً.")

if __name__ == "__main__":
    SkillControlCenter().mainloop()
