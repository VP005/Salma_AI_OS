import datetime, json, os, subprocess, threading, time, tkinter as tk
from tkinter import ttk

BASE_DIR = r"E:\Salma_AI_OS"
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")

def _read_txt(path):
    if not os.path.isfile(path):
        return ""
    for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as fh:
                return fh.read()
        except Exception:
            continue
    return ""

def _load_json(path):
    raw = _read_txt(path)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}

class SalmaDesktopStudioPanel(ttk.LabelFrame):
    def __init__(self, master, **kw):
        super().__init__(master, text="Salma GTA 6 Studio & Playbook (Desktop)", **kw)
        self.guides = {"pb": "", "kit": ""}
        self.auto_running = False
        self._build_ui()
        self.refresh_data()

    def _build_ui(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=6, pady=4)
        ttk.Button(top, text="نسخ الوصف الفرنسي", command=self.copy_desc).pack(side="left", padx=2)
        ttk.Button(top, text="تحديث البيانات", command=self.refresh_data).pack(side="left", padx=2)
        self.win_lbl = ttk.Label(top, text="")
        self.win_lbl.pack(side="right", padx=4)

        self.desc_box = tk.Text(self, height=3, wrap="word")
        self.desc_box.pack(fill="x", padx=6, pady=2)

        tabs = ttk.Frame(self)
        tabs.pack(fill="x", padx=6, pady=(4, 0))
        ttk.Button(tabs, text="pro_creator_playbook.txt", command=lambda: self.show_guide("pb")).pack(side="left", padx=2)
        ttk.Button(tabs, text="gta6_publish_kit.txt", command=lambda: self.show_guide("kit")).pack(side="left", padx=2)

        self.guide_box = tk.Text(self, height=5, wrap="word")
        self.guide_box.pack(fill="x", padx=6, pady=2)

        clips_row = ttk.Frame(self)
        clips_row.pack(fill="x", padx=6, pady=(2, 6))
        self.clip_combo = ttk.Combobox(clips_row, state="readonly", width=48)
        self.clip_combo.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(clips_row, text="فتح المقطع", command=self.open_selected_clip).pack(side="left")

    def show_guide(self, key):
        self.guide_box.delete("1.0", "end")
        self.guide_box.insert("1.0", self.guides.get(key, ""))

    def copy_desc(self):
        txt = self.desc_box.get("1.0", "end").strip()
        self.clipboard_clear()
        self.clipboard_append(txt)

    def refresh_data(self):
        plan = _load_json(os.path.join(BASE_DIR, "publish_plan.json"))
        pb = _load_json(os.path.join(BASE_DIR, "pro_creator_playbook.json"))
        item = (plan.get("items") or [{}])[0] if isinstance(plan.get("items"), list) else {}
        desc = pb.get("ready_fr_description") or ((item.get("tiktok") or {}).get("description")) or ""
        self.desc_box.delete("1.0", "end")
        self.desc_box.insert("1.0", desc)

        wins = pb.get("best_posting_windows") or ["12:00 - 13:30", "18:00 - 20:30", "21:30 - 23:30"]
        self.win_lbl.config(text=" | ".join(str(w) for w in wins))

        self.guides["pb"] = _read_txt(os.path.join(BASE_DIR, "pro_creator_playbook.txt"))
        self.guides["kit"] = _read_txt(os.path.join(BASE_DIR, "gta6_publish_kit.txt"))
        self.show_guide("pb")

        clips = []
        if os.path.isdir(READY_DIR):
            for f in sorted(os.listdir(READY_DIR), key=lambda x: os.path.getmtime(os.path.join(READY_DIR, x)), reverse=True):
                if f.lower().endswith(".mp4"):
                    clips.append(f)
        self.clip_combo["values"] = clips
        if clips:
            self.clip_combo.current(0)

    def open_selected_clip(self):
        name = os.path.basename(self.clip_combo.get().strip())
        if not name or not name.lower().endswith(".mp4"):
            return
        base_real = os.path.realpath(READY_DIR)
        full_real = os.path.realpath(os.path.join(READY_DIR, name))
        if os.path.commonpath([base_real, full_real]) == base_real and os.path.isfile(full_real):
            os.startfile(full_real)

    def toggle_auto(self):
        self.auto_running = not self.auto_running
        self.auto_btn.config(text="????? ??????: ????" if self.auto_running else "????? ??????: ?????")
        if self.auto_running:
            threading.Thread(target=self._auto_loop, daemon=True).start()

    def _run_safe_hooks(self):
        parts = []
        try:
            import collective_bus
            res = collective_bus.run_collaborative_cycle()
            for k, v in res.items():
                parts.append(f"{k}:{v}")
        except Exception:
            for mod_name, fn_name in [("auto_import_clips", "main"), ("highlight_pipeline", "main"), ("studio_engine", "main")]:
                try:
                    mod = __import__(mod_name)
                    fn = getattr(mod, fn_name, None)
                    if callable(fn):
                        fn()
                        parts.append(mod_name)
                except Exception:
                    pass
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        summary = " | ".join(parts) if parts else "????? ???????? ???"
        try:
            self.after(0, lambda s=summary, t=ts: self.status_lbl.config(text=f"??? ???? [{t}]: {s}"))
        except Exception:
            pass

    def _auto_loop(self):
        while self.auto_running:
            try:
                self._run_safe_hooks()
                self.after(0, self.refresh_data)
            except Exception:
                pass
            for _ in range(30):
                if not self.auto_running:
                    break
                time.sleep(1)

    def run_skill_command(self):
        q = self.cmd_entry.get().strip()
        if not q:
            return
        def _worker():
            try:
                import skill_evolver, collective_bus
                out = skill_evolver.execute_by_request(q)
                collective_bus.publish_info("desktop_panel", f"cmd:{q[:32]}", out)
                msg = f"?????: {out}"
            except Exception as e:
                msg = f"?????: {e}"
            try:
                self.after(0, lambda m=msg: self.status_lbl.config(text=m[:95]))
                self.after(0, self.refresh_data)
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def _build_sections_hub(self):
        try:
            nb = ttk.Notebook(self)
            nb.pack(side="top", fill="both", expand=True, padx=4, pady=4, before=self.winfo_children()[0])

            # 1) ??? ??????? ?????? ???????
            tab_games = ttk.Frame(nb)
            nb.add(tab_games, text="?? ??????? ????????")

            ttk.Label(tab_games, text="???? ???? ?????? ?? ???? ?? ???? ???? ???????? ?? ??? ???????:").pack(anchor="w", padx=6, pady=(6, 2))
            g_row = ttk.Frame(tab_games)
            g_row.pack(fill="x", padx=6, pady=4)
            self.game_entry = ttk.Entry(g_row, width=44)
            self.game_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
            self.game_entry.bind("<Return>", lambda _e: self.create_or_evolve_game_ui())
            ttk.Button(g_row, text="?? ???? / ???? ??????", command=self.create_or_evolve_game_ui).pack(side="left", padx=2)
            ttk.Button(g_row, text="? ????? ??? ????", command=self.launch_last_game_ui).pack(side="left", padx=2)

            presets = ttk.LabelFrame(tab_games, text="????? ????? ????? ????? ???????? ?????")
            presets.pack(fill="x", padx=6, pady=6)
            for label_txt, cmd_txt in [
                ("???/?????: ???? ??? ?????? ?????? ?????", "???? ??? ?????? ?????? ?????"),
                ("???/?????: ???? ???? ?????? ???????", "???? ???? ?????? ???????"),
                ("???/?????: ???? ??? ?????? ???????", "???? ??? ?????? ???????"),
            ]:
                ttk.Button(
                    presets,
                    text=label_txt,
                    command=lambda c=cmd_txt: self._fill_and_run_game(c),
                ).pack(side="left", padx=4, pady=4)

            self.last_game_lbl = ttk.Label(tab_games, text="??? ????: ?? ????? ???? ???")
            self.last_game_lbl.pack(anchor="w", padx=6, pady=4)

            # 2) ??? ????? ?????????? ??????
            tab_vid = ttk.Frame(nb)
            nb.add(tab_vid, text="?? ????? ??????????")
            ttk.Label(tab_vid, text="????? ????? videos\ready_shorts ?????? ?????? ????? ???????:").pack(anchor="w", padx=6, pady=6)
            ttk.Button(tab_vid, text="?? ????? ??????? ??????", command=self.refresh_data).pack(side="left", padx=6, pady=4)
            ttk.Button(tab_vid, text="? ????? ???? ???????? ????????", command=self._run_safe_hooks).pack(side="left", padx=4, pady=4)

            # 3) ??? ??????? ?????? ?????????
            tab_learn = ttk.Frame(nb)
            nb.add(tab_learn, text="?? ??????? ??????")
            ttk.Label(tab_learn, text="?????? ???????? ??????? ??????? ??????? ????????:").pack(anchor="w", padx=6, pady=6)
            ttk.Button(tab_learn, text="?? ??? ??????? ?????? ?????", command=self.discover_new_skills_now).pack(side="left", padx=6, pady=4)
            ttk.Button(tab_learn, text="?? ????? ??????? ????????", command=self.toggle_auto).pack(side="left", padx=4, pady=4)

            # 4) ??? ?????? ??? ?????? ??????
            tab_cap = ttk.Frame(nb)
            nb.add(tab_cap, text="?? ?????? ??? ?????? ??????")
            caps = [
                ("?? ??? ?????? ????? Tkinter ????? ???? ???? ???????", "???? ?????? ?????? ???????"),
                ("?? ?????? ????? ????? ?? ?? ??? ?? ????", "?????? ??? ????? ?????? ???????"),
                ("?? ??? ????? ???????? ???? ????? ????? ????????", "??? ????? ???????? ???????? ???????"),
                ("?? ??? ?????? ????????? ??? ???????? ??? ??????? ????????", "????? ?????? ????? ???????? ???????"),
            ]
            for desc, sample_cmd in caps:
                r = ttk.Frame(tab_cap)
                r.pack(fill="x", padx=6, pady=3)
                ttk.Label(r, text=desc).pack(side="left", padx=4)
                ttk.Button(
                    r,
                    text="???? ????",
                    command=lambda sc=sample_cmd: self._send_to_cmd_and_run(sc),
                ).pack(side="right", padx=4)
        except Exception as e:
            print("Sections hub notice:", e)

    def _fill_and_run_game(self, cmd_text):
        try:
            self.game_entry.delete(0, "end")
            self.game_entry.insert(0, cmd_text)
        except Exception:
            pass
        self.create_or_evolve_game_ui()

    def _send_to_cmd_and_run(self, cmd_text):
        try:
            self.cmd_entry.delete(0, "end")
            self.cmd_entry.insert(0, cmd_text)
        except Exception:
            pass
        self.run_skill_command()

    def create_or_evolve_game_ui(self):
        q = ""
        try:
            q = self.game_entry.get().strip()
        except Exception:
            q = ""
        if not q:
            q = "???? ??? ?????? ?????? ?????"
        if not (q.lower().startswith("????") or q.lower().startswith("game")):
            q = f"???? {q}"

        def _worker():
            try:
                import skill_evolver, collective_bus
                out = skill_evolver.execute_by_request(q)
                collective_bus.publish_info("games_tab", "last_game_action", out)
                g_info = out.get("game") if isinstance(out, dict) else {}
                g_path = g_info.get("game_file", "") if isinstance(g_info, dict) else ""
                lvl = g_info.get("level", "") if isinstance(g_info, dict) else ""
                if g_path:
                    self._last_generated_game = g_path
                msg = f"?? ?????/????? ?????? (????? {lvl}): {os.path.basename(g_path)}" if g_path else f"???????: {out}"
            except Exception as e:
                msg = f"????? ??????: {e}"
            try:
                self.after(0, lambda m=msg: self.last_game_lbl.config(text=m))
                self.after(0, lambda m=msg: self.status_lbl.config(text=m[:95]))
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def launch_last_game_ui(self):
        g_path = getattr(self, "_last_generated_game", "")
        if not g_path or not os.path.isfile(g_path):
            games_dir = r"E:\Salma_AI_OS\generated_games"
            if os.path.isdir(games_dir):
                pys = [
                    os.path.join(games_dir, f)
                    for f in os.listdir(games_dir)
                    if f.endswith(".py")
                ]
                if pys:
                    pys.sort(key=os.path.getmtime, reverse=True)
                    g_path = pys[0]
        if g_path and os.path.isfile(g_path):
            subprocess.Popen([sys.executable, g_path], cwd=r"E:\Salma_AI_OS")
            try:
                self.last_game_lbl.config(text=f"?? ????? ??????: {os.path.basename(g_path)}")
            except Exception:
                pass
        else:
            try:
                self.last_game_lbl.config(text="?? ???? ??? ???? ???? ??? - ???? ???? ?????")
            except Exception:
                pass
