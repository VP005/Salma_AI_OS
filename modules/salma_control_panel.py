from pathlib import Path
import json
import shutil
import sys
import tkinter as tk
from tkinter import ttk

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.film_studio.timeline_assembler import (
    ClipSpec,
    TimelineSpec,
    assemble_timeline,
    find_ffmpeg,
)
from modules.github_bridge import git_pull_safe, git_status
from modules.intent_router import route_command
from modules.voice_assistant.mouse_bridge import (
    EmergencyStopTriggered,
    SafetyConfig,
    clear_emergency_stop,
    is_emergency_stopped,
    move_mouse,
    trigger_emergency_stop,
)

CONFIG_PATH = Path(r"E:\Salma_AI_OS_Config\panel_state.json")
REPO_DIR = r"E:\Salma_AI_OS"
DEFAULT_CLIP = Path(r"E:\Salma_Film_Test\clip1.mp4")
DEFAULT_AUDIO = Path(r"E:\Voiceover\narration.mp3")
DEFAULT_OUT = Path(r"E:\Salma_Film_Test\assembled_output.mp4")


class SalmaControlPanel(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Salma AI OS - Control Panel")
        self.geometry("740x480")

        self.dry_run_var = tk.BooleanVar(value=True)
        self.cmd_var = tk.StringVar(value="حالة المستودع")
        self.last_routed = None

        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")

        ttk.Checkbutton(
            top,
            text="Dry-Run Mode (Safe)",
            variable=self.dry_run_var,
            command=self._save_state,
        ).pack(side="left", padx=4)
        ttk.Button(top, text="EMERGENCY STOP", command=self._stop).pack(side="left", padx=4)
        ttk.Button(top, text="Clear Stop", command=self._clear_stop).pack(side="left", padx=4)
        ttk.Button(top, text="Git Status (E:)", command=self._git_status).pack(side="left", padx=4)

        status_frame = ttk.LabelFrame(self, text="Environment Checks", padding=8)
        status_frame.pack(fill="x", padx=10, pady=4)
        self.env_label = ttk.Label(status_frame, text="")
        self.env_label.pack(anchor="w")
        self._refresh_env()

        cmd_frame = ttk.Frame(self, padding=10)
        cmd_frame.pack(fill="x")
        ttk.Entry(cmd_frame, textvariable=self.cmd_var).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ttk.Button(cmd_frame, text="Route Intent", command=self._route).pack(side="left", padx=(0, 6))
        ttk.Button(cmd_frame, text="Execute Routed", command=self._execute_routed).pack(side="left")

        self.log = tk.Text(self, height=16, wrap="word")
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._load_state()

    def _append(self, msg: str) -> None:
        self.log.insert("end", msg + "\n")
        self.log.see("end")

    def _refresh_env(self) -> None:
        git_ok = shutil.which("git") is not None
        ff_path = find_ffmpeg()
        ff_ok = ff_path is not None
        self.env_label.config(
            text=(
                f"Git: {'OK' if git_ok else 'MISSING'} | "
                f"FFmpeg: {'OK' if ff_ok else 'MISSING'} | "
                f"Stop: {is_emergency_stopped()} | "
                f"DryRun: {self.dry_run_var.get()}"
            )
        )

    def _save_state(self) -> None:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps({"dry_run": bool(self.dry_run_var.get())}, indent=2),
            encoding="utf-8",
        )
        self._refresh_env()

    def _load_state(self) -> None:
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                self.dry_run_var.set(bool(data.get("dry_run", True)))
            except Exception:
                pass
        self._refresh_env()

    def _stop(self) -> None:
        res = trigger_emergency_stop()
        self._refresh_env()
        self._append(f"STOP: {res}")

    def _clear_stop(self) -> None:
        res = clear_emergency_stop()
        self._refresh_env()
        self._append(f"CLEAR STOP: {res}")

    def _git_status(self) -> None:
        res = git_status(REPO_DIR)
        self._append(
            f"GIT: branch={res.get('branch')} changes={len(res.get('changes', []))} remotes={res.get('remotes')}"
        )

    def _route(self) -> None:
        dry = bool(self.dry_run_var.get())
        routed = route_command(self.cmd_var.get(), repo_dir=REPO_DIR, dry_run=dry)
        self.last_routed = routed
        self._append(f"ROUTE: {routed}")

    def _execute_routed(self) -> None:
        dry = bool(self.dry_run_var.get())
        routed = self.last_routed or route_command(
            self.cmd_var.get(), repo_dir=REPO_DIR, dry_run=dry
        )
        self.last_routed = routed
        params = routed.params or {}
        intent = routed.intent

        try:
            if intent == "git_status":
                self._git_status()
                return

            if intent == "git_pull":
                repo = params.get("repo_dir", REPO_DIR)
                res = git_pull_safe(repo, dry_run=dry)
                self._append(f"EXEC git_pull_safe(dry_run={dry}): {res}")
                return

            if intent == "assemble_timeline":
                clips = [ClipSpec(str(DEFAULT_CLIP), speed=1.0, fade_in=0.25)]
                audio = str(DEFAULT_AUDIO) if DEFAULT_AUDIO.exists() else None
                spec = TimelineSpec(
                    clips=clips,
                    audio_path=audio,
                    output_path=str(DEFAULT_OUT),
                )
                if not dry and not DEFAULT_CLIP.exists():
                    self._append(f"EXEC assemble_timeline BLOCKED: missing clip {DEFAULT_CLIP}")
                    return
                res = assemble_timeline(spec, dry_run=dry)
                summary = {
                    "ok": res.get("ok"),
                    "dry_run": res.get("dry_run"),
                    "ffmpeg_found": res.get("ffmpeg_found"),
                    "reason": res.get("reason"),
                    "output_path": res.get("output_path"),
                }
                self._append(f"EXEC assemble_timeline(dry_run={dry}): {summary}")
                return

            if intent == "mouse_move":
                x = int(params.get("x", 500))
                y = int(params.get("y", 300))
                cfg = SafetyConfig(dry_run=dry, fail_safe=True)
                res = move_mouse(x, y, duration=0.15, cfg=cfg)
                self._append(f"EXEC move_mouse(dry_run={dry}): {res}")
                return

            if intent == "emergency_stop":
                self._stop()
                return

            self._append(f"EXEC SKIPPED: unsupported intent '{intent}' (dry_run={dry})")
        except EmergencyStopTriggered as exc:
            self._refresh_env()
            self._append(f"EXEC BLOCKED (EMERGENCY STOP): {exc}")
        except Exception as exc:
            self._append(f"EXEC ERROR: {exc}")


if __name__ == "__main__":
    SalmaControlPanel().mainloop()
