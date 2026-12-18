import json
from pathlib import Path
from typing import Any


def load_seed_vault(path: str | Path) -> dict[str, Any]:
    file = Path(path)
    if not file.is_file():
        return {}
    data = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("seed vault must be a JSON object")
    return data


def save_seed_vault(path: str | Path, vault: dict[str, Any]) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(vault, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
