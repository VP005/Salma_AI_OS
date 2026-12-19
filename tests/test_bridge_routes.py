from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from modules.video_studio import one_click_bridge as bridge_mod
from modules.video_studio import web_server as server_mod


def _http_json(method: str, url: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode("utf-8"))
        return exc.code, body


class _DummyProject:
    def __init__(self, assets: list[dict[str, Any]] | None = None, shots: list[dict[str, Any]] | None = None) -> None:
        self.title = "Test Studio"
        self.scenario_text = "# اختبار المسار"
        self.assets = assets or []
        self.shots = shots or []


class _DummyApp:
    def __init__(self, assets: list[dict[str, Any]] | None = None, shots: list[dict[str, Any]] | None = None) -> None:
        self.project = _DummyProject(assets=assets, shots=shots)


@pytest.fixture()
def bridge_server_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    ref_img = tmp_path / "ref_01.png"
    ref_img.write_bytes(b"\x89PNG\r\n\x1a\n")

    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text(json.dumps({"job_id": "job-test-001"}), encoding="utf-8")

    def _fake_status(**kwargs: Any) -> dict[str, Any]:
        return {
            "ok": True,
            "capability_state": "local_ready",
            "label": "local_ready",
            "preset": {"name": kwargs.get("preset_name", "cinema_1080p"), "fps": kwargs.get("fps", 24)},
            "workspace_root": str(kwargs.get("workspace_root", r"E:\Salma_Workspace")),
            "outputs_dir": str(kwargs.get("outputs_dir", r"E:\Salma_Workspace\outputs\generated_videos")),
            "errors": [],
            "warnings": [],
        }

    def _fake_run(payload: dict[str, Any]) -> dict[str, Any]:
        refs = payload.get("reference_images") or []
        if not refs:
            raise RuntimeError("فشل التحقق قبل التوليد:\n- لم تُمرَّر أي صور مرجعية.")
        return {
            "ok": True,
            "job_id": "job-test-001",
            "capability_state": "local_ready",
            "mode": "fallback_ken_burns",
            "output_mp4": str(tmp_path / "out.mp4"),
            "manifest_path": str(manifest_file),
            "chapters_completed": [0],
            "chapters_remaining": [],
            "shot_errors": [],
            "validation_errors": [],
            "validation_warnings": [],
        }

    monkeypatch.setattr(server_mod, "serialize_bridge_status", _fake_status, raising=False)
    monkeypatch.setattr(server_mod, "run_one_click_bridge_for_ui", _fake_run, raising=False)
    monkeypatch.setattr(bridge_mod, "serialize_bridge_status", _fake_status, raising=False)
    monkeypatch.setattr(bridge_mod, "run_one_click_bridge_for_ui", _fake_run, raising=False)

    dummy_app = _DummyApp(assets=[{"path": str(ref_img)}], shots=[{"id": "s1", "prompt": "لقطة افتتاحية"}])

    handler_cls = getattr(server_mod, "StudioRequestHandler", None) or getattr(server_mod, "SalmaRequestHandler", None)
    assert handler_cls is not None, "تعذر العثور على فئة معالج الطلبات في web_server.py"

    handler = partial(handler_cls, app=dummy_app)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_get_bridge_status(bridge_server_url: str) -> None:
    status_code, body = _http_json("GET", f"{bridge_server_url}/api/bridge/status?preset_name=cinema_1080p&fps=24")
    assert status_code == 200
    assert body["ok"] is True
    assert body["capability_state"] == "local_ready"
    assert body["label"] == "local_ready"
    assert body["preset"]["name"] == "cinema_1080p"


def test_post_bridge_generate_film_with_references(bridge_server_url: str, tmp_path: Path) -> None:
    ref_img = tmp_path / "custom_ref.png"
    ref_img.write_bytes(b"\x89PNG\r\n\x1a\n")

    status_code, body = _http_json(
        "POST",
        f"{bridge_server_url}/api/bridge/generate-film",
        {
            "script_text": "# الضوء الأخير",
            "shots": [{"id": "s1", "prompt": "مشهد غروب"}],
            "reference_images": [str(ref_img)],
            "preset_name": "cinema_1080p",
            "fps": 24,
        },
    )
    assert status_code == 200
    assert body["ok"] is True
    assert body["job_id"] == "job-test-001"
    assert Path(body["manifest_path"]).exists()


def test_post_bridge_generate_film_missing_references_returns_400(
    bridge_server_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _raise_missing_refs(_payload: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("فشل التحقق قبل التوليد:\n- لم تُمرَّر أي صور مرجعية.")

    monkeypatch.setattr(server_mod, "run_one_click_bridge_for_ui", _raise_missing_refs, raising=False)

    status_code, body = _http_json(
        "POST",
        f"{bridge_server_url}/api/bridge/generate-film",
        {
            "script_text": "# بلا مراجع",
            "shots": [{"id": "s1", "prompt": "مشهد اختبار"}],
            "reference_images": [],
            "preset_name": "cinema_1080p",
            "fps": 24,
        },
    )
    assert status_code == 400
    assert body["ok"] is False
    assert "صور مرجعية" in body.get("error", "")