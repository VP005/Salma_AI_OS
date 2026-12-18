from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import ProjectSpec


def save_project(project: ProjectSpec, path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(project.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_project(path: str | Path) -> ProjectSpec:
    data: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    return ProjectSpec.from_dict(data)
