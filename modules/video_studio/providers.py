from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from typing import Protocol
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
