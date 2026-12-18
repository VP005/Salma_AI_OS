from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .models import GENERATION_MODES, ProjectSpec, Shot
from .providers import GenerationRequest, GenerationRouter


class TimelineAssembler:
    def __init__(self, router: GenerationRouter) -> None:
        self.router = router

    def build(self, project: ProjectSpec) -> dict[str, Any]:
        project.rebuild_timeline_order()
        errors = project.validate()
        if errors:
            raise ValueError("; ".join(errors))
        generated: list[str] = []
        skipped: list[str] = []
        for shot_id in project.timeline.shot_order:
            shot = project.find_shot(shot_id)
            if shot.status == "locked":
                skipped.append(shot_id)
                continue
            if self._generate(project, shot):
                generated.append(shot_id)
        return {
            "generated": generated,
            "skipped": skipped,
            "failed": [
                shot.shot_id for shot in project.all_shots() if shot.errors
            ],
        }

    def patch_shot(
        self,
        project: ProjectSpec,
        shot_id: str,
        changes: dict[str, Any],
    ) -> Shot:
        shot = project.find_shot(shot_id)
        allowed = {"prompt", "duration_sec", "status", "mode", "asset_refs",
                   "input_frames", "source_video"}
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"Unsupported shot fields: {', '.join(sorted(unknown))}")
        candidate = Shot(**{**asdict(shot), **changes})
        candidate.variants.append(asdict(shot))
        candidate.status = "needs_regen"
        candidate.errors.clear()
        for key, value in changes.items():
            setattr(shot, key, getattr(candidate, key))
        shot.variants = candidate.variants
        shot.status = candidate.status
        shot.errors = candidate.errors
        return shot

    def extend_shot(
        self, project: ProjectSpec, shot_id: str, duration_sec: float
    ) -> Shot:
        shot = project.find_shot(shot_id)
        if duration_sec <= 0:
            raise ValueError("Extension duration must be positive.")
        if not shot.output_uri:
            raise ValueError("Cannot extend a shot before it has generated output.")
        self.patch_shot(
            project,
            shot_id,
            {
                "mode": "extend",
                "source_video": shot.output_uri,
                "duration_sec": shot.duration_sec + duration_sec,
            },
        )
        return shot

    def export_plan(self, project: ProjectSpec) -> dict[str, Any]:
        dimensions = {
            "16:9": (1920, 1080),
            "9:16": (1080, 1920),
            "1:1": (1080, 1080),
        }
        width, height = dimensions[project.timeline.aspect_ratio]
        inputs = [
            project.find_shot(shot_id).output_uri
            for shot_id in project.timeline.shot_order
            if project.find_shot(shot_id).output_uri
        ]
        return {
            "kind": "ffmpeg_render_plan",
            "inputs": inputs,
            "audio_cues": [asdict(cue) for cue in project.timeline.audio_cues],
            "width": width,
            "height": height,
            "fps": project.timeline.fps,
            "upscale": project.timeline.upscale,
            "command": {
                "video_codec": "libx264",
                "audio_codec": "aac",
                "filter": f"scale={width}:{height},fps={project.timeline.fps}",
            },
            "execution": "not_run",
        }

    def _generate(self, project: ProjectSpec, shot: Shot) -> bool:
        try:
            if shot.mode not in GENERATION_MODES:
                raise ValueError(f"Unsupported generation mode: {shot.mode}")
            result = self.router.generate(
                GenerationRequest(
                    project_id=project.project_id,
                    shot_id=shot.shot_id,
                    prompt=shot.prompt,
                    mode=shot.mode,
                    duration_sec=shot.duration_sec,
                    asset_refs=list(shot.asset_refs),
                    input_frames=list(shot.input_frames),
                    source_video=shot.source_video,
                )
            )
            shot.output_uri = result.output_uri
            shot.status = "locked"
            shot.errors.clear()
            return True
        except Exception as exc:
            shot.errors.append(
                {"type": type(exc).__name__, "message": str(exc)}
            )
            shot.status = "needs_regen"
            return False
