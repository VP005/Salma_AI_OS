from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .models import ProjectSpec, Shot, StyleSpec
from .motion import MotionEngine


STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "Realistic Cinema": {
        "palette": ["#1b2430", "#c79a65", "#e7ded0"],
        "color_grading": "cinematic teal and amber",
        "lighting": "motivated natural light",
        "contrast": 1.08,
        "texture": "35mm film",
        "camera_motion": "dolly",
        "transition": "cut",
        "visual_intensity": 0.55,
        "grain": 0.12,
    },
    "3D Animation": {
        "palette": ["#4c7f9e", "#f5bc70", "#f2e8d5"],
        "color_grading": "vibrant animation",
        "lighting": "soft global illumination",
        "contrast": 1.0,
        "texture": "polished 3D",
        "camera_motion": "orbit",
        "transition": "dissolve",
        "visual_intensity": 0.7,
    },
    "Anime": {
        "palette": ["#312f59", "#f1809f", "#f6d88c"],
        "color_grading": "expressive anime",
        "lighting": "graphic rim light",
        "contrast": 1.18,
        "texture": "cel shaded",
        "camera_motion": "pan",
        "transition": "whip",
        "visual_intensity": 0.85,
        "brush_strength": 0.35,
        "motion_fps": 12,
        "cel_shading": True,
    },
    "Manga": {
        "palette": ["#111111", "#777777", "#ffffff"],
        "color_grading": "monochrome ink and paper",
        "lighting": "high-contrast graphic lighting",
        "contrast": 1.35,
        "texture": "ink, paper and screentone",
        "camera_motion": "pan",
        "transition": "wipe",
        "visual_intensity": 0.9,
        "brush_strength": 0.7,
        "motion_fps": 12,
        "stroke_width": 2.0,
        "cel_shading": True,
        "screentone": 0.8,
    },
    "Watercolor / Painting": {
        "palette": ["#9ab5ad", "#d9a992", "#eee1c8"],
        "color_grading": "soft watercolor",
        "lighting": "diffused daylight",
        "contrast": 0.82,
        "texture": "watercolor paper",
        "camera_motion": "pan",
        "transition": "dissolve",
        "visual_intensity": 0.45,
        "brush_strength": 0.8,
    },
    "Cyberpunk Neon": {
        "palette": ["#15122e", "#ff3eae", "#31d9f3"],
        "color_grading": "magenta cyan neon",
        "lighting": "neon practicals",
        "contrast": 1.35,
        "texture": "chromatic grain",
        "camera_motion": "handheld",
        "transition": "glitch",
        "visual_intensity": 0.95,
        "grain": 0.24,
    },
    "Noir": {
        "palette": ["#08090d", "#55555c", "#e4e0d7"],
        "color_grading": "monochrome noir",
        "lighting": "hard chiaroscuro",
        "contrast": 1.42,
        "texture": "silver grain",
        "camera_motion": "tilt",
        "transition": "cut",
        "visual_intensity": 0.68,
        "grain": 0.3,
    },
    "Vintage Film": {
        "palette": ["#5d4036", "#c18b53", "#e2cf9d"],
        "color_grading": "faded warm film",
        "lighting": "golden practical",
        "contrast": 0.92,
        "texture": "35mm grain and halation",
        "camera_motion": "handheld",
        "transition": "dissolve",
        "visual_intensity": 0.5,
        "grain": 0.4,
    },
    "Flat Illustration": {
        "palette": ["#2f4d6b", "#f2a65a", "#e8dcca"],
        "color_grading": "limited flat palette",
        "lighting": "even graphic lighting",
        "contrast": 1.0,
        "texture": "flat vector",
        "camera_motion": "pan",
        "transition": "wipe",
        "visual_intensity": 0.6,
        "brush_strength": 0.25,
    },
}


def style_spec(name: str, overrides: dict[str, Any] | None = None) -> StyleSpec:
    if name not in STYLE_PRESETS:
        raise ValueError(f"Unknown style preset: {name}")
    values = {"name": name, **STYLE_PRESETS[name], **(overrides or {})}
    return StyleSpec(**values)


def style_parameters(project: ProjectSpec, shot: Shot) -> dict[str, Any]:
    parameters = asdict(project.style)
    parameters.update(shot.generation_params)
    parameters.pop("asset_refs", None)
    parameters["asset_refs"] = list(shot.asset_refs)
    parameters["input_frames"] = list(shot.input_frames)
    parameters["motion_plan"] = MotionEngine().parameters(project, shot)
    if shot.start_frame:
        parameters["start_frame"] = shot.start_frame
    if shot.end_frame:
        parameters["end_frame"] = shot.end_frame
    return parameters
