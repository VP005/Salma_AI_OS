from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from typing import Any

from .models import ProjectSpec, Shot, StyleSpec


@dataclass(frozen=True)
class MotionSample:
    time_sec: float
    camera_x: float
    camera_y: float
    zoom: float
    shake_x: float
    shake_y: float
    gravity_y: float
    pendulum_angle: float
    parallax_offsets: tuple[float, ...]


class MotionEngine:
    """Reproducible shot motion curves and per-shot parameter seeds."""

    def parameters(
        self, project: ProjectSpec, shot: Shot
    ) -> dict[str, Any]:
        seed_value = str(
            shot.generation_params.get(
                "motion_seed", f"{project.project_id}:{shot.shot_id}"
            )
        )
        seed = int(hashlib.sha256(seed_value.encode("utf-8")).hexdigest()[:16], 16)
        return {
            "seed": seed,
            "camera_motion": shot.generation_params.get(
                "camera_motion", project.style.camera_motion
            ),
            "motion_speed": shot.generation_params.get(
                "motion_speed", project.style.motion_speed
            ),
            "easing": shot.generation_params.get("easing", "smoothstep"),
            "parallax_depths": shot.generation_params.get(
                "parallax_depths", [0.25, 0.6, 1.0]
            ),
            "physics": shot.generation_params.get(
                "physics", {"gravity": 9.81, "pendulum_length": 1.0}
            ),
        }

    def sample(
        self,
        project: ProjectSpec,
        shot: Shot,
        time_sec: float,
        style: StyleSpec | None = None,
    ) -> MotionSample:
        if not math.isfinite(time_sec):
            raise ValueError("Motion time must be finite.")
        style = style or project.style
        duration = shot.duration_sec
        time_sec = min(max(time_sec, 0.0), duration)
        config = self.parameters(project, shot)
        seed = config["seed"]
        speed = float(config["motion_speed"])
        progress = _ease(min(1.0, time_sec * speed / duration), str(config["easing"]))
        camera = str(config["camera_motion"])
        camera_x = progress if camera in {"pan", "handheld"} else 0.0
        camera_y = (progress - 0.5) * 0.25 if camera == "tilt" else 0.0
        zoom = 1.0 + 0.08 * progress if camera in {"zoom", "dolly", "orbit"} else 1.0
        rng = random.Random(seed ^ round(time_sec * max(1, style.motion_fps)))
        shake = float(shot.generation_params.get("camera_shake", style.camera_shake))
        shake_x = (rng.random() * 2 - 1) * shake * 0.02
        shake_y = (rng.random() * 2 - 1) * shake * 0.02
        physics = config["physics"]
        gravity = float(physics.get("gravity", 9.81))
        initial_velocity = float(physics.get("initial_velocity", 0.0))
        gravity_y = initial_velocity * time_sec + 0.5 * gravity * time_sec**2
        length = max(0.01, float(physics.get("pendulum_length", 1.0)))
        initial_angle = float(physics.get("initial_angle", 0.2))
        pendulum_angle = initial_angle * math.cos(math.sqrt(gravity / length) * time_sec)
        depths = config["parallax_depths"]
        if not isinstance(depths, list) or any(
            not isinstance(depth, (int, float)) or not math.isfinite(depth)
            for depth in depths
        ):
            raise ValueError("parallax_depths must be an array of finite numbers.")
        offsets = tuple(camera_x * (1 - float(depth)) for depth in depths)
        return MotionSample(
            time_sec=time_sec,
            camera_x=camera_x,
            camera_y=camera_y,
            zoom=zoom,
            shake_x=shake_x,
            shake_y=shake_y,
            gravity_y=gravity_y,
            pendulum_angle=pendulum_angle,
            parallax_offsets=offsets,
        )


def _ease(value: float, curve: str) -> float:
    value = min(max(value, 0.0), 1.0)
    if curve == "linear":
        return value
    if curve == "ease_in":
        return value * value
    if curve == "ease_out":
        return 1 - (1 - value) ** 2
    if curve == "smoothstep":
        return value * value * (3 - 2 * value)
    raise ValueError(f"Unsupported motion easing curve: {curve}")
