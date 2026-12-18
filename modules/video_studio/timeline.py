from __future__ import annotations

from dataclasses import asdict
import base64
from pathlib import Path
import shutil
from shlex import join as shell_join
import subprocess
from typing import Any
from urllib.parse import unquote, urlparse
from datetime import datetime, timezone
import random

from .models import GENERATION_MODES, ProjectSpec, Shot
from .providers import GenerationRequest, GenerationRouter
from .style_engine import style_parameters
from .workspace import generated_videos_path


class TimelineAssembler:
    def __init__(self, router: GenerationRouter) -> None:
        self.router = router

    def build(
        self, project: ProjectSpec, scene_id: str | None = None
    ) -> dict[str, Any]:
        project.rebuild_timeline_order()
        errors = project.validate()
        if errors:
            raise ValueError("; ".join(errors))
        scenes = project.scenes
        if scene_id is not None:
            scenes = [scene for scene in scenes if scene.scene_id == scene_id]
            if not scenes:
                raise KeyError(f"Scene not found: {scene_id}")
        selected_ids = {shot.shot_id for scene in scenes for shot in scene.shots}
        generated: list[str] = []
        skipped: list[str] = []
        batch_id = scene_id or "full"
        for shot_id in project.timeline.shot_order:
            if shot_id not in selected_ids:
                continue
            shot = project.find_shot(shot_id)
            shot.batch_id = batch_id
            if shot.status == "locked":
                skipped.append(shot_id)
                continue
            if self._generate(project, shot):
                generated.append(shot_id)
        report = {
            "generated": generated,
            "skipped": skipped,
            "failed": [
                shot.shot_id for shot in project.all_shots() if shot.errors
            ],
        }
        project.export.setdefault("batches", {})
        project.export["batches"][batch_id] = {
            "batch_id": batch_id,
            "scene_id": scene_id,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            **report,
            "shots": [
                {
                    "shot_id": shot.shot_id,
                    "job_id": shot.job_id,
                    "provider": shot.last_provider,
                    "status": shot.status,
                    "errors": list(shot.errors),
                }
                for shot in project.all_shots()
                if shot.batch_id == batch_id
            ],
        }
        return report

    def patch_shot(
        self,
        project: ProjectSpec,
        shot_id: str,
        changes: dict[str, Any],
    ) -> Shot:
        shot = project.find_shot(shot_id)
        allowed = {
            "prompt",
            "duration_sec",
            "status",
            "mode",
            "asset_refs",
            "input_frames",
            "start_frame",
            "end_frame",
            "source_video",
            "generation_params",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"Unsupported shot fields: {', '.join(sorted(unknown))}")
        candidate = Shot(**{**asdict(shot), **changes})
        candidate.variants.append(_shot_snapshot(shot, project))
        candidate.status = "needs_regen"
        candidate.errors.clear()
        for key, value in changes.items():
            setattr(shot, key, getattr(candidate, key))
        shot.variants = candidate.variants
        shot.status = candidate.status
        shot.errors = candidate.errors
        generation_fields = {
            "prompt",
            "duration_sec",
            "mode",
            "asset_refs",
            "input_frames",
            "start_frame",
            "end_frame",
            "source_video",
            "generation_params",
        }
        if generation_fields.intersection(changes):
            shot.job_id = None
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

    def generate_variations(
        self, project: ProjectSpec, shot_id: str, count: int = 3
    ) -> list[dict[str, Any]]:
        if not 1 <= int(count) <= 8:
            raise ValueError("Variation count must be between 1 and 8.")
        shot = project.find_shot(shot_id)
        if shot.status == "locked":
            raise ValueError("Unlock the shot before generating variations.")
        current_seed = shot.generation_params.get("seed")
        seed_base = (
            int(current_seed)
            if isinstance(current_seed, int)
            else random.Random(shot.shot_id).randrange(1, 2**30)
        )
        variations = []
        for offset in range(int(count)):
            seed = seed_base + offset
            shot.generation_params["seed"] = seed
            shot.batch_id = f"variations-{shot.shot_id}"
            succeeded = self._generate(project, shot)
            variations.append(
                {
                    "seed": seed,
                    "ok": succeeded,
                    "output_uri": shot.output_uri if succeeded else None,
                    "error": shot.errors[-1] if shot.errors else None,
                }
            )
        return variations

    def export_plan(
        self,
        project: ProjectSpec,
        scene_id: str | None = None,
        shot_ids: list[str] | None = None,
        skip_text_only_audio: bool = False,
    ) -> dict[str, Any]:
        dimensions = {
            "16:9": (1920, 1080),
            "9:16": (1080, 1920),
            "1:1": (1080, 1080),
        }
        width, height = dimensions[project.timeline.aspect_ratio]
        resolution = int(project.export.get("resolution", 1080))
        if resolution not in {720, 1080, 2160, 4320}:
            raise ValueError("Resolution must be 720, 1080, 2160, or 4320.")
        resolution_factor = resolution / 1080
        width, height = int(width * resolution_factor), int(height * resolution_factor)
        inputs: list[dict[str, Any]] = []
        unresolved_inputs: list[str] = []
        selected_ids = set(shot_ids or [])
        if scene_id:
            scene = next(
                (item for item in project.scenes if item.scene_id == scene_id),
                None,
            )
            if scene is None:
                raise KeyError(f"Scene not found: {scene_id}")
            selected_ids.update(shot.shot_id for shot in scene.shots)
        for shot_id in project.timeline.shot_order:
            if selected_ids and shot_id not in selected_ids:
                continue
            shot = project.find_shot(shot_id)
            source_uri = shot.output_uri
            input_path = _local_input_path(source_uri, f"./media/{shot_id}.mp4")
            inputs.append(
                {
                    "shot_id": shot_id,
                    "source_uri": source_uri,
                    "input_path": input_path,
                    "duration_sec": shot.duration_sec,
                    "placeholder": not source_uri or source_uri.startswith("mock://"),
                }
            )
            if not source_uri or source_uri.startswith("mock://"):
                unresolved_inputs.append(input_path)

        audio_inputs: list[dict[str, Any]] = []
        latest_assets = {
            asset.asset_id: asset
            for asset in sorted(project.assets, key=lambda item: item.version)
        }
        for cue in project.timeline.audio_cues:
            if skip_text_only_audio and not cue.asset_id:
                continue
            uri = (
                latest_assets[cue.asset_id].uri
                if cue.asset_id in latest_assets
                else None
            )
            fallback = f"./audio/{cue.cue_id}.wav"
            input_path = _local_input_path(uri, fallback) if uri else fallback
            placeholder = not uri or input_path == fallback
            audio_inputs.append(
                {
                    **asdict(cue),
                    "input_path": input_path,
                    "placeholder": placeholder,
                }
            )
            if placeholder:
                unresolved_inputs.append(input_path)

        upscale_factor = {"2x": 2, "4x": 4}.get(project.timeline.upscale, 1)
        render_width, render_height = width * upscale_factor, height * upscale_factor
        output_path = str(
            project.export.get(
                "output_path",
                generated_videos_path() / f"{project.project_id}-draft.mp4",
            )
        )
        subtitle_cues = [
            cue
            for cue in project.timeline.audio_cues
            if cue.kind in {"dialogue", "voiceover"} and cue.text
        ]
        subtitle_path = str(
            project.export.get(
                "subtitle_path",
                str(output_path.rsplit(".", 1)[0]) + ".srt",
            )
        )
        argv = _ffmpeg_argv(
            inputs,
            audio_inputs,
            render_width,
            render_height,
            project.timeline.fps,
            output_path,
            subtitle_path if subtitle_cues else None,
            project.style.transition,
        )
        return {
            "kind": "ffmpeg_render_plan",
            "inputs": inputs,
            "audio_cues": audio_inputs,
            "subtitle_cues": [asdict(cue) for cue in subtitle_cues],
            "subtitle_path": subtitle_path if subtitle_cues else None,
            "width": width,
            "height": height,
            "resolution": resolution,
            "render_width": render_width,
            "render_height": render_height,
            "fps": project.timeline.fps,
            "upscale": project.timeline.upscale,
            "unresolved_inputs": unresolved_inputs,
            "ffmpeg_argv": argv,
            "ffmpeg_command": shell_join(argv) if argv else None,
            "output_path": output_path,
            "command": {
                "video_codec": "libx264",
                "audio_codec": "aac",
                "transition": project.style.transition,
                "filter": (
                    f"scale={render_width}:{render_height},fps={project.timeline.fps}"
                ),
            },
            "execution": "not_run; replace listed placeholder media paths before rendering",
        }

    def export_script(
        self,
        project: ProjectSpec,
        scene_id: str | None = None,
        shot_ids: list[str] | None = None,
    ) -> str:
        plan = self.export_plan(project, scene_id=scene_id, shot_ids=shot_ids)
        warning = ""
        if plan["unresolved_inputs"]:
            paths = "\n".join(f"#   {path}" for path in plan["unresolved_inputs"])
            warning = (
                "# Replace these placeholder paths with locally available media "
                "before running:\n"
                f"{paths}\n"
            )
        if not plan["ffmpeg_argv"]:
            return (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                '# No shots exist yet. Create a scenario before rendering.\n'
                'echo "No shots exist yet. Create a scenario before rendering." >&2\n'
                "exit 1\n"
            )
        subtitle_setup = ""
        if plan["subtitle_cues"]:
            subtitle_data = base64.b64encode(
                _subtitle_text(plan["subtitle_cues"]).encode("utf-8")
            ).decode("ascii")
            subtitle_setup = (
                f"printf '%s' {shell_join([subtitle_data])} | base64 -d > "
                f"{shell_join([plan['subtitle_path']])}\n"
            )
        return (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            f"{warning}"
            f"{subtitle_setup}"
            f"{plan['ffmpeg_command']}\n"
        )

    def render(
        self,
        project: ProjectSpec,
        output_path: str | None = None,
        dry_run: bool = True,
        timeout: int = 1800,
        scene_id: str | None = None,
        shot_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        if output_path:
            project.export["output_path"] = output_path
            project.export["subtitle_path"] = (
                str(output_path.rsplit(".", 1)[0]) + ".srt"
            )
        plan = self.export_plan(project, scene_id=scene_id, shot_ids=shot_ids)
        ffmpeg = shutil.which("ffmpeg")
        if dry_run:
            return {
                "ok": True,
                "dry_run": True,
                "ffmpeg_found": bool(ffmpeg),
                "command": plan["ffmpeg_command"],
                "plan": plan,
            }
        if not ffmpeg:
            return {
                "ok": False,
                "dry_run": True,
                "reason": "ffmpeg_not_found",
                "plan": plan,
                "fallback": "Download the render plan or install ffmpeg.",
            }
        if plan["unresolved_inputs"]:
            return {
                "ok": False,
                "dry_run": True,
                "reason": "unresolved_media_inputs",
                "missing_inputs": plan["unresolved_inputs"],
                "plan": plan,
                "fallback": "Replace mock media placeholders with local files.",
            }
        for item in [*plan["inputs"], *plan["audio_cues"]]:
            path = item["input_path"]
            if not path.startswith(("http://", "https://")) and not Path(path).is_file():
                return {
                    "ok": False,
                    "dry_run": True,
                    "reason": "media_file_not_found",
                    "missing_inputs": [path],
                    "plan": plan,
                }
        Path(plan["output_path"]).parent.mkdir(parents=True, exist_ok=True)
        if plan["subtitle_cues"]:
            subtitle_path = Path(plan["subtitle_path"])
            subtitle_path.parent.mkdir(parents=True, exist_ok=True)
            subtitle_path.write_text(_subtitle_text(plan["subtitle_cues"]), encoding="utf-8")
        command = list(plan["ffmpeg_argv"])
        command[0] = ffmpeg
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return {
                "ok": False,
                "dry_run": False,
                "reason": "render_timeout",
                "timeout": timeout,
                "stderr_tail": (exc.stderr or "")[-1000:],
                "plan": plan,
            }
        return {
            "ok": result.returncode == 0,
            "dry_run": False,
            "returncode": result.returncode,
            "output_path": plan["output_path"],
            "stderr_tail": result.stderr[-1000:],
            "plan": plan,
        }

    def _generate(self, project: ProjectSpec, shot: Shot) -> bool:
        try:
            if shot.mode not in GENERATION_MODES:
                raise ValueError(f"Unsupported generation mode: {shot.mode}")
            parameters = style_parameters(project, shot)
            dimensions = {
                "16:9": (1920, 1080),
                "9:16": (1080, 1920),
                "1:1": (1080, 1080),
            }
            width, height = dimensions[project.timeline.aspect_ratio]
            scale = int(project.export.get("resolution", 1080)) / 1080
            parameters.update(
                {
                    "fps": project.timeline.fps,
                    "width": int(width * scale),
                    "height": int(height * scale),
                    "aspect_ratio": project.timeline.aspect_ratio,
                    "upscale": project.timeline.upscale,
                }
            )
            parameters.update(
                {
                    key: value
                    for key, value in shot.generation_params.items()
                    if key not in {"provider"}
                }
            )
            if shot.generation_params.get("provider"):
                parameters["provider"] = shot.generation_params["provider"]
            latest_assets = {
                asset.asset_id: asset
                for asset in sorted(project.assets, key=lambda item: item.version)
            }
            request = GenerationRequest(
                    project_id=project.project_id,
                    shot_id=shot.shot_id,
                    prompt=shot.prompt,
                    mode=shot.mode,
                    duration_sec=shot.duration_sec,
                    asset_refs=list(shot.asset_refs),
                    asset_uris=list(
                        dict.fromkeys(
                            uri
                            for asset_id in shot.asset_refs
                            if asset_id in latest_assets
                            for uri in [
                                latest_assets[asset_id].uri,
                                *latest_assets[asset_id].views.values(),
                            ]
                            if uri
                        )
                    ),
                    input_frames=list(shot.input_frames),
                    start_frame=shot.start_frame,
                    end_frame=shot.end_frame,
                    source_video=shot.source_video,
                    parameters=parameters,
                )
            selected_provider = self._provider_name(request)
            if shot.job_id and shot.last_provider == selected_provider:
                request.job_id = shot.job_id
            result = self.router.generate(request)
            previous_uri = shot.output_uri
            if (
                previous_uri
                and previous_uri != result.output_uri
                and not any(
                    variant.get("output_uri") == previous_uri
                    for variant in shot.variants
                )
            ):
                shot.variants.append(_shot_snapshot(shot, project))
            shot.output_uri = result.output_uri
            shot.status = "locked"
            shot.errors.clear()
            shot.warnings = (
                [
                    {
                        "type": "provider_fallback",
                        "message": (
                            "Primary provider failed; generated a real clip from the "
                            "reference image with the local FFmpeg motion adapter. "
                            + str(result.metadata.get("fallback_reason", ""))
                        ).strip(),
                    }
                ]
                if result.metadata.get("fallback_used") == "true"
                else []
            )
            shot.last_provider = result.provider
            job_id = result.metadata.get("job_id")
            if job_id:
                shot.job_id = str(job_id)
            return True
        except Exception as exc:
            pending_job_id = getattr(exc, "job_id", None)
            if pending_job_id:
                shot.job_id = str(pending_job_id)
                shot.last_provider = str(
                    getattr(exc, "provider", self._provider_name(request))
                )
            shot.errors.append(
                {"type": type(exc).__name__, "message": str(exc)}
            )
            shot.status = "needs_regen"
            return False

    def _provider_name(self, request: GenerationRequest) -> str:
        provider = getattr(self.router, "provider", self.router)
        if hasattr(provider, "route") and hasattr(provider, "providers"):
            try:
                route_name = provider.route(request)
                return str(
                    getattr(provider.providers.get(route_name), "name", route_name)
                )
            except Exception:
                return "unknown"
        return str(getattr(provider, "name", type(provider).__name__))


def _shot_snapshot(
    shot: Shot, project: ProjectSpec | None = None
) -> dict[str, Any]:
    snapshot = asdict(shot)
    snapshot["variants"] = []
    snapshot["audio_cues"] = (
        [asdict(cue) for cue in _audio_cues_for_shot(project, shot)]
        if project is not None
        else []
    )
    latest_assets = (
        {
            asset.asset_id: asset
            for asset in sorted(project.assets, key=lambda item: item.version)
        }
        if project is not None
        else {}
    )
    snapshot["asset_snapshots"] = [
        asdict(latest_assets[asset_id])
        for asset_id in shot.asset_refs
        if asset_id in latest_assets
    ]
    snapshot["_variant_id"] = (
        f"{shot.shot_id}:v:{len(shot.variants) + 1}"
    )
    snapshot["_parent_variant_id"] = (
        shot.variants[-1].get("_variant_id")
        if shot.variants
        else None
    )
    return snapshot


def _audio_cues_for_shot(
    project: ProjectSpec | None, shot: Shot
) -> list[Any]:
    if project is None:
        return []
    shots = [project.find_shot(shot_id) for shot_id in project.timeline.shot_order]
    start = 0.0
    for current in shots:
        if current.shot_id == shot.shot_id:
            break
        start += current.duration_sec
    end = start + shot.duration_sec
    selected = []
    for cue in project.timeline.audio_cues:
        if cue.shot_id:
            if cue.shot_id == shot.shot_id:
                selected.append(cue)
            continue
        cue_start = cue.start_sec + cue.offset_sec
        cue_end = (
            cue_start + cue.duration_sec
            if cue.duration_sec is not None
            else cue_start
        )
        if start <= cue_start < end or cue_end > start and cue_start < end:
            selected.append(cue)
    return selected


def snapshot_shot_variant(project: ProjectSpec, shot: Shot) -> dict[str, Any]:
    return _shot_snapshot(shot, project)


def shot_variant_tree(shot: Shot) -> dict[str, Any]:
    """Return a parent-linked variant tree without losing prompt/media state."""
    nodes: list[dict[str, Any]] = []
    for index, variant in enumerate(shot.variants):
        variant_id = variant.get("_variant_id") or f"{shot.shot_id}:v:{index + 1}"
        nodes.append(
            {
                "variant_id": variant_id,
                "parent_variant_id": variant.get("_parent_variant_id"),
                "prompt": variant.get("prompt"),
                "mode": variant.get("mode"),
                "asset_refs": list(variant.get("asset_refs") or []),
                "start_frame": variant.get("start_frame"),
                "end_frame": variant.get("end_frame"),
                "source_video": variant.get("source_video"),
                "output_uri": variant.get("output_uri"),
                "status": variant.get("status"),
                "generation_params": dict(variant.get("generation_params") or {}),
                "job_id": variant.get("job_id"),
                "batch_id": variant.get("batch_id"),
                "last_provider": variant.get("last_provider"),
                "audio_cues": list(variant.get("audio_cues") or []),
                "asset_snapshots": list(variant.get("asset_snapshots") or []),
                "duration_sec": variant.get("duration_sec"),
            }
        )
    return {
        "shot_id": shot.shot_id,
        "current": {
            "prompt": shot.prompt,
            "mode": shot.mode,
            "asset_refs": list(shot.asset_refs),
            "start_frame": shot.start_frame,
            "end_frame": shot.end_frame,
            "source_video": shot.source_video,
            "output_uri": shot.output_uri,
            "status": shot.status,
            "generation_params": dict(shot.generation_params),
            "job_id": shot.job_id,
            "batch_id": shot.batch_id,
            "last_provider": shot.last_provider,
            "duration_sec": shot.duration_sec,
        },
        "variants": nodes,
    }


def _local_input_path(uri: str | None, fallback: str) -> str:
    if not uri or uri.startswith("mock://"):
        return fallback
    parsed = urlparse(uri)
    if parsed.scheme == "file":
        return unquote(parsed.path)
    if parsed.scheme and parsed.scheme not in {"http", "https"}:
        return fallback
    return uri


def _ffmpeg_argv(
    video_inputs: list[dict[str, Any]],
    audio_inputs: list[dict[str, Any]],
    width: int,
    height: int,
    fps: int,
    output_path: str,
    subtitle_path: str | None,
    transition: str = "cut",
) -> list[str]:
    argv = ["ffmpeg", "-y"]
    for item in video_inputs:
        argv.extend(["-i", item["input_path"]])
    for item in audio_inputs:
        argv.extend(["-i", item["input_path"]])
    if subtitle_path:
        argv.extend(["-i", subtitle_path])
    if not video_inputs:
        return []
    filters: list[str] = []
    video_labels = []
    for index in range(len(video_inputs)):
        label = f"v{index}"
        filters.append(
            f"[{index}:v]scale={width}:{height}:"
            "force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"fps={fps},setsar=1,settb=AVTB,setpts=PTS-STARTPTS[{label}]"
        )
        video_labels.append(f"[{label}]")
    transition_filters = {
        "dissolve": "fade",
        "wipe": "wipeleft",
        "whip": "smoothleft",
        "glitch": "pixelize",
    }
    if len(video_inputs) > 1 and transition in transition_filters:
        transition_duration = min(
            0.5,
            min(float(item["duration_sec"]) for item in video_inputs) / 2,
        )
        current_label = "v0"
        elapsed = float(video_inputs[0]["duration_sec"])
        for index in range(1, len(video_inputs)):
            output_label = f"vx{index}"
            offset = max(0.0, elapsed - transition_duration)
            filters.append(
                f"[{current_label}][v{index}]xfade="
                f"transition={transition_filters[transition]},"
                f"duration={transition_duration:.3f},offset={offset:.3f}"
                f"[{output_label}]"
            )
            elapsed += (
                float(video_inputs[index]["duration_sec"]) - transition_duration
            )
            current_label = output_label
        filters.append(f"[{current_label}]null[vout]")
        video_duration = elapsed
    else:
        filters.append(
            "".join(video_labels)
            + f"concat=n={len(video_inputs)}:v=1:a=0[vout]"
        )
        video_duration = sum(float(item["duration_sec"]) for item in video_inputs)
    argv.extend(["-filter_complex", ";".join(filters), "-map", "[vout]"])

    if audio_inputs:
        audio_offset = len(video_inputs)
        audio_labels = []
        for index, cue in enumerate(audio_inputs):
            input_index = audio_offset + index
            label = f"a{index}"
            chain = []
            if cue["duration_sec"] is not None:
                chain.append(f"atrim=duration={cue['duration_sec']:.3f}")
            chain.extend(
                [
                    "asetpts=PTS-STARTPTS",
                    f"volume={cue['gain_db']:.2f}dB",
                    f"adelay={int((cue['start_sec'] + cue['offset_sec']) * 1000)}:all=1",
                ]
            )
            filters.append(f"[{input_index}:a]" + ",".join(chain) + f"[{label}]")
            audio_labels.append(f"[{label}]")
        filters.append(
            "".join(audio_labels)
            + f"amix=inputs={len(audio_inputs)}:duration=longest:dropout_transition=0[aout]"
        )
        argv[-3] = ";".join(filters)
        argv.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
    else:
        argv.extend(["-an"])
    if subtitle_path:
        argv.extend(
            [
                "-map",
                f"{len(video_inputs) + len(audio_inputs)}:s:0",
                "-c:s",
                "mov_text",
            ]
        )
    argv.extend(
        [
            "-t",
            f"{video_duration:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-r",
            str(fps),
            output_path,
        ]
    )
    return argv


def _subtitle_text(cues: list[dict[str, Any]]) -> str:
    def stamp(seconds: float) -> str:
        millis = round(seconds * 1000)
        hours, remainder = divmod(millis, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        whole_seconds, milliseconds = divmod(remainder, 1000)
        return f"{hours:02}:{minutes:02}:{whole_seconds:02},{milliseconds:03}"

    chunks = []
    for index, cue in enumerate(cues, start=1):
        start = float(cue["start_sec"]) + float(cue["offset_sec"])
        end = start + float(cue["duration_sec"] or 4)
        text = str(cue["text"]).replace("-->", "→").replace("\r", "").strip()
        chunks.append(f"{index}\n{stamp(start)} --> {stamp(end)}\n{text}\n")
    return "\n".join(chunks)
