from __future__ import annotations

from typing import Any

from .models import ProjectSpec
from .timeline import TimelineAssembler


class ProjectController:
    """UI-neutral state adapter for a future desktop or web control surface."""

    def __init__(self, project: ProjectSpec, assembler: TimelineAssembler) -> None:
        self.project = project
        self.assembler = assembler

    def state(self) -> dict[str, Any]:
        shots = self.project.all_shots()
        return {
            "project_id": self.project.project_id,
            "title": self.project.title,
            "shot_count": len(shots),
            "completed": sum(bool(shot.output_uri) for shot in shots),
            "failed": sum(bool(shot.errors) for shot in shots),
            "shots": [
                {
                    "shot_id": shot.shot_id,
                    "status": shot.status,
                    "output_uri": shot.output_uri,
                    "errors": list(shot.errors),
                }
                for shot in shots
            ],
        }

    def patch_shot(self, shot_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        shot = self.assembler.patch_shot(self.project, shot_id, changes)
        return {
            "shot_id": shot.shot_id,
            "status": shot.status,
            "prompt": shot.prompt,
        }
