from __future__ import annotations

import base64
import mimetypes
import os
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin

from ._http import (
    AdapterError,
    compact_result,
    endpoint_state,
    probe_endpoint,
    request_json,
    validate_http_url,
)


class Hunyuan3DAdapter:
    def __init__(
        self,
        endpoint: str | None = None,
        *,
        timeout: float = 90,
        retries: int = 2,
        max_image_bytes: int = 12 * 1024 * 1024,
        poll_interval: float = 0.25,
    ) -> None:
        configured = endpoint or os.environ.get("SALMA_HUNYUAN3D_ENDPOINT")
        self.endpoint = validate_http_url(configured) if configured else None
        self.timeout = timeout
        self.retries = retries
        self.max_image_bytes = max_image_bytes
        self.poll_interval = poll_interval

    def capability(self) -> dict[str, Any]:
        return {
            "label": "Hunyuan 3D image-to-model",
            "state": endpoint_state(self.endpoint),
            "available": bool(self.endpoint),
            "endpoint_configured": bool(self.endpoint),
            "stages": ["geometry", "texturing"],
            "note": "Two-stage image-to-3D adapter; no endpoint means dry-run only.",
        }

    def health(self) -> dict[str, Any]:
        return {"label": "Hunyuan 3D", **probe_endpoint(self.endpoint)}

    def image_to_3d(
        self,
        image_path: str | Path,
        *,
        asset_id: str | None = None,
        prompt: str = "",
    ) -> dict[str, Any]:
        path = Path(image_path).expanduser()
        if not path.is_file():
            raise ValueError("Image-to-3D requires an existing reference image.")
        if path.stat().st_size > self.max_image_bytes:
            raise ValueError("Reference image exceeds the configured image-to-3D size limit.")
        if not self.endpoint:
            return {
                "ok": True,
                "state": "dry_run_only",
                "status": "planned",
                "job_id": str(uuid.uuid4()),
                "asset_id": asset_id,
                "stages": [
                    {"name": "geometry", "status": "planned"},
                    {"name": "texturing", "status": "planned"},
                ],
                "message": "No model was generated; configure SALMA_HUNYUAN3D_ENDPOINT.",
            }
        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        payload = {
            "asset_id": asset_id,
            "image_name": path.name,
            "image_mime_type": mime_type,
            "image_base64": base64.b64encode(path.read_bytes()).decode("ascii"),
            "prompt": prompt[:2000],
        }
        api_key = os.environ.get("SALMA_HUNYUAN3D_API_KEY", "").strip()
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
        job_id = str(uuid.uuid4())
        stages = []
        try:
            geometry = self._run_stage("geometry", payload, headers)
            geometry_summary = compact_result(geometry)
            stages.append(
                {
                    "name": "geometry",
                    "status": "complete",
                    "result": geometry_summary,
                }
            )
            texture_payload = {
                "asset_id": asset_id,
                "geometry": geometry_summary,
                "prompt": prompt[:2000],
            }
            texturing = self._run_stage("texturing", texture_payload, headers)
            stages.append(
                {"name": "texturing", "status": "complete", "result": compact_result(texturing)}
            )
            return {
                "ok": True,
                "state": endpoint_state(self.endpoint),
                "status": "complete",
                "job_id": job_id,
                "asset_id": asset_id,
                "stages": stages,
                "model": compact_result(texturing.get("model"))
                if isinstance(texturing, dict)
                else compact_result(texturing),
                "textures": compact_result(texturing.get("textures", []))
                if isinstance(texturing, dict)
                else [],
            }
        except AdapterError as exc:
            if len(stages) < 2:
                stages.append({"name": "texturing" if stages else "geometry", "status": "failed"})
            return {
                "ok": False,
                "state": "dry_run_only",
                "status": "failed",
                "job_id": job_id,
                "asset_id": asset_id,
                "stages": stages,
                "error": str(exc),
                "fallback": "No model artifact is claimed; retry after verifying the configured service.",
            }

    def _run_stage(
        self,
        stage: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> Any:
        endpoint = urljoin(f"{self.endpoint}/", f"image-to-3d/{stage}")
        response = request_json(
            endpoint,
            payload,
            timeout=self.timeout,
            retries=self.retries,
            headers=headers,
        )
        if not isinstance(response, dict):
            raise AdapterError(f"Hunyuan 3D {stage} response must be an object.")
        job_id = response.get("job_id")
        if not job_id or response.get("status") in {"complete", "completed", "success"}:
            return response
        if response.get("status") not in {"queued", "pending", "running"}:
            raise AdapterError(f"Hunyuan 3D {stage} returned an unsupported status.")
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            time.sleep(self.poll_interval)
            result = request_json(
                urljoin(f"{self.endpoint}/", f"jobs/{quote(str(job_id), safe='')}"),
                timeout=min(self.timeout, 10),
                retries=self.retries,
                headers=headers,
            )
            if not isinstance(result, dict):
                raise AdapterError("Hunyuan 3D job status must be an object.")
            if result.get("status") in {"complete", "completed", "success"}:
                return result
            if result.get("status") in {"failed", "error", "cancelled"}:
                raise AdapterError(
                    f"Hunyuan 3D {stage} failed: {result.get('error', result.get('status'))}"
                )
        raise AdapterError(f"Hunyuan 3D {stage} polling timed out.")
