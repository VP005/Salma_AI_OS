from __future__ import annotations

import importlib.util
import shutil
from typing import Any


OPTIONAL_COMPONENTS: dict[str, dict[str, tuple[str, ...]]] = {
    "physics": {
        "PyBullet": ("pybullet",),
        "Bullet bindings": ("pybullet",),
        "MuJoCo": ("mujoco",),
        "PhysX / USD": ("pxr", "physx"),
        "Blender Python API": ("bpy",),
        "Taichi": ("taichi",),
        "PyVista": ("pyvista",),
        "VTK": ("vtk",),
        "SciPy": ("scipy",),
        "NumPy": ("numpy",),
        "OpenCV": ("cv2",),
        "Manim": ("manim",),
        "Cairo": ("cairo",),
        "Pillow": ("PIL",),
        "Matplotlib": ("matplotlib",),
    },
    "vision": {
        "Diffusers": ("diffusers",),
        "PyTorch": ("torch",),
        "Accelerate": ("accelerate",),
        "ONNX Runtime": ("onnxruntime",),
        "MediaPipe": ("mediapipe",),
        "InsightFace": ("insightface",),
        "Segment Anything": ("segment_anything",),
        "Kornia": ("kornia",),
        "Albumentations": ("albumentations",),
        "Real-ESRGAN": ("realesrgan",),
        "RIFE": ("rife",),
        "scikit-image": ("skimage",),
        "imageio": ("imageio",),
    },
    "audio": {
        "Librosa": ("librosa",),
        "SoundFile": ("soundfile",),
        "pydub": ("pydub",),
        "torchaudio": ("torchaudio",),
        "pedalboard": ("pedalboard",),
        "webrtcvad": ("webrtcvad",),
        "PyAV": ("av",),
        "Arabic reshaper": ("arabic_reshaper",),
        "python-bidi": ("bidi",),
        "fontTools": ("fontTools",),
        "pysrt": ("pysrt",),
        "webvtt": ("webvtt",),
    },
    "graph_and_workers": {
        "NetworkX": ("networkx",),
        "Pydantic": ("pydantic",),
        "orjson": ("orjson",),
        "Celery": ("celery",),
        "RQ": ("rq",),
        "psutil": ("psutil",),
        "Rich": ("rich",),
        "tqdm": ("tqdm",),
        "pytest": ("pytest",),
        "ruff": ("ruff",),
        "mypy": ("mypy",),
    },
}


def optional_component_status() -> dict[str, Any]:
    groups: dict[str, Any] = {}
    for group, components in OPTIONAL_COMPONENTS.items():
        group_status = {}
        for label, modules in components.items():
            found = []
            for module in modules:
                try:
                    if importlib.util.find_spec(module) is not None:
                        found.append(module)
                except (ImportError, ModuleNotFoundError, ValueError):
                    continue
            group_status[label] = {
                "available": bool(found),
                "modules": found,
                "integration": "optional adapter not enabled by this installation",
            }
        groups[group] = group_status
    groups["runtime"] = {
        "Blender executable": {
            "available": shutil.which("blender") is not None,
            "path": shutil.which("blender"),
            "integration": "not invoked automatically",
        },
        "FFmpeg": {
            "available": bool(shutil.which("ffmpeg")),
            "path": shutil.which("ffmpeg"),
            "integration": "FFmpegRenderEngine",
        },
        "SQLite": {
            "available": True,
            "integration": "RenderQueue",
        },
    }
    return groups
