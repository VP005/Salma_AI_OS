import random


def eased_curve(duration: float, easing: str = "smoothstep", samples: int = 60) -> list[dict]:
    if duration <= 0 or samples < 2:
        raise ValueError("duration and samples must be positive")
    points = []
    for index in range(samples):
        t = index / (samples - 1)
        if easing == "ease_in":
            value = t * t
        elif easing == "ease_out":
            value = 1 - (1 - t) * (1 - t)
        else:
            value = t * t * (3 - 2 * t)
        points.append({"time": duration * t, "value": value})
    return points


def gravity_curve(duration: float, gravity: float = 9.81, initial_velocity: float = 0.0, samples: int = 60) -> list[dict]:
    if duration <= 0 or samples < 2:
        raise ValueError("duration and samples must be positive")
    return [
        {
            "time": duration * index / (samples - 1),
            "height": initial_velocity * duration * index / (samples - 1)
            - 0.5 * gravity * (duration * index / (samples - 1)) ** 2,
        }
        for index in range(samples)
    ]


def handheld_curve(duration: float, seed: int, amplitude: float = 0.02, samples: int = 60) -> list[dict]:
    rng = random.Random(seed)
    return [
        {
            "time": duration * index / (samples - 1),
            "x": (rng.random() * 2 - 1) * amplitude,
            "y": (rng.random() * 2 - 1) * amplitude,
        }
        for index in range(samples)
    ]
