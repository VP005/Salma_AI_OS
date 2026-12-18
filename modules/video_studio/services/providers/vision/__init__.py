from ..optional import optional_component_status
from ....render_engine import MediaGenProvider


class VisionProviderStatus:
    """Reports installed vision libraries without implying they are wired."""

    @staticmethod
    def health():
        return {
            "local_reference_motion": {
                "available": True,
                "method": "FFmpeg Ken Burns from user-provided stills",
                "ai_synthesis": False,
            },
            "optional_engines": optional_component_status()["vision"],
        }


__all__ = ["MediaGenProvider", "VisionProviderStatus"]
