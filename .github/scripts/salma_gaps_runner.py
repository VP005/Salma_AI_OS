from __future__ import annotations

import ast
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
GAPS_FILE = ROOT / ".github" / "salma_missing_gaps.json"
CAP_FILE = ROOT / "config" / "studio_capabilities.json"
FORBIDDEN_DRIVE = re.compile(r'(?i)(?:^|[\s"\'=])([cd]):\\')


def main() -> int:
    errors: list[str] = []
    if not GAPS_FILE.is_file():
        errors.append(f"Missing {GAPS_FILE}")
    if CAP_FILE.is_file():
        raw = CAP_FILE.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            errors.append("studio_capabilities.json has UTF-8 BOM.")
        cap = json.loads(raw.decode("utf-8"))
        if cap.get("features_count", 0) < 16 or cap.get("tools_count", 0) < 15:
            errors.append("studio_capabilities.json below baseline.")

    skip_dirs = {".git", ".github", "venv", ".venv", "__pycache__", "node_modules"}
    for py_file in ROOT.rglob("*.py"):
        if any(p in skip_dirs for p in py_file.parts):
            continue
        src = py_file.read_text(encoding="utf-8", errors="replace")
        try:
            ast.parse(src, filename=str(py_file))
        except SyntaxError as exc:
            errors.append(f"SyntaxError in {py_file}: {exc}")
        if FORBIDDEN_DRIVE.search(src):
            errors.append(f"Forbidden C:/D: path reference in {py_file}")

    if errors:
        for e in errors:
            print("ISSUE:", e)
        return 1
    print("SALMA_GAPS_AUDIT_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())