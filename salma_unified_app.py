import json, pathlib, subprocess, sys, tkinter as tk
from tkinter import ttk, filedialog, messagebox

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
AUDIT_PATH = ROOT / "audit_full_app.json"
REG_PATH = ROOT / "game_project_workspace" / "unified_skills_registry.json"
AGENTS_PATH = ROOT / "spider_learning" / "agents.json"

def load_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return default

class SalmaUnifiedApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Salma AI OS — التطبيق الموحّد الشامل")
        self.geometry("1120x720")
        self.audit = load_json(AUDIT_PATH, {"counts": {}, "categories": {}, "agents_19_integrity": {}})
        self.reg = load_json(REG_PATH, {"skills": []})
        self.agents_raw = load_json(AGENTS_PATH, [])
        self._build_header()
        self._build_tabs()

    def _build_header(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ag = self.audit.get("agents_19_integrity", {})
        status = (
            f"الوكلاء الـ19: {'سليم' if ag.get('exists') else 'مفقود'} "
            f"({ag.get('bytes', 0)}B | {ag.get('sha16', '')})  |  "
            f"النشر: manual_confirmation_required (NO PUSH)"
        )
        ttk.Label(top, text=status, font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(top, text="تحديث الجرد", command=self.reload_all).pack(side="right")

    def _build_tabs(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        self.tab_all = ttk.Frame(nb)
        self.tab_studio = ttk.Frame(nb)
        self.tab_audio = ttk.Frame(nb)
        self.tab_brains = ttk.Frame(nb)
        self.tab_skills = ttk.Frame(nb)
        self.tab_agents = ttk.Frame(nb)

        nb.add(self.tab_all, text="كل الملفات (4,726)")
        nb.add(self.tab_studio, text="استوديو الفيديو")
        nb.add(self.tab_audio, text="الصوت والكلام")
        nb.add(self.tab_brains, text="العقول والمستشارات")
        nb.add(self.tab_skills, text="المهارات (بطاقات)")
        nb.add(self.tab_agents, text="الوكلاء الـ19")

        self._setup_category_tab(self.tab_all, None)
        self._setup_category_tab(self.tab_studio, "video_studio")
        self._setup_category_tab(self.tab_audio, "audio_voice")
        self._setup_category_tab(self.tab_brains, "brains_advisors")
        self._setup_skills_tab()
        self._setup_agents_tab()

    def _setup_category_tab(self, parent, cat_key):
        bar = ttk.Frame(parent, padding=6)
        bar.pack(fill="x")
        q_var = tk.StringVar()
        ttk.Entry(bar, textvariable=q_var, width=45).pack(side="left", padx=4)

        cats = self.audit.get("categories", {})
        items = []
        if cat_key:
            items = cats.get(cat_key, [])
        else:
            for k, arr in cats.items():
                for it in arr:
                    items.append({**it, "cat": k})

        tree = ttk.Treeview(parent, columns=("cat", "path", "bytes"), show="headings", height=20)
        tree.heading("cat", text="الفئة")
        tree.heading("path", text="المسار")
        tree.heading("bytes", text="الحجم")
        tree.column("cat", width=150)
        tree.column("path", width=760)
        tree.column("bytes", width=110)
        tree.pack(fill="both", expand=True, padx=6, pady=4)

        def refresh(*_):
            q = q_var.get().strip().lower()
            tree.delete(*tree.get_children())
            shown = 0
            for it in items:
                p = it.get("path", "")
                c = it.get("cat", cat_key or "")
                if q and q not in p.lower() and q not in c.lower():
                    continue
                tree.insert("", "end", values=(c, p, it.get("bytes", 0)))
                shown += 1
                if shown >= 1500:
                    break

        q_var.trace_add("write", refresh)
        refresh()

        btns = ttk.Frame(parent, padding=6)
        btns.pack(fill="x")

        def run_selected():
            sel = tree.selection()
            if not sel:
                return
            rel = tree.item(sel[0], "values")[1]
            full = ROOT / rel
            if full.suffix.lower() == ".py":
                subprocess.Popen([sys.executable, str(full)], cwd=str(ROOT))
            else:
                subprocess.Popen(["cmd", "/c", "start", "", str(full)], cwd=str(ROOT))

        ttk.Button(btns, text="تشغيل / فتح المحدد", command=run_selected).pack(side="left", padx=4)
        if cat_key == "video_studio":
            ttk.Button(btns, text="فتح ui.html", command=lambda: subprocess.Popen(["cmd", "/c", "start", "", str(ROOT / "ui.html")], cwd=str(ROOT))).pack(side="left", padx=4)

    def _setup_skills_tab(self):
        bar = ttk.Frame(self.tab_skills, padding=6)
        bar.pack(fill="x")
        q_var = tk.StringVar()
        ttk.Entry(bar, textvariable=q_var, width=45).pack(side="left", padx=4)
        lst = tk.Listbox(self.tab_skills, height=14)
        lst.pack(fill="x", padx=6, pady=4)
        detail = tk.Text(self.tab_skills, height=12, wrap="word")
        detail.pack(fill="both", expand=True, padx=6, pady=4)

        skills = self.reg.get("skills", [])
        filtered = []

        def refresh(*_):
            nonlocal filtered
            q = q_var.get().strip().lower()
            lst.delete(0, "end")
            filtered = [s for s in skills if not q or q in json.dumps(s, ensure_ascii=False).lower()][:300]
            for s in filtered:
                title = s.get("id") or s.get("name") or "مهارة"
                src = s.get("source", "")
                lst.insert("end", f"[{src}] {title}")

        def on_sel(_):
            idx = lst.curselection()
            if not idx:
                return
            s = filtered[idx[0]]
            detail.delete("1.0", "end")
            detail.insert("end", json.dumps(s, ensure_ascii=False, indent=2))

        q_var.trace_add("write", refresh)
        lst.bind("<<ListboxSelect>>", on_sel)
        refresh()

    def _setup_agents_tab(self):
        txt = tk.Text(self.tab_agents, wrap="word")
        txt.pack(fill="both", expand=True, padx=6, pady=6)
        count = len(self.agents_raw) if isinstance(self.agents_raw, list) else len(self.agents_raw.get("agents", [])) if isinstance(self.agents_raw, dict) else 0
        txt.insert("end", f"عدد الوكلاء المسجلين: {count} (وضع قراءة فقط — ممنوع التعديل أو Push)\n\n")
        txt.insert("end", json.dumps(self.agents_raw, ensure_ascii=False, indent=2)[:15000])
        txt.configure(state="disabled")

    def reload_all(self):
        messagebox.showinfo("تحديث", "أعد تشغيل الجرد من PowerShell إذا أضفت ملفات جديدة.")

if __name__ == "__main__":
    SalmaUnifiedApp().mainloop()