from __future__ import annotations

from dataclasses import asdict, dataclass, field
from math import isfinite
from typing import Any
from uuid import uuid4


SHOT_STATUSES = {"draft", "locked", "needs_regen"}
GENERATION_MODES = {
    "text_to_video",
    "frames_to_video",
    "references_to_video",
    "video_to_video",
    "extend",
}
ASPECT_RATIOS = {"16:9", "9:16", "1:1"}
AUDIO_KINDS = {"dialogue", "voiceover", "sfx", "music"}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


@dataclass
class AssetRef:
    asset_id: str
    kind: str
    version: int = 1
    uri: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    views: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.asset_id.strip() or not self.kind.strip():
            raise ValueError("AssetRef requires non-empty asset_id and kind.")
        if self.version < 1:
            raise ValueError("Asset version must be at least 1.")


@dataclass
class AudioCue:
    cue_id: str
    kind: str
    asset_id: str | None
    start_sec: float
    duration_sec: float | None = None
    offset_sec: float = 0.0
    gain_db: float = 0.0
    text: str | None = None
    shot_id: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in AUDIO_KINDS:
            raise ValueError(f"Unsupported audio kind: {self.kind}")
        if not isfinite(self.start_sec) or not isfinite(self.offset_sec):
            raise ValueError("Audio timing values must be finite.")
        if not isfinite(self.gain_db):
            raise ValueError("Audio gain must be finite.")
        if self.start_sec < 0 or self.offset_sec < 0:
            raise ValueError("Audio start and offset must be non-negative.")
        if self.duration_sec is not None and (
            not isfinite(self.duration_sec) or self.duration_sec <= 0
        ):
            raise ValueError("Audio duration must be positive.")


@dataclass
class Shot:
    shot_id: str
    prompt: str
    duration_sec: float = 4.0
    status: str = "draft"
    mode: str = "text_to_video"
    asset_refs: list[str] = field(default_factory=list)
    required_asset_refs: list[str] = field(default_factory=list)
    input_frames: list[str] = field(default_factory=list)
    start_frame: str | None = None
    end_frame: str | None = None
    source_video: str | None = None
    generation_params: dict[str, Any] = field(default_factory=dict)
    output_uri: str | None = None
    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    variants: list[dict[str, Any]] = field(default_factory=list)
    job_id: str | None = None
    render_job_id: str | None = None
    batch_id: str | None = None
    last_provider: str | None = None

    def __post_init__(self) -> None:
        if not self.shot_id.strip():
            raise ValueError("Shot requires a non-empty shot_id.")
        if not self.prompt.strip():
            raise ValueError("Shot prompt must not be empty.")
        if not isfinite(self.duration_sec) or self.duration_sec <= 0:
            raise ValueError("Shot duration must be positive.")
        if self.status not in SHOT_STATUSES:
            raise ValueError(f"Unsupported shot status: {self.status}")
        if self.mode not in GENERATION_MODES:
            raise ValueError(f"Unsupported generation mode: {self.mode}")


@dataclass
class Scene:
    scene_id: str
    title: str
    shots: list[Shot] = field(default_factory=list)
    description: str = ""


@dataclass
class StyleSpec:
    name: str = "Realistic Cinema"
    description: str = ""
    palette: list[str] = field(default_factory=list)
    camera_language: list[str] = field(default_factory=list)
    asset_refs: list[str] = field(default_factory=list)
    color_grading: str = "cinematic"
    lighting: str = "soft"
    contrast: float = 1.0
    texture: str = "clean"
    motion_speed: float = 1.0
    camera_motion: str = "dolly"
    transition: str = "cut"
    visual_intensity: float = 0.5
    brush_strength: float = 0.0
    grain: float = 0.0
    playback_speed: float = 1.0
    camera_shake: float = 0.0
    depth_of_field: float = 0.5
    motion_fps: int = 24
    stroke_width: float = 0.0
    cel_shading: bool = False
    screentone: float = 0.0

    def __post_init__(self) -> None:
        numeric_values = (
            self.contrast,
            self.motion_speed,
            self.playback_speed,
            self.visual_intensity,
            self.brush_strength,
            self.grain,
            self.camera_shake,
            self.depth_of_field,
            self.stroke_width,
            self.screentone,
        )
        if not all(isfinite(value) for value in numeric_values):
            raise ValueError("Style parameters must be finite numbers.")
        if self.contrast <= 0 or self.motion_speed <= 0 or self.playback_speed <= 0:
            raise ValueError("Contrast and motion/playback speeds must be positive.")
        for field_name in (
            "visual_intensity",
            "brush_strength",
            "grain",
            "camera_shake",
            "depth_of_field",
            "screentone",
        ):
            value = getattr(self, field_name)
            if not 0 <= value <= 1:
                raise ValueError(f"{field_name} must be between 0 and 1.")
        if self.stroke_width < 0:
            raise ValueError("stroke_width must be non-negative.")
        if self.motion_fps not in {8, 12, 15, 24, 25, 30, 60}:
            raise ValueError("motion_fps must be 8, 12, 15, 24, 25, 30, or 60.")
        if not all(
            isinstance(color, str) and color.startswith("#") and len(color) in {4, 7}
            for color in self.palette
        ):
            raise ValueError("Palette colors must be #RGB or #RRGGBB hex values.")


@dataclass
class Timeline:
    shot_order: list[str] = field(default_factory=list)
    audio_cues: list[AudioCue] = field(default_factory=list)
    aspect_ratio: str = "16:9"
    fps: int = 24
    upscale: str | None = None

    def __post_init__(self) -> None:
        if self.aspect_ratio not in ASPECT_RATIOS:
            raise ValueError(f"Unsupported aspect ratio: {self.aspect_ratio}")
        if self.fps not in {24, 30, 60}:
            raise ValueError("Timeline FPS must be 24, 30, or 60.")
        if self.upscale not in {None, "2x", "4x"}:
            raise ValueError("Upscale must be 2x, 4x, or disabled.")


@dataclass
class CapabilityProfile:
    provider_id: str
    label: str
    active: bool
    modes: dict[str, dict[str, str]]
    features: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProjectSpec:
    project_id: str
    title: str
    scenes: list[Scene] = field(default_factory=list)
    assets: list[AssetRef] = field(default_factory=list)
    asset_bindings: dict[str, list[str]] = field(default_factory=dict)
    style: StyleSpec = field(default_factory=StyleSpec)
    timeline: Timeline = field(default_factory=Timeline)
    export: dict[str, Any] = field(default_factory=dict)
    provider_settings: dict[str, Any] = field(default_factory=dict)
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not self.project_id.strip() or not self.title.strip():
            raise ValueError("ProjectSpec requires a project_id and title.")
        for kind in ("video", "image", "audio"):
            self.provider_settings.setdefault(kind, "mock")
        self.rebuild_timeline_order()

    def all_shots(self) -> list[Shot]:
        return [shot for scene in self.scenes for shot in scene.shots]

    def find_shot(self, shot_id: str) -> Shot:
        for shot in self.all_shots():
            if shot.shot_id == shot_id:
                return shot
        raise KeyError(f"Shot not found: {shot_id}")

    def rebuild_timeline_order(self) -> None:
        existing = {shot.shot_id for shot in self.all_shots()}
        ordered = [item for item in self.timeline.shot_order if item in existing]
        ordered.extend(
            shot.shot_id
            for shot in self.all_shots()
            if shot.shot_id not in ordered
        )
        self.timeline.shot_order = ordered

    def validate(self) -> list[str]:
        errors: list[str] = []
        shots = self.all_shots()
        shot_ids = [shot.shot_id for shot in shots]
        if len(shot_ids) != len(set(shot_ids)):
            errors.append("Shot IDs must be unique.")
        asset_versions = [(asset.asset_id, asset.version) for asset in self.assets]
        if len(asset_versions) != len(set(asset_versions)):
            errors.append("Asset ID/version pairs must be unique.")
        asset_ids = {asset.asset_id for asset in self.assets}
        for shot in shots:
            missing = set(shot.asset_refs) - asset_ids
            if missing:
                errors.append(
                    f"Shot {shot.shot_id} references missing assets: "
                    f"{', '.join(sorted(missing))}."
                )
            absent_required = set(shot.required_asset_refs) - set(shot.asset_refs)
            if absent_required:
                errors.append(
                    f"Shot {shot.shot_id} is missing required character/reference "
                    f"assets: {', '.join(sorted(absent_required))}."
                )
        for cue in self.timeline.audio_cues:
            if cue.asset_id and cue.asset_id not in asset_ids:
                errors.append(
                    f"Audio cue {cue.cue_id} references missing asset "
                    f"{cue.asset_id}."
                )
            if cue.shot_id and cue.shot_id not in shot_ids:
                errors.append(
                    f"Audio cue {cue.cue_id} references missing shot {cue.shot_id}."
                )
        missing_style_assets = set(self.style.asset_refs) - asset_ids
        if missing_style_assets:
            errors.append(
                "Style references missing assets: "
                + ", ".join(sorted(missing_style_assets))
                + "."
            )
        if (
            len(self.timeline.shot_order) != len(set(self.timeline.shot_order))
            or set(self.timeline.shot_order) != set(shot_ids)
        ):
            errors.append("Timeline shot order must contain every shot exactly once.")
        for role, bound_ids in self.asset_bindings.items():
            if role not in {"character", "location", "style"}:
                errors.append(f"Unsupported asset binding role: {role}.")
            missing = set(bound_ids) - asset_ids
            if missing:
                errors.append(
                    f"Asset binding {role} references missing assets: "
                    f"{', '.join(sorted(missing))}."
                )
        return errors

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectSpec:
        scenes = []
        for scene_data in data.get("scenes", []):
            scenes.append(
                Scene(
                    scene_id=scene_data["scene_id"],
                    title=scene_data["title"],
                    description=scene_data.get("description", ""),
                    shots=[Shot(**shot) for shot in scene_data.get("shots", [])],
                )
            )
        timeline_data = data.get("timeline", {})
        timeline = Timeline(
            shot_order=timeline_data.get("shot_order", []),
            audio_cues=[
                AudioCue(**cue) for cue in timeline_data.get("audio_cues", [])
            ],
            aspect_ratio=timeline_data.get("aspect_ratio", "16:9"),
            fps=timeline_data.get("fps", 24),
            upscale=timeline_data.get("upscale"),
        )
        return cls(
            project_id=data.get("project_id") or new_id("project"),
            title=data.get("title", "Untitled video"),
            scenes=scenes,
            assets=[AssetRef(**asset) for asset in data.get("assets", [])],
            asset_bindings=data.get("asset_bindings", {}),
            style=StyleSpec(**data.get("style", {})),
            timeline=timeline,
            export=data.get("export", {}),
            provider_settings=data.get("provider_settings", {}),
            schema_version=data.get("schema_version", 1),
        )
