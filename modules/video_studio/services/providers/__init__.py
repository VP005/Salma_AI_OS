from __future__ import annotations

import os
from typing import Any

from ...local_adapters import OllamaDirector
from ...providers import (
    DryRunVideoProvider,
    HTTPVideoProvider,
    MockVideoProvider,
    UnavailableVideoProvider,
    VideoProvider,
)
from ...render_engine import FFmpegRenderEngine, MediaGenProvider


class OllamaProvider:
    """Named Ollama adapter for bilingual screenplay and shot-list requests."""

    def __init__(self, director: OllamaDirector | None = None) -> None:
        self.director = director or OllamaDirector()
        self.capabilities = {
            "scenario_breakdown": True,
            "shot_json": True,
            "arabic_dialogue_and_voiceover_cues": True,
            "vision_input": "model_dependent",
        }

    def health(self) -> dict[str, Any]:
        return self.director.health()

    def generate_project(self, idea: str, **kwargs: Any):
        return self.director.generate_project(idea, **kwargs)

    def generate_shot_variations(self, prompt: str, count: int = 3) -> list[str]:
        return self.director.generate_shot_variations(prompt, count=count)


class ProviderRegistry:
    """Explicit provider registry; unavailable integrations never fall back silently."""

    def __init__(
        self,
        ffmpeg_engine: FFmpegRenderEngine | None = None,
        providers: dict[str, VideoProvider] | None = None,
    ) -> None:
        self.ffmpeg_engine = ffmpeg_engine or FFmpegRenderEngine()
        self.providers: dict[str, VideoProvider] = {
            "mock": MockVideoProvider(),
            "dry_run": DryRunVideoProvider(),
            "ffmpeg_image_motion": MediaGenProvider(self.ffmpeg_engine),
        }
        self.providers.update(providers or {})

    def register(self, provider_id: str, provider: VideoProvider) -> None:
        if not provider_id.strip():
            raise ValueError("provider_id must not be empty.")
        self.providers[provider_id] = provider

    def get(self, provider_id: str) -> VideoProvider:
        try:
            return self.providers[provider_id]
        except KeyError as exc:
            raise RuntimeError(f"Provider '{provider_id}' is not registered.") from exc

    def status(self) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {
            "mock": {
                "status": "dry_run_only",
                "ready": True,
                "generates_mp4": False,
                "label": "Deterministic mock",
            },
            "dry_run": {
                "status": "dry_run_only",
                "ready": True,
                "generates_mp4": False,
                "label": "Dry run",
            },
        }
        engine = self.ffmpeg_engine.health()
        media_provider = self.providers["ffmpeg_image_motion"]
        result["ffmpeg_image_motion"] = {
            "status": "supported_locally" if engine["status"] == "ready" else "offline",
            "ready": engine["status"] == "ready",
            "generates_mp4": bool(getattr(media_provider, "capabilities", {}).get("generates_real_video")),
            "capabilities": getattr(media_provider, "capabilities", {}),
            **engine,
        }
        for key, label, endpoint_key in (
            ("ollama", "Ollama", "SALMA_OLLAMA_URL"),
            ("comfyui", "ComfyUI", "SALMA_COMFYUI_URL"),
        ):
            result[key] = {
                "status": "via_http" if os.environ.get(endpoint_key) else "offline",
                "ready": bool(os.environ.get(endpoint_key)),
                "generates_mp4": key == "comfyui",
                "label": label,
                "endpoint_configured": bool(os.environ.get(endpoint_key)),
            }
        for key in ("kling", "wan", "veo", "local"):
            endpoint = os.environ.get(f"SALMA_{key.upper()}_ENDPOINT")
            result[key] = {
                "status": "via_http" if endpoint else "needs_configuration",
                "ready": bool(endpoint),
                "generates_mp4": bool(endpoint),
                "endpoint_configured": bool(endpoint),
                "credential_present": bool(
                    os.environ.get(f"SALMA_{key.upper()}_API_KEY")
                ),
            }
        for key, details in result.items():
            details["capability_flags"] = {
                "REAL": bool(details.get("generates_mp4")),
                "LOCAL_OLLAMA": key == "ollama",
                "FFMPEG": key == "ffmpeg_image_motion" or bool(details.get("ffmpeg_path")),
                "MOCK": key in {"mock", "dry_run"},
            }
        return result


__all__ = [
    "FFmpegRenderEngine",
    "HTTPVideoProvider",
    "MediaGenProvider",
    "MockVideoProvider",
    "OllamaProvider",
    "ProviderRegistry",
    "UnavailableVideoProvider",
    "VideoProvider",
]
