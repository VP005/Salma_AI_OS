from __future__ import annotations

from typing import Any

from .models import CapabilityProfile, GENERATION_MODES

MODE_LABELS = {
    "text_to_video": "Text to video",
    "frames_to_video": "Frames to video",
    "references_to_video": "References to video",
    "video_to_video": "Video to video",
    "extend": "Extend",
}

STUDIO_TRAITS = {
    "motion": "Runway-style motion and camera direction",
    "frame_control": "Wan-style start/end frame control",
    "extension": "Flow-style clip extension and timing",
    "dialogue": "Kling-style dialogue/face shot planning",
    "visual_styles": "Pika-style style and visual intensity controls",
    "local_planning": "LTX-style local generation route",
}


def capability_profiles(
    provider_status: dict[str, dict[str, Any]],
    provider_settings: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    profiles: dict[str, dict[str, Any]] = {}
    configured_routes = provider_settings.get("routing", {})
    configured_default = provider_settings.get("video", "mock")
    for provider_id, provider in provider_status.items():
        modes: dict[str, dict[str, str]] = {}
        for mode in GENERATION_MODES:
            if provider_id in {"mock", "dry_run"}:
                status = "dry_run_only"
                note = "Validates and records deterministic IDs; creates no video."
            elif provider_id == "ffmpeg_image_motion":
                provider_capabilities = provider.get("capabilities", {})
                supported_modes = {
                    mode
                    for mode in GENERATION_MODES
                    if provider_capabilities.get(mode) is True
                }
                if provider.get("adapter_ready") and mode in supported_modes:
                    status = "supported_locally"
                    note = "Creates a real Ken Burns clip from a user-provided still; not AI synthesis."
                elif mode in supported_modes:
                    status = "needs_configuration"
                    note = "FFmpeg is missing or not configured."
                else:
                    status = "unsupported"
                    note = "Local image motion does not synthesize video from text."
            elif provider_id == "comfyui":
                configured_modes = set(provider.get("modes", []))
                if mode in configured_modes and provider.get("adapter_ready"):
                    status = "supported_locally"
                    note = "ComfyUI workflow configured."
                elif mode in configured_modes:
                    status = "needs_configuration"
                    note = "ComfyUI workflow or input mapping is not configured."
                else:
                    status = "unsupported"
                    note = "This workflow has not declared support for this mode."
            elif provider.get("endpoint_present"):
                status = "via_http"
                note = "Generic HTTP contract; compatible endpoint required."
            else:
                status = "needs_configuration"
                note = "Configure an endpoint before generation."
            modes[mode] = {
                "label": MODE_LABELS[mode],
                "status": status,
                "note": note,
            }
        profiles[provider_id] = CapabilityProfile(
            provider_id=provider_id,
            label=provider.get("label", provider_id),
            active=provider.get("active", False),
            modes=modes,
            features=list(provider.get("features", [])),
        ).to_dict()

    active_provider = str(configured_routes.get("default", configured_default))
    for trait, description in STUDIO_TRAITS.items():
        status = "prompt_parameters"
        if trait == "local_planning":
            status = (
                "supported_locally"
                if active_provider in {"comfyui", "local"}
                else "available_by_routing"
            )
        profiles.setdefault("_studio_traits", {"traits": {}})["traits"][trait] = {
            "label": description,
            "status": status,
        }
    return profiles
