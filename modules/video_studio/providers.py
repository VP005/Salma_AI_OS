from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from urllib.parse import quote
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import GENERATION_MODES


@dataclass
class GenerationRequest:
    project_id: str
    shot_id: str
    prompt: str
    mode: str
    duration_sec: float
    asset_refs: list[str] = field(default_factory=list)
    asset_uris: list[str] = field(default_factory=list)
    input_frames: list[str] = field(default_factory=list)
    start_frame: str | None = None
    end_frame: str | None = None
    source_video: str | None = None
    parameters: dict[str, object] = field(default_factory=dict)
    job_id: str | None = None


@dataclass
class GenerationResult:
    output_uri: str
    provider: str
    metadata: dict[str, str] = field(default_factory=dict)


class VideoProvider(Protocol):
    def generate(self, request: GenerationRequest) -> GenerationResult: ...


class MockVideoProvider:
    """Deterministic provider that produces identifiers, not video files."""

    name = "mock"

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.mode not in GENERATION_MODES:
            raise ValueError(f"Unsupported generation mode: {request.mode}")
        if not request.prompt.strip():
            raise ValueError("Generation prompt must not be empty.")
        if request.mode == "frames_to_video" and not (
            request.input_frames or request.start_frame or request.end_frame
        ):
            raise ValueError("frames_to_video requires a start or end frame.")
        if request.mode == "references_to_video" and not request.asset_refs:
            raise ValueError("references_to_video requires at least one asset ref.")
        if request.mode in {"video_to_video", "extend"} and not request.source_video:
            raise ValueError(f"{request.mode} requires a source video.")
        seed = "|".join(
            [
                request.project_id,
                request.shot_id,
                request.prompt,
                request.mode,
                str(request.duration_sec),
                *request.asset_refs,
                *request.asset_uris,
                *request.input_frames,
                request.start_frame or "",
                request.end_frame or "",
                request.source_video or "",
                json.dumps(request.parameters, sort_keys=True, separators=(",", ":")),
            ]
        )
        digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]
        return GenerationResult(
            output_uri=f"mock://video/{digest}.mp4",
            provider=self.name,
            metadata={"deterministic": "true"},
        )


class DryRunVideoProvider(MockVideoProvider):
    name = "dry-run"


class UnavailableVideoProvider:
    def __init__(self, provider_name: str, credential_env: str) -> None:
        self.provider_name = provider_name
        self.credential_env = credential_env

    def generate(self, request: GenerationRequest) -> GenerationResult:
        raise RuntimeError(
            f"{self.provider_name} is a provider template only; its adapter is not "
            f"installed. Configure {self.credential_env} and an adapter to generate."
        )


class HTTPVideoProvider:
    """Connect a generic HTTP video endpoint without storing credentials."""

    def __init__(
        self,
        provider_name: str,
        endpoint_env: str,
        api_key_env: str,
        timeout: float = 300,
        retries: int = 2,
        retry_backoff: float = 0.5,
    ) -> None:
        self.provider_name = provider_name
        self.endpoint_env = endpoint_env
        self.api_key_env = api_key_env
        self.timeout = float(os.environ.get("SALMA_HTTP_PROVIDER_TIMEOUT", timeout))
        self.retries = max(
            0,
            int(os.environ.get("SALMA_HTTP_PROVIDER_RETRIES", retries)),
        )
        self.retry_backoff = max(
            0.0,
            float(os.environ.get("SALMA_HTTP_PROVIDER_RETRY_BACKOFF", retry_backoff)),
        )

    def generate(self, request: GenerationRequest) -> GenerationResult:
        endpoint = os.environ.get(self.endpoint_env, "").strip()
        if not endpoint:
            raise RuntimeError(
                f"{self.provider_name} endpoint is not configured. Set "
                f"{self.endpoint_env} to a compatible video-generation HTTP endpoint."
            )
        payload = {
            "prompt": request.prompt,
            "mode": request.mode,
            "duration": request.duration_sec,
            "assets": request.asset_refs,
            "asset_uris": request.asset_uris,
            "input_frames": request.input_frames,
            "start_frame": request.start_frame,
            "end_frame": request.end_frame,
            "source_video": request.source_video,
            "parameters": request.parameters,
        }
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        api_key = os.environ.get(self.api_key_env, "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        http_request = Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        for attempt in range(self.retries + 1):
            try:
                with urlopen(http_request, timeout=self.timeout) as response:
                    response_data = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace").strip()
                if exc.code not in {408, 425, 429, 500, 502, 503, 504} or attempt == self.retries:
                    raise RuntimeError(
                        f"{self.provider_name} returned HTTP {exc.code}: "
                        f"{detail or exc.reason}"
                    ) from exc
                last_error: Exception = exc
            except (URLError, TimeoutError) as exc:
                if attempt == self.retries:
                    raise RuntimeError(
                        f"{self.provider_name} endpoint could not be reached "
                        f"after {attempt + 1} attempts: {exc}"
                    ) from exc
                last_error = exc
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    f"{self.provider_name} returned invalid JSON: {exc}"
                ) from exc
            time.sleep(self.retry_backoff * (2**attempt))
        else:
            raise RuntimeError(
                f"{self.provider_name} endpoint failed after retries: {last_error}"
            )

        output_uri = _response_output_uri(response_data)
        if not output_uri:
            raise RuntimeError(
                f"{self.provider_name} returned no output URL or URI "
                "(expected output_uri, video_uri, url, or data[0].url)."
            )
        return GenerationResult(
            output_uri=str(output_uri),
            provider=self.provider_name,
            metadata={"endpoint": "configured"},
        )


class KlingVideoProvider:
    """Configurable Kling/Kling 4.5-compatible HTTP adapter.

    Kling does not expose one stable public contract in this repository, so
    endpoint and status URLs are supplied by the user. The adapter supports
    direct output URLs and asynchronous task responses without storing API
    credentials or claiming model availability.
    """

    name = "kling"

    def __init__(
        self,
        endpoint: str | None = None,
        *,
        api_key_env: str = "SALMA_KLING_API_KEY",
        timeout: float | None = None,
        retries: int | None = None,
        poll_timeout: float | None = None,
        poll_interval: float | None = None,
        output_dir: str | Path | None = None,
    ) -> None:
        self.endpoint = (
            endpoint
            or os.environ.get("SALMA_KLING_ENDPOINT", "")
        ).strip().rstrip("/")
        self.api_key_env = api_key_env
        self.timeout = float(
            os.environ.get(
                "SALMA_KLING_TIMEOUT",
                timeout if timeout is not None else os.environ.get(
                    "SALMA_HTTP_PROVIDER_TIMEOUT", "300"
                ),
            )
        )
        self.retries = max(
            0,
            int(os.environ.get(
                "SALMA_KLING_RETRIES",
                retries if retries is not None else os.environ.get(
                    "SALMA_HTTP_PROVIDER_RETRIES", "2"
                ),
            )),
        )
        self.poll_timeout = float(
            os.environ.get(
                "SALMA_KLING_POLL_TIMEOUT",
                poll_timeout if poll_timeout is not None else "900",
            )
        )
        self.poll_interval = max(
            0.25,
            float(os.environ.get(
                "SALMA_KLING_POLL_INTERVAL",
                poll_interval if poll_interval is not None else "2",
            )),
        )
        self.status_template = os.environ.get(
            "SALMA_KLING_STATUS_ENDPOINT_TEMPLATE", ""
        ).strip()
        self.output_dir = Path(
            output_dir
            or os.environ.get(
                "SALMA_KLING_OUTPUT_DIR",
                os.environ.get(
                    "SALMA_VIDEO_MEDIA_DIR",
                    str(Path(os.environ.get("SALMA_WORKSPACE_ROOT", ".")) / "media"),
                ),
            )
        ).expanduser()

    def health(self) -> dict[str, str]:
        if not self.endpoint:
            return {
                "status": "not_configured",
                "state": "dry_run_only",
            }
        health_url = (
            os.environ.get("SALMA_KLING_HEALTH_ENDPOINT", "").strip()
            or f"{self.endpoint}/health"
        )
        try:
            request = Request(
                health_url,
                headers=self._headers(),
                method="GET",
            )
            with urlopen(request, timeout=min(self.timeout, 5.0)):
                return {
                    "status": "ready",
                    "state": "http_provider",
                    "endpoint": self.endpoint,
                }
        except (HTTPError, URLError, TimeoutError):
            return {
                "status": "configured_unreachable",
                "state": "dry_run_only",
                "endpoint": self.endpoint,
            }

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not self.endpoint:
            raise RuntimeError(
                "Kling endpoint is not configured. Set SALMA_KLING_ENDPOINT "
                "and optionally SALMA_KLING_API_KEY."
            )
        if request.mode not in GENERATION_MODES:
            raise ValueError(f"Unsupported generation mode: {request.mode}")
        if not request.prompt.strip():
            raise ValueError("Kling generation prompt must not be empty.")
        if request.mode == "frames_to_video" and not (
            request.input_frames or request.start_frame or request.end_frame
        ):
            raise ValueError("frames_to_video requires a start or end frame.")
        if request.mode == "references_to_video" and not (
            request.asset_uris or request.asset_refs
        ):
            raise ValueError("references_to_video requires image references.")
        if request.mode in {"video_to_video", "extend"} and not request.source_video:
            raise ValueError(f"{request.mode} requires a source video.")

        payload: dict[str, object] = {
            "prompt": request.prompt,
            "mode": request.mode,
            "duration": request.duration_sec,
            "asset_refs": request.asset_refs,
            "asset_uris": request.asset_uris,
            "input_frames": request.input_frames,
            "start_frame": request.start_frame,
            "end_frame": request.end_frame,
            "source_video": request.source_video,
            "parameters": request.parameters,
            "project_id": request.project_id,
            "shot_id": request.shot_id,
        }
        kling_model = os.environ.get("SALMA_KLING_MODEL", "").strip()
        if kling_model:
            payload["model"] = kling_model

        response = self._post_with_retry(payload)
        task_id = self._task_id(response)
        output_uri = _response_output_uri(response)
        if not output_uri and task_id:
            response = self._poll_task(task_id)
            output_uri = _response_output_uri(response)

        if not output_uri:
            raise RuntimeError(
                "Kling-compatible endpoint returned neither a video URI nor "
                "a resumable completed task result."
            )

        local_uri = self._download_if_http(output_uri, request, task_id)
        metadata = {
            "endpoint": "configured",
            "task_id": task_id or "",
            "model_env": kling_model,
        }
        return GenerationResult(
            output_uri=local_uri,
            provider=self.name,
            metadata=metadata,
        )

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        api_key = os.environ.get(self.api_key_env, "").strip()
        if api_key:
            headers[
                os.environ.get("SALMA_KLING_API_KEY_HEADER", "Authorization")
            ] = (
                api_key
                if os.environ.get("SALMA_KLING_API_KEY_HEADER")
                else f"Bearer {api_key}"
            )
        return headers

    def _post_with_retry(self, payload: dict[str, object]) -> dict[str, object]:
        body = json.dumps(payload).encode("utf-8")
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            request = Request(
                self.endpoint,
                data=body,
                headers=self._headers(),
                method="POST",
            )
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    raw = response.read(50 * 1024 * 1024)
                    if not raw:
                        return {}
                    data = json.loads(raw.decode("utf-8"))
                    return data if isinstance(data, dict) else {"output": data}
            except HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace").strip()
                last_error = RuntimeError(
                    f"Kling-compatible endpoint returned HTTP {exc.code}: "
                    f"{detail or exc.reason}"
                )
                if exc.code not in {408, 425, 429, 500, 502, 503, 504} or attempt == self.retries:
                    raise last_error
            except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt == self.retries:
                    raise RuntimeError(
                        f"Kling-compatible endpoint failed after "
                        f"{attempt + 1} attempts: {exc}"
                    ) from exc
                last_error = exc
            time.sleep(min(0.5 * (2**attempt), 4.0))
        raise RuntimeError(f"Kling-compatible endpoint failed: {last_error}")

    @staticmethod
    def _task_id(data: dict[str, object]) -> str | None:
        for key in ("task_id", "job_id", "id", "request_id"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        nested = data.get("data")
        if isinstance(nested, dict):
            for key in ("task_id", "taskId", "job_id", "id"):
                value = nested.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        return None

    def _poll_task(self, task_id: str) -> dict[str, object]:
        status_template = self.status_template
        if status_template:
            status_url = status_template.replace(
                "{task_id}", quote(task_id, safe="")
            )
        else:
            status_url = f"{self.endpoint}/{quote(task_id, safe='')}"
        deadline = time.monotonic() + self.poll_timeout
        terminal_failure = {"failed", "error", "cancelled", "canceled"}
        terminal_success = {"succeeded", "success", "completed", "complete"}
        last_error: Exception | None = None

        while time.monotonic() < deadline:
            try:
                request = Request(
                    status_url,
                    headers=self._headers(),
                    method="GET",
                )
                with urlopen(request, timeout=min(self.timeout, 30.0)) as response:
                    raw = response.read(50 * 1024 * 1024)
                    data = json.loads(raw.decode("utf-8"))
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
                time.sleep(self.poll_interval)
                continue
            if not isinstance(data, dict):
                last_error = RuntimeError("Kling polling returned a non-object response.")
                time.sleep(self.poll_interval)
                continue
            status = self._poll_status(data)
            if status.casefold() in terminal_success:
                return data
            if status.casefold() in terminal_failure:
                raise RuntimeError(
                    f"Kling task {task_id} failed: "
                    f"{data.get('error') or data.get('message') or status}"
                )
            time.sleep(self.poll_interval)
        raise RuntimeError(
            f"Kling task {task_id} did not complete within "
            f"{self.poll_timeout:g}s"
            + (f": {last_error}" if last_error else "")
        )

    @staticmethod
    def _poll_status(data: dict[str, object]) -> str:
        for key in ("status", "task_status", "taskStatus", "state"):
            value = data.get(key)
            if isinstance(value, str):
                return value
        nested = data.get("data")
        if isinstance(nested, dict):
            for key in ("status", "task_status", "taskStatus", "state"):
                value = nested.get(key)
                if isinstance(value, str):
                    return value
        return "pending"

    def _download_if_http(
        self,
        output_uri: str,
        request: GenerationRequest,
        task_id: str | None,
    ) -> str:
        if not output_uri.startswith(("http://", "https://")):
            return output_uri
        safe_project = "".join(
            char if char.isalnum() or char in "-_" else "_"
            for char in request.project_id
        )[:80] or "project"
        safe_shot = "".join(
            char if char.isalnum() or char in "-_" else "_"
            for char in request.shot_id
        )[:80] or "shot"
        destination_dir = self.output_dir / safe_project
        destination_dir.mkdir(parents=True, exist_ok=True)
        suffix = ".mp4"
        if task_id:
            suffix = f"-{task_id[:32]}{suffix}"
        destination = destination_dir / f"{safe_shot}{suffix}"
        download_request = Request(
            output_uri,
            headers={"Accept": "video/*, application/octet-stream"},
            method="GET",
        )
        try:
            with urlopen(download_request, timeout=self.timeout) as response:
                payload = response.read(100_000_001)
        except (HTTPError, URLError, TimeoutError) as exc:
            raise RuntimeError(
                f"Kling video download failed: {exc}"
            ) from exc
        if len(payload) > 100_000_000:
            raise RuntimeError("Kling video download exceeded the 100 MB safety limit.")
        if not payload:
            raise RuntimeError("Kling video download returned an empty response.")
        destination.write_bytes(payload)
        return str(destination.resolve())


def _response_output_uri(data: object) -> str | None:
    if isinstance(data, str):
        return data
    if not isinstance(data, dict):
        return None
    for key in ("output_uri", "video_uri", "url", "output"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            nested = value.get("url") or value.get("uri")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
    data_items = data.get("data")
    if isinstance(data_items, list):
        for item in data_items:
            if isinstance(item, dict):
                for key in ("url", "uri", "video_url"):
                    value = item.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
    return None


class GenerationRouter:
    def __init__(self, provider: VideoProvider) -> None:
        self.provider = provider

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.mode not in GENERATION_MODES:
            raise ValueError(f"Unsupported generation mode: {request.mode}")
        return self.provider.generate(request)


class PerShotProviderRouter:
    """Route one shot to a provider while keeping mock/dry-run as defaults."""

    def __init__(
        self,
        providers: dict[str, VideoProvider] | None = None,
        routes: dict[str, str] | None = None,
    ) -> None:
        self.providers = providers or {"mock": MockVideoProvider()}
        self.providers.setdefault("mock", MockVideoProvider())
        self.routes = dict(routes or {})
        self.default_provider = self.routes.get("default", "mock")

    def route(self, request: GenerationRequest) -> str:
        explicit = request.parameters.get("provider")
        if isinstance(explicit, str) and explicit:
            provider_name = explicit
        else:
            provider_name = self.routes.get(request.mode, self.default_provider)
        if provider_name not in self.providers:
            raise RuntimeError(
                f"Per-shot route '{provider_name}' is not configured."
            )
        return provider_name

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.mode not in GENERATION_MODES:
            raise ValueError(f"Unsupported generation mode: {request.mode}")
        provider_name = self.route(request)
        result = self.providers[provider_name].generate(request)
        if not result.metadata:
            result.metadata = {}
        result.metadata.setdefault("routed_provider", provider_name)
        return result


class FallbackVideoProvider:
    """Try a configured primary route, then a clearly reported compatible local path."""

    def __init__(
        self,
        primary: VideoProvider,
        fallback: VideoProvider,
        compatible_modes: set[str] | None = None,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.compatible_modes = compatible_modes or {
            "frames_to_video",
            "references_to_video",
        }
        self.name = getattr(primary, "name", type(primary).__name__)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        try:
            return self.primary.generate(request)
        except (RuntimeError, OSError) as primary_error:
            if request.mode not in self.compatible_modes:
                raise
            result = self.fallback.generate(request)
            result.metadata.update(
                {
                    "fallback_used": "true",
                    "fallback_provider": str(
                        getattr(self.fallback, "name", type(self.fallback).__name__)
                    ),
                    "fallback_reason": str(primary_error),
                }
            )
            result.provider = str(
                getattr(self.fallback, "name", type(self.fallback).__name__)
            )
            return result
