from __future__ import annotations

import os
import re
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import urlparse

from ._http import AdapterError, endpoint_state, request_bytes, request_json, validate_http_url

ASSET_TYPES = {"textures", "hdris", "models"}
ASSET_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


class PolyHavenConnector:
    def __init__(
        self,
        workspace: str | Path,
        api_base: str | None = None,
        *,
        max_download_bytes: int = 50 * 1024 * 1024,
        timeout: float = 15,
        retries: int = 1,
    ) -> None:
        self.workspace = Path(workspace).expanduser().resolve()
        self.api_base = validate_http_url(
            api_base or os.environ.get("SALMA_POLYHAVEN_API", "https://api.polyhaven.com"),
            public_https_only=True,
        )
        cache_override = os.environ.get("SALMA_POLYHAVEN_CACHE_DIR")
        self.cache_dir = (
            Path(cache_override).expanduser().resolve()
            if cache_override
            else self.workspace / "assets" / "polyhaven_cache"
        )
        self._validate_cache_path()
        self.max_download_bytes = max(1024, int(max_download_bytes))
        self.timeout = timeout
        self.retries = retries

    def capability(self) -> dict[str, Any]:
        return {
            "label": "Poly Haven PBR/HDRI/model library",
            "state": endpoint_state(self.api_base),
            "available": True,
            "endpoint_configured": True,
            "cache_dir": str(self.cache_dir),
            "note": "Search uses the public HTTPS API; selected downloads are capped and cached outside the repository.",
        }

    def health(self) -> dict[str, Any]:
        writable_parent = self.cache_dir
        while not writable_parent.exists() and writable_parent != writable_parent.parent:
            writable_parent = writable_parent.parent
        cache_writable = writable_parent.is_dir() and os.access(writable_parent, os.W_OK)
        try:
            request_json(
                f"{self.api_base}/assets?t=hdris",
                timeout=min(self.timeout, 2.0),
                retries=0,
            )
            return {
                "label": "Poly Haven",
                "status": "online",
                "state": "http_provider",
                "cache_writable": cache_writable,
                "cache_dir": str(self.cache_dir),
            }
        except (AdapterError, ValueError) as exc:
            return {
                "label": "Poly Haven",
                "status": "offline",
                "state": "dry_run_only",
                "cache_writable": cache_writable,
                "cache_dir": str(self.cache_dir),
                "error": str(exc),
            }

    def search(self, query: str = "", asset_type: str = "textures") -> dict[str, Any]:
        asset_type = asset_type.casefold()
        if asset_type not in ASSET_TYPES:
            raise ValueError(f"Asset type must be one of {sorted(ASSET_TYPES)}.")
        if len(query) > 120:
            raise ValueError("Search query must be 120 characters or fewer.")
        try:
            data = request_json(
                f"{self.api_base}/assets?t={asset_type}",
                timeout=self.timeout,
                retries=self.retries,
            )
        except AdapterError as exc:
            return {
                "ok": False,
                "state": "dry_run_only",
                "error": str(exc),
                "assets": [],
            }
        if not isinstance(data, dict):
            raise AdapterError("Poly Haven returned an unexpected asset index.")
        needle = query.casefold().strip()
        assets = [
            {"asset_id": key, **(value if isinstance(value, dict) else {})}
            for key, value in data.items()
            if not needle
            or needle in key.casefold()
            or needle
            in str(value.get("name", "") if isinstance(value, dict) else "").casefold()
            or needle
            in " ".join(
                str(tag)
                for tag in (value.get("tags", []) if isinstance(value, dict) else [])
            ).casefold()
        ][:100]
        return {"ok": True, "state": "http_provider", "asset_type": asset_type, "assets": assets}

    def download(
        self,
        asset_id: str,
        asset_type: str = "textures",
        resolution: str = "1k",
        file_format: str = "jpg",
    ) -> dict[str, Any]:
        if not ASSET_ID.fullmatch(asset_id):
            raise ValueError("Invalid Poly Haven asset ID.")
        asset_type = asset_type.casefold()
        if asset_type not in ASSET_TYPES:
            raise ValueError(f"Asset type must be one of {sorted(ASSET_TYPES)}.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", resolution):
            raise ValueError("Invalid download resolution.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,12}", file_format):
            raise ValueError("Invalid file format.")
        try:
            files = request_json(
                f"{self.api_base}/files/{asset_id}",
                timeout=self.timeout,
                retries=self.retries,
            )
            download_url = _find_download_url(
                files,
                resolution,
                file_format,
                allow_original=asset_type == "models" and resolution == "original",
            )
            if not download_url:
                raise AdapterError(
                    f"No {resolution}/{file_format} file is available for {asset_id}."
                )
            self._validate_download_url(download_url)
            content = request_bytes(
                download_url,
                timeout=self.timeout,
                max_bytes=self.max_download_bytes,
                retries=self.retries,
            )
        except AdapterError as exc:
            return {
                "ok": False,
                "state": "dry_run_only",
                "asset_id": asset_id,
                "error": str(exc),
            }
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        extension = Path(urlparse(download_url).path).suffix or f".{file_format}"
        destination = self.cache_dir / f"{asset_id}-{resolution}-{file_format}{extension}"
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            temporary.write_bytes(content)
            temporary.replace(destination)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
        return {
            "ok": True,
            "state": "local_ready",
            "asset_id": asset_id,
            "asset_type": asset_type,
            "path": str(destination),
            "bytes": len(content),
        }

    def _validate_cache_path(self) -> None:
        resolved = self.cache_dir.resolve()
        if not resolved.is_relative_to(self.workspace):
            win_path = PureWindowsPath(str(resolved))
            root = PureWindowsPath(str(self.workspace))
            if win_path.drive.lower() in {"c:", "d:"} or (
                root.drive and win_path.drive.lower() != root.drive.lower()
            ):
                raise ValueError("Poly Haven cache must stay on the configured workspace drive.")
            raise ValueError("Poly Haven cache must remain under the configured workspace.")

    def _validate_download_url(self, url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise AdapterError("Poly Haven download links must use HTTPS.")
        host = parsed.hostname.casefold()
        if (
            host not in {"polyhaven.com", "polyhaven.org"}
            and not host.endswith(".polyhaven.com")
            and not host.endswith(".polyhaven.org")
        ):
            raise AdapterError("Refusing to download from a non-Poly Haven host.")


def _find_download_url(
    data: Any,
    resolution: str,
    file_format: str,
    *,
    allow_original: bool = False,
) -> str | None:
    if not isinstance(data, dict):
        return None
    candidates: list[tuple[int, str]] = []

    def walk(value: Any, path: tuple[str, ...]) -> None:
        if isinstance(value, dict):
            url = value.get("url")
            if isinstance(url, str):
                score = 0
                if resolution in path:
                    score += 2
                elif allow_original and not any(
                    re.fullmatch(r"\d+k", part) for part in path
                ):
                    score += 2
                if file_format.casefold() in path:
                    score += 1
                candidates.append((score, url))
            for key, child in value.items():
                walk(child, (*path, str(key).casefold()))
        elif isinstance(value, list):
            for child in value:
                walk(child, path)

    walk(data, ())
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1] if candidates and candidates[0][0] == 3 else None
