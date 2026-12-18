from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Protocol

from .models import GENERATION_MODES


@dataclass
class GenerationRequest:
    project_id: str
    shot_id: str
    prompt: str
    mode: str
    duration_sec: float
    asset_refs: list[str] = field(default_factory=list)
    input_frames: list[str] = field(default_factory=list)
    start_frame: str | None = None
    end_frame: str | None = None
    source_video: str | None = None
    parameters: dict[str, object] = field(default_factory=dict)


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


class GenerationRouter:
    def __init__(self, provider: VideoProvider) -> None:
        self.provider = provider

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.mode not in GENERATION_MODES:
            raise ValueError(f"Unsupported generation mode: {request.mode}")
        return self.provider.generate(request)
