from ..optional import optional_component_status
from ....local_adapters import LocalAudioGenerator


class AudioProviderStatus:
    """Reports local audio service and optional DSP/Arabic typography packages."""

    @staticmethod
    def health(generator: LocalAudioGenerator | None = None):
        local = generator.health() if generator else {
            "tts": {"status": "needs_configuration"},
            "music": {"status": "needs_configuration"},
        }
        return {
            **local,
            "optional_engines": optional_component_status()["audio"],
        }


__all__ = ["AudioProviderStatus", "LocalAudioGenerator"]
