import json
from pathlib import Path

DEFAULT_FLAGS = {
    "voice_assistant_enabled": True,
    "film_studio_enabled": True,
    "dry_run_default": True,
}

def load_flags(path: str = r"E:\Salma_AI_OS_Config\feature_flags.json") -> dict:
    p = Path(path)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(DEFAULT_FLAGS, indent=2), encoding="utf-8")
        return dict(DEFAULT_FLAGS)
    data = json.loads(p.read_text(encoding="utf-8"))
    return {**DEFAULT_FLAGS, **data}

def save_flags(flags: dict, path: str = r"E:\Salma_AI_OS_Config\feature_flags.json") -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    merged = {**DEFAULT_FLAGS, **flags}
    p.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    return p
