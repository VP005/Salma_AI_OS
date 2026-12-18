from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from ..models import (
    AssetRef,
    AudioCue,
    ProjectSpec,
    Scene,
    Shot,
    StyleSpec,
    Timeline,
)

REFERENCE_VIEWS = {"front", "side", "expressions", "outfits"}
RENDER_PROFILES = {
    "draft": {"resolution": 1080, "fps": 24},
    "final": {"resolution": 2160, "fps": 24},
}
TOP_LEVEL_KEYS = {
    "schema_version",
    "project_id",
    "title",
    "assets",
    "style_motion",
    "shots",
    "audio_cues",
    "render_profile",
}


@dataclass(frozen=True)
class ProjectSpecDocument:
    schema_version: int
    project_id: str
    title: str
    assets: list[dict[str, Any]]
    style_motion: dict[str, Any]
    shots: list[dict[str, Any]]
    audio_cues: list[dict[str, Any]]
    render_profile: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_project_document(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Project document must be a JSON object."]
    missing = TOP_LEVEL_KEYS - set(data)
    extra = set(data) - TOP_LEVEL_KEYS
    if missing:
        errors.append("Missing project fields: " + ", ".join(sorted(missing)) + ".")
    if extra:
        errors.append("Unknown project fields: " + ", ".join(sorted(extra)) + ".")
    if data.get("schema_version") != 1:
        errors.append("schema_version must equal 1.")
    for field in ("project_id", "title"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append(f"{field} must be a non-empty string.")
    assets = data.get("assets")
    asset_ids: set[str] = set()
    if not isinstance(assets, list):
        errors.append("assets must be an array.")
        assets = []
    for index, asset in enumerate(assets):
        label = f"assets[{index}]"
        if not isinstance(asset, dict):
            errors.append(f"{label} must be an object.")
            continue
        allowed = {"asset_id", "name", "kind", "version", "uri", "references", "tags"}
        errors.extend(_unknown_fields(asset, allowed, label))
        for field in ("asset_id", "name", "kind"):
            if not isinstance(asset.get(field), str) or not asset[field].strip():
                errors.append(f"{label}.{field} must be a non-empty string.")
        asset_id = asset.get("asset_id")
        if isinstance(asset_id, str):
            if asset_id in asset_ids:
                errors.append(f"Duplicate asset_id: {asset_id}.")
            asset_ids.add(asset_id)
        if not isinstance(asset.get("version", 1), int) or asset.get("version", 1) < 1:
            errors.append(f"{label}.version must be a positive integer.")
        references = asset.get("references", {})
        if not isinstance(references, dict):
            errors.append(f"{label}.references must be an object.")
        else:
            errors.extend(
                f"{label}.references has unsupported view '{view}'."
                for view in set(references) - REFERENCE_VIEWS
            )
            for view, uri in references.items():
                if not isinstance(uri, str) or not uri.strip():
                    errors.append(f"{label}.references.{view} must be a non-empty path.")
    style = data.get("style_motion")
    if not isinstance(style, dict):
        errors.append("style_motion must be an object.")
    else:
        errors.extend(
            _unknown_fields(
                style,
                {
                    "name",
                    "palette",
                    "grade",
                    "lighting",
                    "grain",
                    "camera",
                    "transition",
                    "contrast",
                    "texture",
                    "motion_speed",
                },
                "style_motion",
            )
        )
        for field in ("palette", "name", "grade", "lighting", "camera", "transition"):
            if field not in style:
                errors.append(f"style_motion.{field} is required.")
        if "palette" in style and (
            not isinstance(style["palette"], list)
            or any(not isinstance(color, str) for color in style["palette"])
        ):
            errors.append("style_motion.palette must be an array of strings.")
        for field in ("grain", "contrast", "motion_speed"):
            if field in style and (
                not isinstance(style[field], (int, float))
                or isinstance(style[field], bool)
            ):
                errors.append(f"style_motion.{field} must be numeric.")
    shots = data.get("shots")
    shot_ids: set[str] = set()
    if not isinstance(shots, list):
        errors.append("shots must be an array.")
        shots = []
    for index, shot in enumerate(shots):
        label = f"shots[{index}]"
        if not isinstance(shot, dict):
            errors.append(f"{label} must be an object.")
            continue
        errors.extend(
            _unknown_fields(
                shot,
                {
                    "shot_id",
                    "scene_id",
                    "title",
                    "duration_sec",
                    "prompt",
                    "dialogue",
                    "asset_refs",
                    "required_asset_refs",
                    "audio_cues",
                    "source_image",
                    "source_video",
                    "status",
                },
                label,
            )
        )
        for field in ("shot_id", "scene_id", "prompt"):
            if not isinstance(shot.get(field), str) or not shot[field].strip():
                errors.append(f"{label}.{field} must be a non-empty string.")
        shot_id = shot.get("shot_id")
        if isinstance(shot_id, str):
            if shot_id in shot_ids:
                errors.append(f"Duplicate shot_id: {shot_id}.")
            shot_ids.add(shot_id)
        duration = shot.get("duration_sec")
        if not isinstance(duration, (int, float)) or isinstance(duration, bool) or duration <= 0:
            errors.append(f"{label}.duration_sec must be positive.")
        refs = shot.get("asset_refs", [])
        if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs):
            errors.append(f"{label}.asset_refs must be an array of asset IDs.")
        else:
            for ref in refs:
                if ref not in asset_ids:
                    errors.append(f"{label} references unknown asset '{ref}'.")
        required_refs = shot.get("required_asset_refs", [])
        if not isinstance(required_refs, list) or any(
            not isinstance(ref, str) for ref in required_refs
        ):
            errors.append(f"{label}.required_asset_refs must be an array of asset IDs.")
        elif isinstance(refs, list):
            for ref in required_refs:
                if ref not in asset_ids:
                    errors.append(f"{label} requires unknown asset '{ref}'.")
                elif ref not in refs:
                    errors.append(f"{label} is missing required asset '{ref}'.")
        if "audio_cues" in shot and not isinstance(shot["audio_cues"], list):
            errors.append(f"{label}.audio_cues must be an array.")
    cues = data.get("audio_cues")
    if not isinstance(cues, list):
        errors.append("audio_cues must be an array.")
        cues = []
    for index, cue in enumerate(cues):
        label = f"audio_cues[{index}]"
        if not isinstance(cue, dict):
            errors.append(f"{label} must be an object.")
            continue
        errors.extend(
            _unknown_fields(
                cue,
                {
                    "cue_id",
                    "kind",
                    "asset_id",
                    "shot_id",
                    "start_sec",
                    "offset_sec",
                    "duration_sec",
                    "gain_db",
                    "text",
                },
                label,
            )
        )
        if cue.get("kind") not in {"dialogue", "voiceover", "sfx", "music"}:
            errors.append(f"{label}.kind is unsupported.")
        if cue.get("asset_id") is not None and cue.get("asset_id") not in asset_ids:
            errors.append(f"{label}.asset_id references an unknown asset.")
        if cue.get("shot_id") is not None and cue.get("shot_id") not in shot_ids:
            errors.append(f"{label}.shot_id references an unknown shot.")
        for field in ("start_sec", "offset_sec", "gain_db"):
            value = cue.get(field, 0)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                errors.append(f"{label}.{field} must be numeric.")
    profile = data.get("render_profile")
    if not isinstance(profile, dict):
        errors.append("render_profile must be an object.")
    else:
        errors.extend(
            _unknown_fields(profile, {"name", "resolution", "fps", "aspect_ratio"}, "render_profile")
        )
        if profile.get("name") not in RENDER_PROFILES:
            errors.append("render_profile.name must be 'draft' or 'final'.")
        else:
            expected = RENDER_PROFILES[profile["name"]]
            for field, value in expected.items():
                if profile.get(field) != value:
                    errors.append(
                        f"render_profile.{field} must be {value} for {profile['name']}."
                    )
        if profile.get("aspect_ratio", "16:9") not in {"16:9", "9:16", "1:1"}:
            errors.append("render_profile.aspect_ratio is unsupported.")
    return errors


def project_to_document(project: ProjectSpec) -> ProjectSpecDocument:
    assets = []
    latest = {
        asset.asset_id: asset
        for asset in sorted(project.assets, key=lambda item: item.version)
    }
    for asset in latest.values():
        references = dict(asset.views)
        if asset.uri and not references:
            references["front"] = asset.uri
        assets.append(
            {
                "asset_id": asset.asset_id,
                "name": asset.metadata.get("name", asset.asset_id),
                "kind": asset.kind,
                "version": asset.version,
                "uri": asset.uri,
                "references": references,
                "tags": list(asset.tags),
            }
        )
    shots = [
        {
            "shot_id": shot.shot_id,
            "scene_id": scene.scene_id,
            "title": f"Shot {index + 1}",
            "duration_sec": shot.duration_sec,
            "prompt": shot.prompt,
            "dialogue": next(
                (
                    cue.text
                    for cue in project.timeline.audio_cues
                    if cue.shot_id == shot.shot_id and cue.kind == "dialogue"
                ),
                None,
            ),
            "asset_refs": list(shot.asset_refs),
            "required_asset_refs": list(shot.required_asset_refs),
            "audio_cues": [
                cue.cue_id
                for cue in project.timeline.audio_cues
                if cue.shot_id == shot.shot_id
            ],
            "source_image": shot.start_frame,
            "source_video": shot.source_video,
            "status": shot.status,
        }
        for scene in project.scenes
        for index, shot in enumerate(scene.shots)
    ]
    profile_name = str(project.export.get("render_profile", "draft"))
    profile = {
        "name": profile_name,
        **RENDER_PROFILES.get(profile_name, RENDER_PROFILES["draft"]),
        "aspect_ratio": project.timeline.aspect_ratio,
    }
    document = ProjectSpecDocument(
        schema_version=1,
        project_id=project.project_id,
        title=project.title,
        assets=assets,
        style_motion={
            "name": project.style.name,
            "palette": list(project.style.palette),
            "grade": project.style.color_grading,
            "lighting": project.style.lighting,
            "grain": project.style.grain,
            "camera": project.style.camera_motion,
            "transition": project.style.transition,
            "contrast": project.style.contrast,
            "texture": project.style.texture,
            "motion_speed": project.style.motion_speed,
        },
        shots=shots,
        audio_cues=[
            {
                "cue_id": cue.cue_id,
                "kind": cue.kind,
                "asset_id": cue.asset_id,
                "shot_id": cue.shot_id,
                "start_sec": cue.start_sec,
                "offset_sec": cue.offset_sec,
                "duration_sec": cue.duration_sec,
                "gain_db": cue.gain_db,
                "text": cue.text,
            }
            for cue in project.timeline.audio_cues
        ],
        render_profile=profile,
    )
    errors = validate_project_document(document.to_dict())
    if errors:
        raise ValueError("; ".join(errors))
    return document


def project_from_document(data: dict[str, Any]) -> ProjectSpec:
    errors = validate_project_document(data)
    if errors:
        raise ValueError("; ".join(errors))
    scenes_by_id: dict[str, Scene] = {}
    for entry in data["shots"]:
        scene = scenes_by_id.setdefault(
            entry["scene_id"],
            Scene(
                scene_id=entry["scene_id"],
                title=entry.get("scene_title", entry["scene_id"]),
            ),
        )
        scene.shots.append(
            Shot(
                shot_id=entry["shot_id"],
                prompt=entry["prompt"],
                duration_sec=float(entry["duration_sec"]),
                asset_refs=list(entry.get("asset_refs", [])),
                required_asset_refs=list(entry.get("required_asset_refs", [])),
                start_frame=entry.get("source_image"),
                source_video=entry.get("source_video"),
                status=entry.get("status", "draft"),
            )
        )
    assets = []
    for asset in data["assets"]:
        references = dict(asset.get("references", {}))
        uri = asset.get("uri") or references.get("front")
        assets.append(
            AssetRef(
                asset_id=asset["asset_id"],
                kind=asset["kind"],
                version=asset.get("version", 1),
                uri=uri,
                views=references,
                tags=list(asset.get("tags", [])),
                metadata={"name": asset["name"]},
            )
        )
    style = data["style_motion"]
    profile = data["render_profile"]
    project = ProjectSpec(
        project_id=data["project_id"],
        title=data["title"],
        scenes=list(scenes_by_id.values()),
        assets=assets,
        style=StyleSpec(
            name=style["name"],
            palette=list(style["palette"]),
            color_grading=style["grade"],
            lighting=style["lighting"],
            grain=float(style.get("grain", 0)),
            camera_motion=style["camera"],
            transition=style["transition"],
            contrast=float(style.get("contrast", 1)),
            texture=style.get("texture", "clean"),
            motion_speed=float(style.get("motion_speed", 1)),
        ),
        timeline=Timeline(
            aspect_ratio=profile.get("aspect_ratio", "16:9"),
            fps=profile["fps"],
        ),
        export={"resolution": profile["resolution"], "render_profile": profile["name"]},
    )
    project.timeline.audio_cues = [AudioCue(**cue) for cue in data["audio_cues"]]
    return project


def _unknown_fields(value: dict[str, Any], allowed: set[str], label: str) -> list[str]:
    unknown = set(value) - allowed
    if unknown:
        return [f"{label} has unknown fields: {', '.join(sorted(unknown))}."]
    return []
