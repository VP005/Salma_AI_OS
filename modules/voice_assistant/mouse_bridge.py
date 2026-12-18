from dataclasses import dataclass
from pathlib import Path
import os
import time

EMERGENCY_STOP_FILE = Path(os.environ.get("SALMA_MOUSE_STOP_FILE", r"E:\Salma_AI_OS_Config\mouse_emergency_stop.flag"))

@dataclass
class SafetyConfig:
    dry_run: bool = True
    fail_safe: bool = True
    min_delay: float = 0.05
    max_step_px: int = 1200

class EmergencyStopTriggered(RuntimeError):
    pass

def is_emergency_stopped() -> bool:
    if os.environ.get("SALMA_MOUSE_STOP", "").strip() in {"1", "true", "yes"}:
        return True
    return EMERGENCY_STOP_FILE.exists()

def clear_emergency_stop() -> dict:
    try:
        if EMERGENCY_STOP_FILE.exists():
            EMERGENCY_STOP_FILE.unlink()
        return {"ok": True, "stopped": False, "flag": str(EMERGENCY_STOP_FILE)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

def trigger_emergency_stop() -> dict:
    try:
        EMERGENCY_STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
        EMERGENCY_STOP_FILE.write_text("STOP\n", encoding="utf-8")
        return {"ok": True, "stopped": True, "flag": str(EMERGENCY_STOP_FILE)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

def _load_pyautogui(fail_safe: bool = True):
    try:
        import pyautogui  # type: ignore
        pyautogui.FAILSAFE = fail_safe
        return pyautogui, None
    except Exception as exc:
        return None, str(exc)

def _guard(cfg: SafetyConfig) -> None:
    if is_emergency_stopped():
        raise EmergencyStopTriggered("Emergency stop active; input blocked.")

def get_mouse_position() -> dict:
    pag, err = _load_pyautogui()
    if not pag:
        return {"ok": False, "reason": "pyautogui_unavailable", "error": err}
    pos = pag.position()
    return {"ok": True, "x": int(pos.x), "y": int(pos.y)}

def move_mouse(x: int, y: int, duration: float = 0.15, cfg: SafetyConfig | None = None) -> dict:
    cfg = cfg or SafetyConfig()
    _guard(cfg)
    action = {"action": "move", "x": int(x), "y": int(y), "duration": float(duration)}
    if cfg.dry_run:
        return {"ok": True, "dry_run": True, **action}
    pag, err = _load_pyautogui(cfg.fail_safe)
    if not pag:
        return {"ok": False, "reason": "pyautogui_unavailable", "error": err, **action}
    pag.moveTo(int(x), int(y), duration=max(0.0, float(duration)))
    time.sleep(cfg.min_delay)
    return {"ok": True, "dry_run": False, **action}

def click_mouse(button: str = "left", clicks: int = 1, cfg: SafetyConfig | None = None) -> dict:
    cfg = cfg or SafetyConfig()
    _guard(cfg)
    action = {"action": "click", "button": button, "clicks": int(clicks)}
    if cfg.dry_run:
        return {"ok": True, "dry_run": True, **action}
    pag, err = _load_pyautogui(cfg.fail_safe)
    if not pag:
        return {"ok": False, "reason": "pyautogui_unavailable", "error": err, **action}
    pag.click(button=button, clicks=max(1, int(clicks)))
    time.sleep(cfg.min_delay)
    return {"ok": True, "dry_run": False, **action}

def type_text(text: str, interval: float = 0.02, cfg: SafetyConfig | None = None) -> dict:
    cfg = cfg or SafetyConfig()
    _guard(cfg)
    action = {"action": "type", "length": len(text), "interval": float(interval)}
    if cfg.dry_run:
        return {"ok": True, "dry_run": True, **action}
    pag, err = _load_pyautogui(cfg.fail_safe)
    if not pag:
        return {"ok": False, "reason": "pyautogui_unavailable", "error": err, **action}
    pag.write(text, interval=max(0.0, float(interval)))
    time.sleep(cfg.min_delay)
    return {"ok": True, "dry_run": False, **action}

def hotkey(*keys: str, cfg: SafetyConfig | None = None) -> dict:
    cfg = cfg or SafetyConfig()
    _guard(cfg)
    clean_keys = [k.strip() for k in keys if k and k.strip()]
    action = {"action": "hotkey", "keys": clean_keys}
    if cfg.dry_run:
        return {"ok": True, "dry_run": True, **action}
    pag, err = _load_pyautogui(cfg.fail_safe)
    if not pag:
        return {"ok": False, "reason": "pyautogui_unavailable", "error": err, **action}
    pag.hotkey(*clean_keys)
    time.sleep(cfg.min_delay)
    return {"ok": True, "dry_run": False, **action}
