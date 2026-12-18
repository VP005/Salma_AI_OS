from __future__ import annotations

import ast
import json
import pathlib
import sys
from pathlib import PureWindowsPath

ROOT = pathlib.Path(__file__).resolve().parents[2]
GAPS_FILE = ROOT / ".github" / "salma_missing_gaps.json"
CAP_FILE = ROOT / "config" / "studio_capabilities.json"
WORKSPACE_FILE = ROOT / "Clean_Core" / "workspace_env.json"
ACTIVE_SOURCE_DIRS = ("Clean_Core", "core", "api", "modules/video_studio")
WORKSPACE_PATH_KEYS = (
    "workspace_root",
    "outputs_dir",
    "generated_video_dir",
    "project_dir",
    "temp_dir",
    "cache_dir",
    "models_dir",
)


def _validate_workspace_paths(data: dict, source: pathlib.Path) -> list[str]:
    errors = []
    for key in WORKSPACE_PATH_KEYS:
        value = data.get(key)
        if isinstance(value, str) and PureWindowsPath(value).drive.lower() in {"c:", "d:"}:
            errors.append(f"{source.name} sets {key} on a forbidden drive: {value}")
    return errors


def main() -> int:
    errors: list[str] = []
    if not GAPS_FILE.is_file():
        errors.append(f"Missing {GAPS_FILE}")
    if CAP_FILE.is_file():
        raw = CAP_FILE.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            errors.append("studio_capabilities.json has UTF-8 BOM.")
        try:
            cap = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"studio_capabilities.json is invalid: {exc}")
            cap = {}
        if not isinstance(cap, dict):
            errors.append("studio_capabilities.json must contain an object.")
            cap = {}
        features = cap.get("extended_features", cap.get("features", []))
        tools = cap.get("extended_tools", cap.get("tools", []))
        if (
            not isinstance(features, list)
            or not isinstance(tools, list)
            or len(features) < 16
            or len(tools) < 15
        ):
            errors.append("studio_capabilities.json below baseline.")
        modes = cap.get("modes")
        if modes is not None and (
            not isinstance(modes, list) or len(modes) < 7
        ):
            errors.append("studio_capabilities.json is missing render modes.")
    else:
        errors.append(f"Missing {CAP_FILE}")

    for relative_dir in ACTIVE_SOURCE_DIRS:
        source_root = ROOT / relative_dir
        if not source_root.is_dir():
            continue
        for py_file in source_root.rglob("*.py"):
            if any(part in {"__pycache__", "venv", ".venv"} for part in py_file.parts):
                continue
            try:
                src = py_file.read_text(encoding="utf-8")
                ast.parse(src, filename=str(py_file))
            except (OSError, UnicodeDecodeError, SyntaxError) as exc:
                errors.append(f"Invalid active Python source {py_file}: {exc}")

    if WORKSPACE_FILE.is_file():
        raw = WORKSPACE_FILE.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            errors.append("workspace_env.json has UTF-8 BOM.")
        try:
            workspace = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"workspace_env.json is invalid: {exc}")
        else:
            if not isinstance(workspace, dict):
                errors.append("workspace_env.json must be an object.")
            else:
                errors.extend(_validate_workspace_paths(workspace, WORKSPACE_FILE))

    if errors:
        for e in errors:
            print("ISSUE:", e)
        return 1
    print("SALMA_GAPS_AUDIT_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())