import subprocess
from pathlib import Path

ALLOWED_APPS = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
}

BASE_SAFE_DIR = Path.home() / "Documents"

def open_app(app_key: str, dry_run: bool = True) -> str:
    cmd = ALLOWED_APPS.get(app_key)
    if not cmd:
        return f"blocked:{app_key}"
    if dry_run:
        return f"dry_run:{app_key}"
    subprocess.Popen(cmd)
    return f"opened:{app_key}"

def list_safe_files(subpath: str = "") -> list[str]:
    target = (BASE_SAFE_DIR / subpath).resolve()
    if not str(target).startswith(str(BASE_SAFE_DIR.resolve())):
        raise PermissionError("outside_safe_dir")
    return [p.name for p in target.iterdir()] if target.exists() else []
