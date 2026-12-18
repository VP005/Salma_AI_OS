from __future__ import annotations

from pathlib import Path
from typing import Any

from ..workspace import workspace_root
from .blender_mcp import BlenderMCPBridge
from .hunyuan_3d import Hunyuan3DAdapter
from .map_anything import MapAnythingAdapter
from .polyhaven import PolyHavenConnector
from .unirig import UniRigAdapter


class ThreeDStudioAdapters:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or workspace_root()).expanduser()
        self.blender = BlenderMCPBridge(self.root)
        self.polyhaven = PolyHavenConnector(self.root)
        self.hunyuan3d = Hunyuan3DAdapter()
        self.unirig = UniRigAdapter()
        self.map_anything = MapAnythingAdapter()

    def capabilities(self) -> dict[str, dict[str, Any]]:
        return {
            "blender_mcp": self.blender.capability(),
            "polyhaven": self.polyhaven.capability(),
            "hunyuan_3d": self.hunyuan3d.capability(),
            "unirig": self.unirig.capability(),
            "map_anything": self.map_anything.capability(),
        }

    def health(self) -> dict[str, dict[str, Any]]:
        return {
            "blender_mcp": self.blender.health(),
            "polyhaven": self.polyhaven.health(),
            "hunyuan_3d": self.hunyuan3d.health(),
            "unirig": self.unirig.health(),
            "map_anything": self.map_anything.health(),
        }


__all__ = [
    "BlenderMCPBridge",
    "Hunyuan3DAdapter",
    "MapAnythingAdapter",
    "PolyHavenConnector",
    "ThreeDStudioAdapters",
    "UniRigAdapter",
]
