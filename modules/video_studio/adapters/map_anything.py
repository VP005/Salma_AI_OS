from __future__ import annotations

import base64
import mimetypes
import os
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from ._http import (
    AdapterError,
    compact_result,
    endpoint_state,
    probe_endpoint,
    request_json,
    validate_http_url,
)


class MapAnythingAdapter:
    def __init__(
        self,
        endpoint: str | None = None,
        *,
        timeout: float = 120,
        retries: int = 2,
        max_total_bytes: int = 20 * 1024 * 1024,
        max_images: int = 20,
    ) -> None:
        configured = endpoint or os.environ.get("SALMA_MAP_ANYTHING_ENDPOINT")
        self.endpoint = validate_http_url(configured) if configured else None
        self.timeout = timeout
        self.retries = retries
        self.max_total_bytes = max_total_bytes
        self.max_images = max_images

    def capability(self) -> dict[str, Any]:
        return {
            "label": "Map Anything multi-view reconstruction",
            "state": endpoint_state(self.endpoint),
            "available": bool(self.endpoint),
            "endpoint_configured": bool(self.endpoint),
            "note": "Multi-image metric scene reconstruction adapter; no endpoint means dry-run only.",
        }

    def health(self) -> dict[str, Any]:
        return {"label": "Map Anything", **probe_endpoint(self.endpoint)}

    def reconstruct(
        self,
        images: list[str | Path],
        *,
        unit: str = "meters",
        scene_id: str | None = None,
    ) -> dict[str, Any]:
        if unit not in {"meters", "centimeters", "feet"}:
            raise ValueError("Reconstruction unit must be meters, centimeters, or feet.")
        if len(images) < 2:
            raise ValueError("Map Anything reconstruction requires at least two images.")
        if len(images) > self.max_images:
            raise ValueError(f"At most {self.max_images} images may be submitted.")
        image_payload = []
        total_bytes = 0
        for raw_path in images:
            path = Path(raw_path).expanduser()
            if not path.is_file():
                raise ValueError(f"Reconstruction image does not exist: {path.name}")
            total_bytes += path.stat().st_size
            if total_bytes > self.max_total_bytes:
                raise ValueError("Reconstruction images exceed the total upload size limit.")
            image_payload.append(
                {
                    "name": path.name,
                    "mime_type": mimetypes.guess_type(path.name)[0]
                    or "application/octet-stream",
                    "data_base64": base64.b64encode(path.read_bytes()).decode("ascii"),
                }
            )
        job_id = str(uuid.uuid4())
        if not self.endpoint:
            return {
                "ok": True,
                "state": "dry_run_only",
                "status": "planned",
                "job_id": job_id,
                "scene_id": scene_id,
                "input_count": len(images),
                "unit": unit,
                "validation_report": {
                    "valid": False,
                    "checks": ["image_count", "file_readability"],
                    "errors": ["No metric 3D reconstruction was produced in dry-run mode."],
                },
            }
        api_key = os.environ.get("SALMA_MAP_ANYTHING_API_KEY", "").strip()
        try:
            result = request_json(
                urljoin(f"{self.endpoint}/", "reconstruct"),
                {
                    "job_id": job_id,
                    "scene_id": scene_id,
                    "unit": unit,
                    "images": image_payload,
                },
                timeout=self.timeout,
                retries=self.retries,
                headers={"Authorization": f"Bearer {api_key}"} if api_key else None,
            )
            if not isinstance(result, dict):
                raise AdapterError("Map Anything response must be an object.")
            report = validate_reconstruction(result, unit)
            provider_status = str(result.get("status", "complete"))
            if provider_status.casefold() in {"failed", "error", "cancelled"}:
                report["valid"] = False
                report["errors"].append(
                    f"Provider reconstruction failed: {result.get('error', provider_status)}"
                )
            return {
                "ok": report["valid"],
                "state": endpoint_state(self.endpoint),
                "status": provider_status,
                "job_id": str(result.get("job_id", job_id)),
                "scene_id": scene_id,
                "input_count": len(images),
                "unit": unit,
                "scene": compact_result(result.get("scene")),
                "validation_report": report,
            }
        except AdapterError as exc:
            return {
                "ok": False,
                "state": "dry_run_only",
                "status": "failed",
                "job_id": job_id,
                "scene_id": scene_id,
                "input_count": len(images),
                "validation_report": {
                    "valid": False,
                    "checks": ["image_count", "file_readability"],
                    "errors": [str(exc)],
                },
                "fallback": "No reconstructed scene is claimed; retry after service recovery.",
            }


def validate_reconstruction(result: dict[str, Any], expected_unit: str) -> dict[str, Any]:
    dimensions = result.get("dimensions")
    errors = []
    if not isinstance(dimensions, dict):
        errors.append("Provider response did not include measured dimensions.")
        dimensions = {}
    else:
        for axis in ("width", "height", "depth"):
            value = dimensions.get(axis)
            if not isinstance(value, (int, float)) or value <= 0:
                errors.append(f"Measured {axis} must be a positive number.")
    actual_unit = result.get("unit")
    if actual_unit != expected_unit:
        errors.append(f"Expected units {expected_unit!r}; received {actual_unit!r}.")
    confidence = result.get("confidence")
    if confidence is not None and (
        not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1
    ):
        errors.append("Confidence must be a number between 0 and 1.")
    return {
        "valid": not errors,
        "checks": ["positive_dimensions", "unit_consistency", "confidence_range"],
        "dimensions": dimensions,
        "unit": actual_unit,
        "confidence": confidence,
        "errors": errors,
    }
