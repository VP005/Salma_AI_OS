from __future__ import annotations

import base64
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


class UniRigAdapter:
    def __init__(
        self,
        endpoint: str | None = None,
        *,
        timeout: float = 90,
        retries: int = 2,
        max_model_bytes: int = 20 * 1024 * 1024,
    ) -> None:
        configured = endpoint or os.environ.get("SALMA_UNIRIG_ENDPOINT")
        self.endpoint = validate_http_url(configured) if configured else None
        self.timeout = timeout
        self.retries = retries
        self.max_model_bytes = max_model_bytes

    def capability(self) -> dict[str, Any]:
        return {
            "label": "UniRig character auto-rig",
            "state": endpoint_state(self.endpoint),
            "available": bool(self.endpoint),
            "endpoint_configured": bool(self.endpoint),
            "note": "Character rigging adapter; no endpoint means dry-run only.",
        }

    def health(self) -> dict[str, Any]:
        return {"label": "UniRig", **probe_endpoint(self.endpoint)}

    def auto_rig(
        self,
        character_asset_id: str,
        model_path: str | Path,
        *,
        rig_type: str = "humanoid",
    ) -> dict[str, Any]:
        path = Path(model_path).expanduser()
        if not character_asset_id.strip():
            raise ValueError("A character asset ID is required.")
        if rig_type not in {"humanoid", "creature", "quadruped"}:
            raise ValueError("Rig type must be humanoid, creature, or quadruped.")
        if not path.is_file():
            raise ValueError("Auto-rig requires an existing local model file.")
        if path.stat().st_size > self.max_model_bytes:
            raise ValueError("Model exceeds the configured auto-rig size limit.")
        job_id = str(uuid.uuid4())
        if not self.endpoint:
            return {
                "ok": True,
                "state": "dry_run_only",
                "status": "planned",
                "job_id": job_id,
                "character_asset_id": character_asset_id,
                "rig_type": rig_type,
                "message": "No skeleton was generated; configure SALMA_UNIRIG_ENDPOINT.",
            }
        payload = {
            "job_id": job_id,
            "character_asset_id": character_asset_id,
            "model_name": path.name,
            "model_base64": base64.b64encode(path.read_bytes()).decode("ascii"),
            "rig_type": rig_type,
        }
        api_key = os.environ.get("SALMA_UNIRIG_API_KEY", "").strip()
        try:
            result = request_json(
                urljoin(f"{self.endpoint}/", "auto-rig"),
                payload,
                timeout=self.timeout,
                retries=self.retries,
                headers={"Authorization": f"Bearer {api_key}"} if api_key else None,
            )
            if not isinstance(result, dict):
                raise AdapterError("UniRig response must be an object.")
            status = str(result.get("status", "complete"))
            if status.casefold() in {"failed", "error", "cancelled"}:
                raise AdapterError(
                    f"UniRig failed: {result.get('error', status)}"
                )
            return {
                "ok": True,
                "state": endpoint_state(self.endpoint),
                "status": status,
                "job_id": str(result.get("job_id", job_id)),
                "character_asset_id": character_asset_id,
                "rig": compact_result(result),
            }
        except AdapterError as exc:
            return {
                "ok": False,
                "state": "dry_run_only",
                "status": "failed",
                "job_id": job_id,
                "character_asset_id": character_asset_id,
                "error": str(exc),
                "fallback": "Character asset remains unchanged; retry after service recovery.",
            }
