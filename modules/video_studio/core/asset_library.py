from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..assets import AssetsRegistry
from ..models import AssetRef, ProjectSpec, new_id


class AssetLibrary:
    """Imports real workspace references from a manifest without inventing media."""

    def __init__(self, manifest_path: str | Path) -> None:
        self.manifest_path = Path(manifest_path).expanduser().resolve()

    def load_manifest(self) -> dict[str, Any]:
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to read asset manifest {self.manifest_path}: {exc}") from exc
        if not isinstance(data, dict) or set(data) - {"assets"} or not isinstance(data.get("assets"), list):
            raise ValueError("Asset manifest must have only an assets array.")
        return data

    def import_into_project(self, project: ProjectSpec) -> dict[str, Any]:
        manifest = self.load_manifest()
        registry = AssetsRegistry.from_project(project)
        imported: list[str] = []
        missing: list[str] = []
        base = self.manifest_path.parent
        prepared: list[tuple[dict[str, Any], dict[str, Path], Path | None]] = []
        for index, entry in enumerate(manifest["assets"]):
            if not isinstance(entry, dict):
                raise ValueError(f"assets[{index}] must be an object.")
            if set(entry) - {
                "asset_id",
                "name",
                "kind",
                "uri",
                "references",
                "tags",
                "required_for_all_shots",
            }:
                raise ValueError(f"assets[{index}] has unsupported fields.")
            name = entry.get("name")
            kind = entry.get("kind")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"assets[{index}].name is required.")
            if kind not in {"character", "location", "style"}:
                raise ValueError(f"assets[{index}].kind must be character, location or style.")
            references = entry.get("references", {})
            if not isinstance(references, dict) or set(references) - {
                "front",
                "side",
                "expressions",
                "outfits",
            }:
                raise ValueError(f"assets[{index}].references has an unsupported view.")
            resolved = {}
            for view, uri in references.items():
                path = _resolve(base, uri)
                if path is None or not path.is_file():
                    missing.append(str(path or uri))
                else:
                    resolved[view] = path
            uri_value = entry.get("uri")
            main_path = _resolve(base, uri_value) if uri_value else (
                _resolve(base, references.get("front")) if references.get("front") else None
            )
            if uri_value and (main_path is None or not main_path.is_file()):
                missing.append(str(uri_value))
            prepared.append((entry, resolved, main_path))
        if missing:
            raise ValueError(
                "Asset manifest references files that do not exist: "
                + ", ".join(sorted(set(missing)))
            )
        for entry, resolved_paths, main_path in prepared:
            name, kind = entry["name"], entry["kind"]
            asset_id = str(entry.get("asset_id") or _stable_asset_id(name, kind))
            asset = registry.add(
                AssetRef(
                    asset_id=asset_id,
                    kind=kind,
                    uri=str(main_path) if main_path else None,
                    views={view: str(path) for view, path in resolved_paths.items()},
                    tags=[str(tag) for tag in entry.get("tags", [])],
                    metadata={"name": name.strip(), "source_manifest": str(self.manifest_path)},
                )
            )
            registry.bind(kind, asset.asset_id)
            imported.append(asset.asset_id)
            if kind == "character" and entry.get("required_for_all_shots"):
                for shot in project.all_shots():
                    if asset.asset_id not in shot.required_asset_refs:
                        shot.required_asset_refs.append(asset.asset_id)
                    if asset.asset_id not in shot.asset_refs:
                        shot.asset_refs.append(asset.asset_id)
        registry.apply_to_project(project)
        validation_errors = project.validate()
        if validation_errors:
            raise ValueError("; ".join(validation_errors))
        return {"imported_asset_ids": imported, "asset_count": len(imported)}


def _resolve(base: Path, value: Any) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value).expanduser()
    return (path if path.is_absolute() else base / path).resolve()


def _stable_asset_id(name: str, kind: str) -> str:
    normalized = "".join(
        char.lower() if char.isalnum() else "_"
        for char in name.strip()
    ).strip("_")
    return f"{kind}_{normalized or new_id('asset')}"
