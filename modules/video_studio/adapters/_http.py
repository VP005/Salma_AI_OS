from __future__ import annotations

import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class AdapterError(RuntimeError):
    pass


def validate_http_url(url: str, *, public_https_only: bool = False) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Adapter endpoint must be an absolute HTTP(S) URL.")
    if parsed.username or parsed.password or parsed.fragment:
        raise ValueError("Adapter endpoint must not contain credentials or fragments.")
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme == "http" and parsed.hostname.casefold() not in local_hosts:
        if public_https_only:
            raise ValueError("Public asset API endpoints must use HTTPS.")
    return url.rstrip("/")


def request_json(
    url: str,
    payload: dict[str, Any] | None = None,
    *,
    method: str | None = None,
    timeout: float = 10,
    retries: int = 1,
    headers: dict[str, str] | None = None,
    opener=None,
    sleeper=time.sleep,
) -> Any:
    opener = opener or urlopen
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=body,
        headers={
            "Accept": "application/json",
            **({"Content-Type": "application/json"} if body is not None else {}),
            **(headers or {}),
        },
        method=method or ("POST" if body is not None else "GET"),
    )
    attempts = max(0, retries) + 1
    for attempt in range(attempts):
        try:
            with opener(request, timeout=timeout) as response:
                raw = response.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise AdapterError("Adapter JSON response exceeded 4 MiB.")
            if not raw:
                return {}
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise AdapterError(f"Adapter returned invalid UTF-8 JSON: {exc}") from exc
        except HTTPError as exc:
            retryable = exc.code == 429 or 500 <= exc.code < 600
            message = f"HTTP {exc.code} from {url}"
            if not retryable or attempt == attempts - 1:
                raise AdapterError(message) from exc
        except (URLError, TimeoutError, OSError) as exc:
            if attempt == attempts - 1:
                raise AdapterError(f"Request failed for {url}: {exc}") from exc
        if attempt < attempts - 1:
            sleeper(min(0.25 * (2**attempt), 1.0))
    raise AdapterError(f"Request failed for {url}.")


def request_bytes(
    url: str,
    *,
    timeout: float = 20,
    max_bytes: int = 50 * 1024 * 1024,
    retries: int = 1,
    headers: dict[str, str] | None = None,
    opener=None,
    sleeper=time.sleep,
) -> bytes:
    opener = opener or urlopen
    request = Request(url, headers={"Accept": "*/*", **(headers or {})})
    attempts = max(0, retries) + 1
    for attempt in range(attempts):
        try:
            with opener(request, timeout=timeout) as response:
                length = response.headers.get("Content-Length")
                if length and int(length) > max_bytes:
                    raise AdapterError(
                        f"Download exceeds configured limit ({max_bytes} bytes)."
                    )
                chunks: list[bytes] = []
                total = 0
                while True:
                    chunk = response.read(min(1024 * 1024, max_bytes + 1 - total))
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise AdapterError(
                            f"Download exceeds configured limit ({max_bytes} bytes)."
                        )
                    chunks.append(chunk)
            return b"".join(chunks)
        except AdapterError:
            raise
        except HTTPError as exc:
            retryable = exc.code == 429 or 500 <= exc.code < 600
            if not retryable or attempt == attempts - 1:
                raise AdapterError(f"HTTP {exc.code} while downloading {url}") from exc
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            if attempt == attempts - 1:
                raise AdapterError(f"Download failed for {url}: {exc}") from exc
        if attempt < attempts - 1:
            sleeper(min(0.25 * (2**attempt), 1.0))
    raise AdapterError(f"Download failed for {url}.")


def endpoint_state(endpoint: str | None) -> str:
    if not endpoint:
        return "dry_run_only"
    host = urlparse(endpoint).hostname or ""
    return "local_ready" if host.casefold() in {"localhost", "127.0.0.1", "::1"} else "http_provider"


def probe_endpoint(endpoint: str | None, *, timeout: float = 1.0) -> dict[str, Any]:
    if not endpoint:
        return {"status": "not_configured", "state": "dry_run_only"}
    try:
        data = request_json(f"{endpoint}/health", timeout=timeout, retries=0)
        return {
            "status": "ready",
            "state": endpoint_state(endpoint),
            "details": data if isinstance(data, dict) else {},
        }
    except (AdapterError, ValueError) as exc:
        return {
            "status": "unreachable",
            "state": "dry_run_only",
            "error": str(exc),
        }


def compact_result(value: Any, *, max_string: int = 2048) -> Any:
    if isinstance(value, dict):
        return {
            str(key): compact_result(item, max_string=max_string)
            for key, item in list(value.items())[:40]
            if not any(
                marker in str(key).casefold()
                for marker in ("base64", "vertices", "triangles", "mesh_data", "binary")
            )
        }
    if isinstance(value, list):
        return [compact_result(item, max_string=max_string) for item in value[:40]]
    if isinstance(value, str) and len(value) > max_string:
        return value[:max_string] + "…"
    if isinstance(value, bytes):
        return f"<binary omitted: {len(value)} bytes>"
    return value
