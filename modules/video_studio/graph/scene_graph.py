from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ..models import ProjectSpec


@dataclass
class SceneGraphNode:
    node_id: str
    kind: str
    label: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class SceneGraphEdge:
    source: str
    target: str
    kind: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class SceneGraph:
    nodes: list[SceneGraphNode]
    edges: list[SceneGraphEdge]

    @classmethod
    def from_project(cls, project: ProjectSpec) -> SceneGraph:
        nodes: list[SceneGraphNode] = []
        edges: list[SceneGraphEdge] = []
        seen_assets: set[str] = set()
        previous_shot_id: str | None = None
        shots = {shot.shot_id: shot for shot in project.all_shots()}
        for scene in project.scenes:
            nodes.append(SceneGraphNode(scene.scene_id, "scene", scene.title))
            for shot in scene.shots:
                nodes.append(
                    SceneGraphNode(
                        shot.shot_id,
                        "shot",
                        shot.prompt,
                        {
                            "duration_sec": shot.duration_sec,
                            "status": shot.status,
                            "mode": shot.mode,
                            "camera_motion": shot.generation_params.get(
                                "camera_motion", project.style.camera_motion
                            ),
                            "transition": project.style.transition,
                        },
                    )
                )
                edges.append(
                    SceneGraphEdge(scene.scene_id, shot.shot_id, "contains")
                )
                for asset_id in shot.asset_refs:
                    if asset_id not in seen_assets:
                        asset = next(
                            (item for item in project.assets if item.asset_id == asset_id),
                            None,
                        )
                        if asset:
                            nodes.append(
                                SceneGraphNode(
                                    asset.asset_id,
                                    "asset",
                                    asset.metadata.get("name", asset.asset_id),
                                    {
                                        "asset_kind": asset.kind,
                                        "version": asset.version,
                                        "views": sorted(asset.views),
                                    },
                                )
                            )
                            seen_assets.add(asset_id)
                    if asset_id in seen_assets:
                        edges.append(
                            SceneGraphEdge(asset_id, shot.shot_id, "reference_lock")
                        )
                if previous_shot_id:
                    edges.append(
                        SceneGraphEdge(
                            previous_shot_id,
                            shot.shot_id,
                            "transition",
                            {"name": project.style.transition},
                        )
                    )
                    edges.append(
                        SceneGraphEdge(
                            previous_shot_id,
                            shot.shot_id,
                            "camera_continuity",
                            {
                                "previous": shots[previous_shot_id].generation_params.get(
                                    "camera_motion", project.style.camera_motion
                                ),
                                "current": shot.generation_params.get(
                                    "camera_motion", project.style.camera_motion
                                ),
                            },
                        )
                    )
                previous_shot_id = shot.shot_id
                for index, variant in enumerate(shot.variants):
                    variant_id = variant.get(
                        "_variant_id", f"{shot.shot_id}:v:{index + 1}"
                    )
                    nodes.append(
                        SceneGraphNode(
                            variant_id,
                            "variant",
                            str(variant.get("prompt", "")),
                            {
                                "status": variant.get("status"),
                                "output_uri": variant.get("output_uri"),
                                "parent_variant_id": variant.get("_parent_variant_id"),
                                "asset_refs": list(variant.get("asset_refs") or []),
                            },
                        )
                    )
                    edges.append(
                        SceneGraphEdge(shot.shot_id, variant_id, "variation")
                    )
        return cls(nodes, edges)

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [asdict(node) for node in self.nodes],
            "edges": [asdict(edge) for edge in self.edges],
        }

    def validate(self) -> list[str]:
        ids = [node.node_id for node in self.nodes]
        errors: list[str] = []
        if len(ids) != len(set(ids)):
            errors.append("Scene graph node IDs must be unique.")
        known = set(ids)
        for edge in self.edges:
            if edge.source not in known or edge.target not in known:
                errors.append(
                    f"Graph edge {edge.kind} has an unknown endpoint "
                    f"({edge.source} -> {edge.target})."
                )
        return errors

    def timeline_order(self) -> list[str]:
        return [
            node.node_id for node in self.nodes
            if node.kind == "shot"
        ]
