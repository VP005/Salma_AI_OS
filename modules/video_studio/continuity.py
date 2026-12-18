from __future__ import annotations

from typing import Any

from .models import ProjectSpec, Shot


class ContinuityGuard:
    """Warn when an unlocked shot conflicts with locked continuity anchors."""

    STYLE_KEYS = (
        "palette",
        "color_grading",
        "lighting",
        "contrast",
        "texture",
        "motion_speed",
        "camera_motion",
        "transition",
        "visual_intensity",
        "brush_strength",
        "grain",
        "playback_speed",
        "camera_shake",
        "depth_of_field",
    )

    def check_shot(self, project: ProjectSpec, shot: Shot) -> list[str]:
        scene = next(
            (item for item in project.scenes if shot in item.shots),
            None,
        )
        if scene is None:
            return []
        locked = [item for item in scene.shots if item.status == "locked" and item.shot_id != shot.shot_id]
        if not locked:
            return []

        assets = {asset.asset_id: asset for asset in project.assets}
        warnings: list[str] = []
        character_ids = {
            asset.asset_id
            for asset in project.assets
            if asset.kind in {"character", "location"}
        }
        for anchor in locked:
            anchor_characters = set(anchor.asset_refs) & character_ids
            current_characters = set(shot.asset_refs) & character_ids
            if anchor_characters and current_characters:
                conflict = anchor_characters ^ current_characters
                if conflict:
                    names = ", ".join(
                        assets[item.asset_id].metadata.get("name", item.asset_id)
                        for item in project.assets
                        if item.asset_id in conflict
                    )
                    warnings.append(
                        f"Identity/reference conflict with locked shot "
                        f"{anchor.shot_id}: {names or 'different assets'}."
                    )

            current_params = dict(shot.generation_params)
            anchor_params = dict(anchor.generation_params)
            for key in self.STYLE_KEYS:
                if key in current_params and key in anchor_params:
                    if current_params[key] != anchor_params[key]:
                        warnings.append(
                            f"Style/motion conflict in {key} with locked shot "
                            f"{anchor.shot_id}: "
                            f"{anchor_params[key]!s} -> {current_params[key]!s}."
                        )
        return list(dict.fromkeys(warnings))

    def check_project(self, project: ProjectSpec) -> dict[str, list[str]]:
        return {
            shot.shot_id: warnings
            for shot in project.all_shots()
            if (warnings := self.check_shot(project, shot))
        }
