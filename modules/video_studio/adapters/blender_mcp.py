from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ._http import AdapterError, endpoint_state, request_json, validate_http_url


class BlenderMCPBridge:
    def __init__(
        self,
        workspace: str | Path,
        endpoint: str | None = None,
        *,
        timeout: float = 20,
        retries: int = 1,
    ) -> None:
        self.workspace = Path(workspace).expanduser().resolve()
        configured = endpoint or os.environ.get("SALMA_BLENDER_MCP_URL")
        self.endpoint = validate_http_url(configured) if configured else None
        self.timeout = timeout
        self.retries = retries
        self.log_path = self.workspace / "state" / "blender_mcp_jobs.jsonl"
        self._lock = threading.Lock()

    def capability(self) -> dict[str, Any]:
        state = endpoint_state(self.endpoint)
        return {
            "label": "Blender MCP scene/room builder",
            "state": state,
            "available": bool(self.endpoint),
            "endpoint_configured": bool(self.endpoint),
            "note": (
                "Local Blender MCP JSON-RPC endpoint configured."
                if self.endpoint
                else "Dry-run records the planned scene command; set SALMA_BLENDER_MCP_URL to execute."
            ),
        }

    def health(self) -> dict[str, Any]:
        if not self.endpoint:
            return {
                "label": "Blender MCP",
                "status": "not_configured",
                "state": "dry_run_only",
            }
        try:
            result = request_json(
                self.endpoint,
                {"jsonrpc": "2.0", "id": "health", "method": "tools/list"},
                timeout=1.5,
                retries=0,
            )
            if isinstance(result, dict) and result.get("error"):
                raise AdapterError(str(result["error"]))
            return {
                "label": "Blender MCP",
                "status": "ready",
                "state": endpoint_state(self.endpoint),
            }
        except AdapterError as exc:
            return {
                "label": "Blender MCP",
                "status": "unreachable",
                "state": "dry_run_only",
                "error": str(exc),
            }

    def build_scene(self, scene: dict[str, Any]) -> dict[str, Any]:
        return self._command("build_scene", scene)

    def build_room(self, room: dict[str, Any]) -> dict[str, Any]:
        return self._command("build_room", room)

    def _command(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict) or not arguments:
            raise ValueError(f"{name} requires a non-empty object.")
        _validate_scene_command(name, arguments)
        if len(json.dumps(arguments, ensure_ascii=False).encode("utf-8")) > 128 * 1024:
            raise ValueError("Blender scene command exceeds 128 KiB.")
        job_id = str(uuid.uuid4())
        payload = {
            "jsonrpc": "2.0",
            "id": job_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        state = endpoint_state(self.endpoint)
        if not self.endpoint:
            result = {
                "ok": True,
                "status": "planned",
                "state": "dry_run_only",
                "job_id": job_id,
                "command": payload,
                "message": "No Blender command was sent; configure a local MCP endpoint to execute.",
            }
            self._log(job_id, payload, result["status"])
            return result
        try:
            response = request_json(
                self.endpoint,
                payload,
                timeout=self.timeout,
                retries=self.retries,
            )
            if isinstance(response, dict):
                result_payload = response.get("result")
                if response.get("error"):
                    raise AdapterError(str(response["error"]))
                if isinstance(result_payload, dict) and result_payload.get("isError"):
                    raise AdapterError("Blender MCP reported a tool execution error.")
            result = {
                "ok": True,
                "status": "submitted",
                "state": state,
                "job_id": job_id,
                "result": response,
            }
            self._log(job_id, payload, result["status"])
            return result
        except AdapterError as exc:
            result = {
                "ok": False,
                "status": "failed",
                "state": "dry_run_only",
                "job_id": job_id,
                "error": str(exc),
                "fallback": "Command recorded but not executed; verify Blender MCP and retry.",
            }
            self._log(job_id, payload, result["status"])
            return result

    def _log(self, job_id: str, command: dict[str, Any], status: str) -> None:
        record = {
            "job_id": job_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "command": command,
        }
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.log_path.open("a", encoding="utf-8", newline="\n") as log:
            log.write(json.dumps(record, ensure_ascii=False) + "\n")


def _validate_scene_command(name: str, arguments: dict[str, Any]) -> None:
    allowed = {
        "build_scene": {
            "name", "objects", "camera", "lighting", "materials",
            "render_settings", "style", "units", "description",
        },
        "build_room": {
            "name", "dimensions", "wall_thickness", "openings", "doors",
            "windows", "materials", "lighting", "floor", "ceiling", "style", "units",
        },
    }
    if name not in allowed:
        raise ValueError(f"Unsupported Blender scene command: {name}")
    unknown = set(arguments) - allowed[name]
    if unknown:
        raise ValueError(
            "Unsupported Blender command fields: " + ", ".join(sorted(unknown))
        )
    label = arguments.get("name")
    if not isinstance(label, str) or not label.strip() or len(label) > 160:
        raise ValueError("Blender scene or room name must be 1 to 160 characters.")
    if name == "build_room":
        dimensions = arguments.get("dimensions")
        if (
            not isinstance(dimensions, list)
            or len(dimensions) != 3
            or not all(
                isinstance(value, (int, float)) and 0 < value <= 1000
                for value in dimensions
            )
        ):
            raise ValueError("Room dimensions must contain three positive values up to 1000.")
        thickness = arguments.get("wall_thickness", 0.2)
        if not isinstance(thickness, (int, float)) or not 0.01 <= thickness <= 2:
            raise ValueError("Wall thickness must be between 0.01 and 2.")
    if name == "build_scene" and "objects" in arguments:
        objects = arguments["objects"]
        if (
            not isinstance(objects, list)
            or len(objects) > 100
            or any(not isinstance(item, dict) for item in objects)
        ):
            raise ValueError("Scene objects must be an array of at most 100 objects.")
        object_fields = {
            "name", "type", "location", "rotation", "scale", "dimensions", "material"
        }
        for item in objects:
            unknown_fields = set(item) - object_fields
            if unknown_fields:
                raise ValueError(
                    "Unsupported object fields: " + ", ".join(sorted(unknown_fields))
                )
