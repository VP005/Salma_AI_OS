from __future__ import annotations

from dataclasses import replace

from .models import AssetRef, ProjectSpec


class AssetsRegistry:
    """Versioned asset catalogue with lightweight role bindings."""

    def __init__(
        self,
        assets: list[AssetRef] | None = None,
        bindings: dict[str, list[str]] | None = None,
    ) -> None:
        self._assets: dict[str, list[AssetRef]] = {}
        self.bindings = {role: list(ids) for role, ids in (bindings or {}).items()}
        for asset in assets or []:
            self.add(asset)

    @classmethod
    def from_project(cls, project: ProjectSpec) -> AssetsRegistry:
        return cls(
            assets=list(getattr(project, "assets")),
            bindings=getattr(project, "asset_bindings"),
        )

    def apply_to_project(self, project: ProjectSpec) -> None:
        project.assets = [
            *self.all_assets()
        ]
        project.asset_bindings = {
            role: list(ids) for role, ids in self.bindings.items()
        }

    def add(self, asset: AssetRef) -> AssetRef:
        versions = self._assets.setdefault(asset.asset_id, [])
        if versions and asset.version <= versions[-1].version:
            asset = replace(asset, version=versions[-1].version + 1)
        versions.append(asset)
        return asset

    def get(self, asset_id: str, version: int | None = None) -> AssetRef:
        versions = self._assets.get(asset_id, [])
        if not versions:
            raise KeyError(f"Asset not found: {asset_id}")
        if version is None:
            return versions[-1]
        for asset in versions:
            if asset.version == version:
                return asset
        raise KeyError(f"Asset version not found: {asset_id}@{version}")

    def bind(self, role: str, asset_id: str) -> None:
        self.get(asset_id)
        if role not in {"character", "location", "style"}:
            raise ValueError(f"Unsupported asset binding role: {role}")
        ids = self.bindings.setdefault(role, [])
        if asset_id not in ids:
            ids.append(asset_id)

    def versions(self, asset_id: str) -> list[AssetRef]:
        return list(self._assets.get(asset_id, []))

    def latest_assets(self) -> list[AssetRef]:
        return [versions[-1] for versions in self._assets.values()]

    def all_assets(self) -> list[AssetRef]:
        return [
            asset
            for versions in self._assets.values()
            for asset in versions
        ]

    def to_dict(self) -> dict[str, object]:
        return {
            "assets": [
                asset.__dict__.copy()
                for versions in self._assets.values()
                for asset in versions
            ],
            "bindings": {role: list(ids) for role, ids in self.bindings.items()},
        }
