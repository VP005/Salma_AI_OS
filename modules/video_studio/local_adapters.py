from __future__ import annotations

import base64
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

from .models import ProjectSpec
from .providers import GenerationRequest, GenerationResult
from .workspace import workspace_root


class LocalServiceError(RuntimeError):
    pass


class GenerationPendingError(LocalServiceError):
    def __init__(self, job_id: str, message: str) -> None:
        super().__init__(message)
        self.job_id = job_id
        self.provider = "comfyui"


def _json_request(
    url: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 10,
) -> Any:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        method="GET" if payload is None else "POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read()
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise LocalServiceError(f"Local service request failed ({url}): {exc}") from exc


class OllamaDirector:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int = 300,
    ) -> None:
        self.base_url = (base_url or os.environ.get(
            "SALMA_OLLAMA_URL", "http://localhost:11434"
        )).rstrip("/")
        self.model = model or os.environ.get("SALMA_OLLAMA_MODEL", "llama3")
        self.timeout = timeout

    def health(self, timeout: float = 1.5) -> dict[str, Any]:
        try:
            result = _json_request(f"{self.base_url}/api/tags", timeout=timeout)
            models = [item.get("name", "") for item in result.get("models", [])]
            return {
                "status": "online",
                "url": self.base_url,
                "model": self.model,
                "model_available": any(
                    name == self.model or name.startswith(f"{self.model}:")
                    for name in models
                ),
                "models": models,
            }
        except LocalServiceError as exc:
            return {
                "status": "offline",
                "url": self.base_url,
                "model": self.model,
                "error": str(exc),
            }

    def generate_project(
        self,
        idea: str,
        image_base64: str | None = None,
        title: str | None = None,
        target_minutes: int = 18,
    ) -> ProjectSpec:
        if not idea.strip():
            raise ValueError("A film idea or image description is required.")
        prompt = (
            "You are a film screenwriter and cinematographer. Create a complete "
            "narrative film storyboard as strict JSON only, with keys title, scenes, "
            "audio_cues. Create an Arabic-first or bilingual Arabic/English story "
            f"targeting about {target_minutes} minutes total. Use chapters/scenes and "
            "enough distinct 4-10 second shots to approach the requested runtime; "
            "avoid padding and preserve narrative pacing. Each scene has title, "
            "description, shots. Each shot has prompt, duration_sec, mode, "
            "generation_params, and optional dialogue. Each shot prompt must describe "
            "identity/wardrobe from reference assets when provided, action, "
            "camera/framing, lighting, mood, style, and continuity. Include spoken "
            "Arabic dialogue or voiceover in audio_cues where useful, with kind, "
            "text, start_sec, duration_sec, gain_db, and the shot_id when known. "
            "Use text_to_video or frames_to_video. Do not use markdown. "
            f"Project title preference: {title or 'infer from the idea'}.\n\n"
            f"Film idea / visual direction:\n{idea}"
        )
        body: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "format": "json",
            "stream": False,
        }
        if image_base64:
            body["images"] = [image_base64]
            body["prompt"] += (
                "\nUse the attached image as the visual reference and preserve its "
                "main subject and appearance across the film."
            )
        try:
            response = _json_request(
                f"{self.base_url}/api/generate",
                body,
                timeout=self.timeout,
            )
        except LocalServiceError as exc:
            raise LocalServiceError(
                f"Ollama screenplay generation failed. Ensure Ollama is running, "
                f"model '{self.model}' is installed, and image input uses a "
                f"vision-capable model when needed. {exc}"
            ) from exc
        text = response.get("response")
        if not isinstance(text, str) or not text.strip():
            raise LocalServiceError("Ollama returned an empty screenplay response.")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LocalServiceError(
                f"Ollama did not return valid JSON: {exc}"
            ) from exc
        scene_data = data.get("scenes", [])
        if not isinstance(scene_data, list) or any(
            not isinstance(scene, dict) for scene in scene_data
        ):
            raise LocalServiceError("Ollama scenes must be a JSON array.")
        if not isinstance(data.get("audio_cues", []), list):
            raise LocalServiceError("Ollama audio_cues must be a JSON array.")
        project_data: dict[str, Any] = {
                "project_id": f"ollama_{uuid.uuid4().hex[:12]}",
                "title": title or data.get("title") or "Ollama Film",
                "scenes": [
                    {
                        "scene_id": scene.get("scene_id")
                        or f"scene_{index}_{uuid.uuid4().hex[:6]}",
                        "title": scene.get("title", f"Scene {index}"),
                        "description": scene.get("description", ""),
                        "shots": [
                            {
                                "shot_id": shot.get("shot_id")
                                or f"shot_{index}_{shot_index}_{uuid.uuid4().hex[:6]}",
                                "prompt": shot["prompt"],
                                "duration_sec": shot.get("duration_sec", 4),
                                "mode": shot.get("mode", "text_to_video"),
                                "generation_params": shot.get(
                                    "generation_params", {}
                                ),
                                "required_asset_refs": shot.get(
                                    "required_asset_refs", []
                                ),
                            }
                            for shot_index, shot in enumerate(
                                scene.get("shots", []), start=1
                            )
                        ],
                    }
                    for index, scene in enumerate(data.get("scenes", []), start=1)
                ],
                "timeline": {"audio_cues": []},
                "export": {"target_minutes": target_minutes},
            }
        duration_cursor = 0.0
        shot_dialogue: dict[str, str] = {}
        for scene_index, raw_scene in enumerate(scene_data):
            raw_shots = raw_scene.get("shots", [])
            if not isinstance(raw_shots, list) or any(
                not isinstance(shot, dict) for shot in raw_shots
            ):
                raise LocalServiceError("Every Ollama scene must contain a shots array.")
            if scene_index >= len(project_data["scenes"]):
                continue
            for shot_index, raw_shot in enumerate(raw_shots):
                if shot_index >= len(project_data["scenes"][scene_index]["shots"]):
                    continue
                dialogue = raw_shot.get("dialogue")
                if isinstance(dialogue, str) and dialogue.strip():
                    normalized_id = project_data["scenes"][scene_index]["shots"][shot_index]["shot_id"]
                    shot_dialogue[normalized_id] = dialogue.strip()
        shots_by_id = {
            shot["shot_id"]: shot
            for scene in project_data["scenes"]
            for shot in scene["shots"]
        }
        audio_cues = []
        for scene in project_data["scenes"]:
            for shot in scene["shots"]:
                dialogue = shot_dialogue.get(shot["shot_id"])
                if dialogue:
                    audio_cues.append(
                        {
                            "cue_id": f"dialogue_{uuid.uuid4().hex[:10]}",
                            "kind": "dialogue",
                            "asset_id": None,
                            "shot_id": shot["shot_id"],
                            "start_sec": duration_cursor,
                            "duration_sec": shot["duration_sec"],
                            "offset_sec": 0.0,
                            "gain_db": 0.0,
                            "text": dialogue.strip(),
                        }
                    )
                duration_cursor += float(shot["duration_sec"])
        for cue_index, cue in enumerate(data.get("audio_cues", [])):
            if not isinstance(cue, dict):
                raise LocalServiceError("Ollama audio cue entries must be objects.")
            if not isinstance(cue.get("text"), str):
                continue
            shot_id = cue.get("shot_id")
            start_sec = cue.get("start_sec")
            if not isinstance(start_sec, (int, float)):
                if shot_id in shots_by_id:
                    start_sec = next(
                        (
                            item["start_sec"]
                            for item in audio_cues
                            if item.get("shot_id") == shot_id
                        ),
                        0,
                    )
                else:
                    start_sec = 0
            audio_cues.append(
                {
                    "cue_id": str(cue.get("cue_id") or f"ollama_audio_{cue_index}_{uuid.uuid4().hex[:6]}"),
                    "kind": cue.get("kind", "voiceover"),
                    "asset_id": cue.get("asset_id"),
                    "shot_id": shot_id,
                    "start_sec": float(start_sec),
                    "duration_sec": cue.get("duration_sec"),
                    "offset_sec": float(cue.get("offset_sec", 0)),
                    "gain_db": float(cue.get("gain_db", 0)),
                    "text": cue["text"].strip(),
                }
            )
        project_data["timeline"]["audio_cues"] = audio_cues
        project = ProjectSpec.from_dict(project_data)
        if not project.all_shots():
            raise LocalServiceError("Ollama returned no usable storyboard shots.")
        errors = project.validate()
        if errors:
            raise LocalServiceError(
                "Ollama storyboard failed project validation: " + "; ".join(errors)
            )
        return project

    def generate_shot_variations(
        self, shot_prompt: str, count: int = 3
    ) -> list[str]:
        if not shot_prompt.strip():
            raise ValueError("Shot prompt must not be empty.")
        if not 2 <= count <= 8:
            raise ValueError("Variation count must be between 2 and 8.")
        prompt = (
            "Return strict JSON only as {\"variations\":[...]} with exactly "
            f"{count} distinct cinematic alternatives. Preserve character identity, "
            "wardrobe, location and story facts; vary camera blocking, movement, "
            "lighting and composition. Write prompts in the same language as the input.\n\n"
            f"Shot:\n{shot_prompt}"
        )
        try:
            response = _json_request(
                f"{self.base_url}/api/generate",
                {
                    "model": self.model,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                },
                timeout=self.timeout,
            )
        except LocalServiceError as exc:
            raise LocalServiceError(f"Ollama variation generation failed: {exc}") from exc
        try:
            data = json.loads(response["response"])
            variations = data["variations"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise LocalServiceError("Ollama returned invalid variation JSON.") from exc
        if (
            not isinstance(variations, list)
            or len(variations) != count
            or any(not isinstance(item, str) or not item.strip() for item in variations)
        ):
            raise LocalServiceError(
                f"Ollama must return exactly {count} non-empty prompt variations."
            )
        return [item.strip() for item in variations]


class ComfyUIVideoProvider:
    """ComfyUI API adapter for user-supplied API-format workflow JSON."""

    name = "comfyui"

    def __init__(
        self,
        base_url: str | None = None,
        workflow_path: str | Path | None = None,
        input_map: dict[str, str] | None = None,
        provider_name: str = "comfyui",
        workflow_env: str = "SALMA_COMFYUI_WORKFLOW",
        input_map_env: str = "SALMA_COMFYUI_INPUT_MAP",
        modes_env: str = "SALMA_COMFYUI_MODES",
        output_dir: str | Path | None = None,
        poll_timeout: float = 60,
        poll_interval: float = 1,
        request_timeout: float = 20,
        on_job_submitted: Callable[[str, GenerationRequest], None] | None = None,
    ) -> None:
        self.name = provider_name
        self.workflow_env = workflow_env
        self.input_map_env = input_map_env
        self.modes_env = modes_env
        self.base_url = (base_url or os.environ.get(
            "SALMA_COMFYUI_URL", "http://127.0.0.1:8188"
        )).rstrip("/")
        self.workflow_path = Path(
            workflow_path or os.environ.get(workflow_env, "")
        )
        self.input_map = input_map or self._read_input_map(input_map_env)
        self.output_dir = Path(
            output_dir
            or os.environ.get(
                "SALMA_VIDEO_MEDIA_DIR",
                workspace_root() / "media",
            )
        )
        self.poll_timeout = float(
            os.environ.get("SALMA_COMFYUI_POLL_TIMEOUT", poll_timeout)
        )
        self.poll_interval = float(
            os.environ.get("SALMA_COMFYUI_POLL_INTERVAL", poll_interval)
        )
        self.request_timeout = request_timeout
        self.on_job_submitted = on_job_submitted

    @staticmethod
    def _read_input_map(env_name: str = "SALMA_COMFYUI_INPUT_MAP") -> dict[str, str]:
        raw = os.environ.get(env_name, "")
        if not raw:
            return {}
        try:
            mapping = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{env_name} must be a JSON object.") from exc
        if not isinstance(mapping, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in mapping.items()
        ):
            raise ValueError(f"{env_name} must map field names to node.field.")
        return mapping

    def health(self, timeout: float = 1.5) -> dict[str, Any]:
        supported_modes = self.supported_modes
        try:
            result = _json_request(
                f"{self.base_url}/system_stats",
                timeout=timeout,
            )
            return {
                "status": "online",
                "url": self.base_url,
                "workflow_configured": self.workflow_path.is_file(),
                "input_mapping_configured": "prompt" in self.input_map,
                "modes": sorted(supported_modes),
                "devices": result.get("devices", []),
            }
        except LocalServiceError as exc:
            return {
                "status": "offline",
                "url": self.base_url,
                "workflow_configured": self.workflow_path.is_file(),
                "input_mapping_configured": "prompt" in self.input_map,
                "modes": sorted(supported_modes),
                "error": str(exc),
            }

    @property
    def supported_modes(self) -> set[str]:
        configured = os.environ.get(self.modes_env)
        if configured:
            return {mode.strip() for mode in configured.split(",") if mode.strip()}
        modes = {"text_to_video"} if "prompt" in self.input_map else set()
        if {"start_image", "input_frames"} & set(self.input_map):
            modes.add("frames_to_video")
        if "references" in self.input_map:
            modes.add("references_to_video")
        if "source_video" in self.input_map:
            modes.update({"video_to_video", "extend"})
        return modes

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.mode not in self.supported_modes:
            raise LocalServiceError(
                f"Configured ComfyUI workflow does not declare support for "
                f"{request.mode}. Set SALMA_COMFYUI_MODES and map its inputs."
            )
        if request.mode == "frames_to_video" and not (
            request.input_frames or request.start_frame or request.end_frame
        ):
            raise ValueError("frames_to_video requires a start or end frame.")
        if request.mode == "references_to_video" and not request.asset_uris:
            raise ValueError("references_to_video requires image asset URIs.")
        if request.mode in {"video_to_video", "extend"} and not request.source_video:
            raise ValueError(f"{request.mode} requires a source video.")
        if request.job_id:
            prompt_id = request.job_id
        else:
            workflow = self._load_workflow()
            self._apply_inputs(workflow, request)
            response = self._request_json(
                "POST",
                "/prompt",
                {"prompt": workflow, "client_id": uuid.uuid4().hex},
            )
            prompt_id = response.get("prompt_id")
            if not isinstance(prompt_id, str) or not prompt_id:
                raise LocalServiceError(
                    f"ComfyUI did not return prompt_id: {response!r}"
                )
            request.job_id = prompt_id
            if self.on_job_submitted:
                self.on_job_submitted(prompt_id, request)

        deadline = time.monotonic() + self.poll_timeout
        while time.monotonic() < deadline:
            history = self._request_json("GET", f"/history/{prompt_id}")
            entry = history.get(prompt_id) if isinstance(history, dict) else None
            if entry:
                video = self._find_video_output(entry)
                if video:
                    output_uri = self._download_video(video, request)
                    return GenerationResult(
                        output_uri=output_uri,
                        provider=self.name,
                        metadata={"job_id": prompt_id},
                    )
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    raise LocalServiceError(
                        f"ComfyUI job {prompt_id} failed: "
                        f"{status.get('messages', status)}"
                    )
            time.sleep(self.poll_interval)
        raise GenerationPendingError(
            prompt_id,
            f"ComfyUI job {prompt_id} is still running; retry to resume polling.",
        )

    def _load_workflow(self) -> dict[str, Any]:
        if not self.workflow_path.is_file():
            raise LocalServiceError(
                "Set SALMA_COMFYUI_WORKFLOW to a ComfyUI API-format workflow JSON. "
                "Export the API prompt graph from ComfyUI and configure node mappings."
            )
        try:
            workflow = json.loads(self.workflow_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise LocalServiceError(f"Cannot load ComfyUI workflow: {exc}") from exc
        if isinstance(workflow, dict) and isinstance(workflow.get("prompt"), dict):
            workflow = workflow["prompt"]
        if not isinstance(workflow, dict) or not workflow:
            raise LocalServiceError("ComfyUI workflow JSON must contain a prompt graph.")
        return workflow

    def _apply_inputs(
        self,
        workflow: dict[str, Any],
        request: GenerationRequest,
    ) -> None:
        if "prompt" not in self.input_map:
            raise LocalServiceError(
                "Set SALMA_COMFYUI_INPUT_MAP with at least the prompt node mapping; "
                "ComfyUI node IDs vary by workflow."
            )
        values: dict[str, Any] = {
            "prompt": request.prompt,
            "duration": request.duration_sec,
            "frames": round(
                request.duration_sec * float(request.parameters.get("fps", 24))
            ),
            "fps": request.parameters.get("fps", 24),
            "width": request.parameters.get("width"),
            "height": request.parameters.get("height"),
            "seed": int.from_bytes(
                request.shot_id.encode("utf-8")[:4].ljust(4, b"0"), "big"
            ),
            "start_image": request.start_frame,
            "end_image": request.end_frame,
            "input_frames": list(request.input_frames),
            "source_video": request.source_video,
            "references": list(request.asset_uris),
        }
        for field, destination in self.input_map.items():
            if field not in values or values[field] is None:
                continue
            try:
                node_id, input_name = destination.split(".", 1)
                node_inputs = workflow[node_id]["inputs"]
            except (ValueError, KeyError, TypeError) as exc:
                raise LocalServiceError(
                    f"Invalid ComfyUI input mapping {field}={destination!r}."
                ) from exc
            value = values[field]
            if field in {"start_image", "end_image"} and value:
                value = self._upload_image(str(value))
            elif field in {"references", "input_frames"} and value:
                value = [self._upload_image(str(path)) for path in value]
            node_inputs[input_name] = value

    def _upload_image(self, image_path: str) -> str:
        parsed = urlparse(image_path)
        if parsed.scheme in {"http", "https"}:
            raise LocalServiceError(
                "ComfyUI image inputs must be local files or previously uploaded names."
            )
        path = Path(image_path)
        if not path.is_file():
            raise LocalServiceError(f"ComfyUI reference image not found: {image_path}")
        boundary = f"----salma{uuid.uuid4().hex}"
        filename = path.name
        content = path.read_bytes()
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
        req = Request(
            f"{self.base_url}/upload/image",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=self.request_timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise LocalServiceError(f"ComfyUI image upload failed: {exc}") from exc
        name = result.get("name")
        if not isinstance(name, str) or not name:
            raise LocalServiceError(f"ComfyUI image upload returned no name: {result!r}")
        return name

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        data = None if payload is None else json.dumps(payload).encode()
        req = Request(
            url,
            data=data,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method=method,
        )
        try:
            with urlopen(req, timeout=self.request_timeout) as response:
                raw = response.read()
                return json.loads(raw.decode()) if raw else {}
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise LocalServiceError(f"ComfyUI request failed ({path}): {exc}") from exc

    @staticmethod
    def _find_video_output(entry: dict[str, Any]) -> dict[str, str] | None:
        outputs = entry.get("outputs", {})
        if not isinstance(outputs, dict):
            return None
        for output in outputs.values():
            if not isinstance(output, dict):
                continue
            for key in ("videos", "gifs"):
                media = output.get(key)
                if isinstance(media, list):
                    for item in media:
                        if isinstance(item, dict) and item.get("filename"):
                            return {
                                "filename": str(item["filename"]),
                                "subfolder": str(item.get("subfolder", "")),
                                "type": str(item.get("type", "output")),
                            }
            for key in ("video", "video_url"):
                value = output.get(key)
                if isinstance(value, str) and value:
                    return {"url": value}
        return None

    def _download_video(
        self,
        info: dict[str, str],
        request: GenerationRequest,
    ) -> str:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(info.get("filename", "clip.mp4")).suffix or ".mp4"
        safe_project = re.sub(r"[^a-zA-Z0-9_-]", "_", request.project_id)
        safe_shot = re.sub(r"[^a-zA-Z0-9_-]", "_", request.shot_id)
        destination = self.output_dir / safe_project / f"{safe_shot}{suffix}"
        destination.parent.mkdir(parents=True, exist_ok=True)
        if "url" in info:
            download_url = urljoin(f"{self.base_url}/", info["url"])
        else:
            query = urlencode(
                {
                    "filename": info["filename"],
                    "subfolder": info.get("subfolder", ""),
                    "type": info.get("type", "output"),
                }
            )
            download_url = f"{self.base_url}/view?{query}"
        try:
            with urlopen(download_url, timeout=self.request_timeout) as response:
                payload = response.read()
        except (HTTPError, URLError, TimeoutError) as exc:
            raise LocalServiceError(f"ComfyUI video download failed: {exc}") from exc
        destination.write_bytes(payload)
        return str(destination.resolve())


class LocalAudioGenerator:
    """Minimal JSON/HTTP adapter for locally hosted TTS and music APIs."""

    def __init__(
        self,
        tts_endpoint: str | None = None,
        music_endpoint: str | None = None,
        output_dir: str | Path | None = None,
        timeout: int = 180,
    ) -> None:
        self.tts_endpoint = tts_endpoint or os.environ.get("SALMA_TTS_ENDPOINT", "")
        self.music_endpoint = music_endpoint or os.environ.get(
            "SALMA_MUSIC_ENDPOINT", ""
        )
        self.output_dir = Path(
            output_dir
            or os.environ.get(
                "SALMA_VIDEO_MEDIA_DIR",
                workspace_root() / "media",
            )
        )
        self.timeout = timeout

    def health(self, timeout: float = 1.5) -> dict[str, Any]:
        return {
            "tts": self._endpoint_health(self.tts_endpoint, timeout),
            "music": self._endpoint_health(self.music_endpoint, timeout),
        }

    @staticmethod
    def _endpoint_health(endpoint: str, timeout: float) -> dict[str, str]:
        if not endpoint:
            return {"status": "not_configured"}
        base = endpoint.rstrip("/")
        health_url = base if base.endswith("/health") else f"{base}/health"
        try:
            request = Request(health_url, method="GET")
            with urlopen(request, timeout=timeout):
                return {"status": "ready", "url": endpoint}
        except (HTTPError, URLError, TimeoutError):
            return {"status": "configured_unreachable", "url": endpoint}

    def generate(self, kind: str, text: str, cue_id: str) -> dict[str, str]:
        if kind in {"dialogue", "voiceover"}:
            endpoint = self.tts_endpoint
        elif kind == "music":
            endpoint = self.music_endpoint
        else:
            raise ValueError("Local generation is supported for dialogue, voiceover, and music.")
        if not endpoint:
            raise LocalServiceError(
                "Configure SALMA_TTS_ENDPOINT or SALMA_MUSIC_ENDPOINT for local audio generation."
            )
        if not text.strip():
            raise ValueError("Audio cue text or prompt is required.")
        body = {"text": text, "prompt": text, "kind": kind, "cue_id": cue_id}
        request = Request(
            endpoint,
            data=json.dumps(body).encode(),
            headers={"Accept": "application/json, audio/*", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = response.read(100_000_001)
                content_type = response.headers.get("Content-Type", "")
        except (HTTPError, URLError, TimeoutError) as exc:
            raise LocalServiceError(f"Local audio generation failed: {exc}") from exc
        if len(payload) > 100_000_000:
            raise LocalServiceError("Generated audio exceeded the 100 MB safety limit.")

        if "json" in content_type or payload.lstrip().startswith(b"{"):
            try:
                data = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise LocalServiceError("Audio endpoint returned invalid JSON.") from exc
            encoded = data.get("audio_base64")
            if isinstance(encoded, str):
                try:
                    payload = base64.b64decode(encoded, validate=True)
                except ValueError as exc:
                    raise LocalServiceError("Audio endpoint returned invalid base64.") from exc
                content_type = str(data.get("mime_type", "audio/wav"))
            elif isinstance(data.get("audio_url") or data.get("url"), str):
                audio_url = str(data.get("audio_url") or data.get("url"))
                with urlopen(audio_url, timeout=self.timeout) as audio_response:
                    payload = audio_response.read(100_000_001)
                    content_type = audio_response.headers.get("Content-Type", content_type)
            else:
                raise LocalServiceError(
                    "Audio JSON must contain audio_base64 or audio_url/url."
                )
        extension = {
            "audio/wav": ".wav",
            "audio/x-wav": ".wav",
            "audio/mpeg": ".mp3",
            "audio/mp3": ".mp3",
            "audio/ogg": ".ogg",
            "audio/flac": ".flac",
        }.get(content_type.split(";", 1)[0].lower(), ".wav")
        target = self.output_dir / "audio" / f"{re.sub(r'[^a-zA-Z0-9_-]', '_', cue_id)}{extension}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        return {"uri": str(target.resolve()), "mime_type": content_type}
