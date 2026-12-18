from ....motion import MotionEngine, MotionSample
from ..optional import optional_component_status


class PhysicsProvider:
    """Deterministic stdlib motion; heavy simulation engines remain optional."""

    name = "deterministic-motion"
    capabilities = {
        "camera_curves": True,
        "camera_shake": True,
        "parallax_planning": True,
        "gravity_curves": True,
        "pendulum_curves": True,
        "fluid_simulation": False,
        "rigid_body_rendering": False,
    }

    def __init__(self) -> None:
        self.engine = MotionEngine()

    def health(self):
        return {
            "available": True,
            "provider": self.name,
            "capabilities": dict(self.capabilities),
            "optional_engines": optional_component_status()["physics"],
        }


__all__ = ["MotionEngine", "MotionSample", "PhysicsProvider"]
