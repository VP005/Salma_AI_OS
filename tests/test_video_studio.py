import json
import base64
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from modules.video_studio.assets import AssetsRegistry
from modules.video_studio.cli import main
from modules.video_studio.controller import ProjectController
from modules.video_studio.continuity import ContinuityGuard
from modules.video_studio.capabilities import capability_profiles
from modules.video_studio.local_adapters import (
    ComfyUIVideoProvider,
    GenerationPendingError,
    LocalAudioGenerator,
    OllamaDirector,
)
from modules.video_studio.director import DirectorAgent
from modules.video_studio.models import (
    AssetRef,
    AudioCue,
    ProjectSpec,
    Scene,
    Shot,
    Timeline,
)
from modules.video_studio.project_io import load_project, save_project
from modules.video_studio.providers import (
    GenerationRequest,
    GenerationResult,
    GenerationRouter,
    HTTPVideoProvider,
    KlingVideoProvider,
    MockVideoProvider,
    PerShotProviderRouter,
)
from modules.video_studio.timeline import TimelineAssembler
from modules.video_studio.web_server import StudioApplication, make_handler
from modules.video_studio.style_engine import STYLE_PRESETS, style_spec
from modules.video_studio.schemas import (
    project_to_document,
    validate_project_document,
)
from modules.video_studio.workspace import default_project_path, generated_videos_path
from modules.video_studio import devtools
from modules.video_studio.adapters import (
    BlenderMCPBridge,
    Hunyuan3DAdapter,
    MapAnythingAdapter,
    PolyHavenConnector,
    UniRigAdapter,
)
from modules.video_studio.adapters import polyhaven as polyhaven_module
from modules.video_studio.adapters._http import AdapterError, request_bytes, request_json
from core.render_modes import RenderModeProfile, validate_render_guards
from core.arabic_media import write_srt, write_ass, escape_srt, escape_ass
from core.physics_curves import gravity_curve, handheld_curve
from core.character_lock import CharacterLock
from core.seed_vault import load_seed_vault, save_seed_vault
from Clean_Core.video_pipeline import validate_inputs, build_film


def make_project() -> ProjectSpec:
    return ProjectSpec(
        project_id="project-test",
        title="Test film",
        scenes=[
            Scene(
                scene_id="scene-1",
                title="Opening",
                shots=[Shot(shot_id="shot-1", prompt="A sunrise over the sea")],
            )
        ],
        timeline=Timeline(audio_cues=[
            AudioCue(
                cue_id="cue-1",
                kind="dialogue",
                asset_id=None,
                start_sec=0,
                duration_sec=5,
                offset_sec=0.25,
                gain_db=-6,
                text="Hello from the harbor",
            )
        ]),
    )


def test_director_build_round_trip_and_cli_workflow(tmp_path):
    project = DirectorAgent().from_markdown(
        "# Dawn\n\n## Coast\n\n### Wide shot\nA quiet sunrise.\n"
    )
    assert project.title == "Dawn"
    assert len(project.all_shots()) == 1
    assembler = TimelineAssembler(GenerationRouter(MockVideoProvider()))
    report = assembler.build(project)
    assert report == {"generated": [project.all_shots()[0].shot_id], "skipped": [], "failed": []}
    path = tmp_path / "project.json"
    save_project(project, path)
    loaded = load_project(path)
    assert loaded.to_dict() == project.to_dict()
    assert loaded.validate() == []


def test_canonical_project_schema_round_trip_and_rejects_unknown_fields():
    document = project_to_document(make_project()).to_dict()
    assert validate_project_document(document) == []
    document["unexpected"] = True
    assert any("Unknown project fields" in error for error in validate_project_document(document))


def test_workspace_config_routes_projects_and_outputs_to_configured_paths(tmp_path, monkeypatch):
    config = tmp_path / "workspace_env.json"
    config.write_text(
        json.dumps(
            {
                "workspace_root": str(tmp_path / "workspace"),
                "project_dir": str(tmp_path / "workspace" / "projects"),
                "outputs_dir": str(tmp_path / "workspace" / "outputs" / "generated_videos"),
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("SALMA_WORKSPACE_ENV", str(config))
    monkeypatch.delenv("SALMA_PROJECT_DIR", raising=False)
    monkeypatch.delenv("SALMA_GENERATED_VIDEO_DIR", raising=False)
    assert default_project_path() == tmp_path / "workspace" / "projects" / "salma_video_project.json"
    assert generated_videos_path() == tmp_path / "workspace" / "outputs" / "generated_videos"


def test_embedded_devtools_validate_syntax_and_flag_unsafe_windows_paths(tmp_path):
    source = tmp_path / "valid.py"
    source.write_text("answer = 42\n", encoding="utf-8")
    assert devtools.check_python([source])["ok"]
    config = tmp_path / "workspace_env.json"
    config.write_text(json.dumps({"workspace_root": "C:\\Salma", "outputs_dir": "D:\\renders"}), encoding="utf-8")
    report = devtools.check_workspace_paths(config)
    assert not report["ok"]
    assert len(report["errors"]) == 2


def test_omni_render_modes_and_resource_guards(tmp_path):
    profile = RenderModeProfile.get("master_8k")
    assert (profile.width, profile.height, profile.fps) == (7680, 4320, 24)
    guard = validate_render_guards(
        "cinema_4k",
        tmp_path,
        free_bytes_override=10 * 1024**3,
        vram_gb_override=8,
    )
    assert guard["valid"] is False
    guard = validate_render_guards(
        "cinema_4k",
        tmp_path,
        free_bytes_override=30 * 1024**3,
        vram_gb_override=8,
    )
    assert guard["valid"]


def test_arabic_srt_ass_and_character_physics(tmp_path):
    cue = {"start_sec": 1.25, "duration_sec": 2.5, "text": "بوابة العالم الآخر"}
    srt = write_srt([cue], tmp_path / "arabic.srt")
    ass = write_ass([cue], tmp_path / "arabic.ass")
    assert "بوابة العالم الآخر" in srt.read_text(encoding="utf-8")
    assert "بوابة العالم الآخر" in ass.read_text(encoding="utf-8")
    assert "-->" not in escape_srt("not --> subtitle")
    assert "\\{" in escape_ass("{")
    lock = CharacterLock("ahmed", ("55.jpg", "co-lead"))
    assert lock.validate(["55.jpg"]) == ["ahmed: missing locked reference co-lead"]
    assert len(gravity_curve(2.0)) == 60
    assert len(handheld_curve(2.0, 123)) == 60


def test_seed_vault_and_video_pipeline_validation(tmp_path):
    vault_path = tmp_path / "seed-vault.json"
    save_seed_vault(vault_path, {"project": {"shot": 42}})
    assert load_seed_vault(vault_path)["project"]["shot"] == 42
    script = tmp_path / "story.txt"
    image = tmp_path / "55.jpg"
    script.write_text("بوابة العالم الآخر", encoding="utf-8")
    image.write_bytes(b"not-a-real-image")
    output = tmp_path / "film.mp4"
    validation = validate_inputs(script, [image], output)
    assert validation["valid"] and validation["script_utf8"]
    result = build_film(
        script,
        [image],
        output,
        ffmpeg_exe=None,
        render_mode="cinema_1080p",
        character_refs={"ahmed": "55.jpg"},
    )
    if result["ok"]:
        assert result["output_mp4"] == str(output)
    else:
        assert result["reason"] in {"ffmpeg_not_found", "ffmpeg_failed", "invalid_inputs"}


def test_build_film_mocked_ffmpeg_smoke(tmp_path):
    script = tmp_path / "story.txt"
    image = tmp_path / "55.jpg"
    script.write_text("test", encoding="utf-8")
    image.write_bytes(b"image")
    output = tmp_path / "smoke.mp4"

    def mock_runner(command, **kwargs):
        output_arg = Path(command[-1])
        output_arg.write_bytes(b"mock-mp4")
        return subprocess.CompletedProcess(command, 0, "", "")

    result = build_film(
        script,
        [image],
        output,
        ffmpeg_exe="/mock/ffmpeg",
        render_mode="cinema_1080p",
        runner=mock_runner,
    )
    assert result["ok"]
    assert result["profile"] == {"width": 1920, "height": 1080, "fps": 24}
    assert output.read_bytes() == b"mock-mp4"


def test_blender_mcp_dry_run_and_command_log(tmp_path, monkeypatch):
    bridge = BlenderMCPBridge(tmp_path)
    planned = bridge.build_room({"name": "Atrium", "dimensions": [8, 5, 6]})
    assert planned["state"] == "dry_run_only"
    assert planned["job_id"]
    record = json.loads(bridge.log_path.read_text(encoding="utf-8").splitlines()[0])
    assert record["job_id"] == planned["job_id"]
    assert record["command"]["params"]["name"] == "build_room"
    with pytest.raises(ValueError, match="Unsupported Blender command fields"):
        bridge.build_scene({"name": "unsafe", "python_code": "import os"})

    monkeypatch.setattr(
        "modules.video_studio.adapters.blender_mcp.request_json",
        lambda url, payload, **kwargs: {"result": {"content": [{"text": "queued"}]}},
    )
    live = BlenderMCPBridge(tmp_path, "http://127.0.0.1:8760/mcp").build_scene(
        {"name": "Harbor", "objects": []}
    )
    assert live["state"] == "local_ready"
    assert live["status"] == "submitted"
    assert live["job_id"]


def test_polyhaven_search_download_cache_and_size_limit(tmp_path, monkeypatch):
    calls = []

    def fake_json(url, **kwargs):
        calls.append(url)
        if "/assets?" in url:
            return {
                "wood_planks": {"name": "Oak planks", "tags": ["wood"]},
                "forest": {"name": "Forest HDRI", "tags": ["outdoor"]},
            }
        return {
            "Diffuse": {
                "1k": {"jpg": {"url": "https://dl.polyhaven.org/assets/oak.jpg"}}
            }
        }

    monkeypatch.setattr(polyhaven_module, "request_json", fake_json)
    monkeypatch.setattr(polyhaven_module, "request_bytes", lambda *args, **kwargs: b"texture")
    connector = PolyHavenConnector(tmp_path, max_download_bytes=4096)
    found = connector.search("oak", "textures")
    assert found["state"] == "http_provider"
    assert [item["asset_id"] for item in found["assets"]] == ["wood_planks"]
    cached = connector.download("wood_planks", "textures", "1k", "jpg")
    assert cached["state"] == "local_ready"
    assert Path(cached["path"]).read_bytes() == b"texture"
    assert Path(cached["path"]).is_relative_to(tmp_path / "assets" / "polyhaven_cache")
    assert len(calls) == 2
    assert polyhaven_module._find_download_url(
        {"blend": {"url": "https://dl.polyhaven.org/assets/model.blend"}},
        "original",
        "blend",
        allow_original=True,
    ) == "https://dl.polyhaven.org/assets/model.blend"

    limited = PolyHavenConnector(tmp_path, max_download_bytes=1)
    assert limited.max_download_bytes == 1024
    with pytest.raises(ValueError):
        PolyHavenConnector(tmp_path, api_base="http://example.org")
    monkeypatch.setenv("SALMA_POLYHAVEN_CACHE_DIR", str(tmp_path.parent / "outside-cache"))
    with pytest.raises(ValueError, match="remain under the configured workspace"):
        PolyHavenConnector(tmp_path)
    monkeypatch.delenv("SALMA_POLYHAVEN_CACHE_DIR")
    with pytest.raises(AdapterError):
        PolyHavenConnector(
            tmp_path,
            api_base="https://api.polyhaven.com",
        )._validate_download_url("https://example.net/oversized.bin")


def test_3d_http_client_retries_timeout_and_caps_downloads():
    class FakeResponse:
        def __init__(self, body, headers=None):
            self.body = body
            self.headers = headers or {}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size=-1):
            return self.body

    calls = []

    def flaky_open(_request, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise TimeoutError("temporary timeout")
        return FakeResponse(b'{"ready": true}')

    result = request_json(
        "http://127.0.0.1:9000/task",
        timeout=0.1,
        retries=1,
        opener=flaky_open,
        sleeper=lambda _delay: None,
    )
    assert result == {"ready": True}
    assert calls == [0.1, 0.1]

    def too_large_open(_request, **_kwargs):
        return FakeResponse(b"", headers={"Content-Length": "4096"})

    with pytest.raises(AdapterError, match="exceeds configured limit"):
        request_bytes(
            "https://dl.polyhaven.org/asset.bin",
            max_bytes=1024,
            retries=0,
            opener=too_large_open,
        )


def test_hunyuan3d_two_stage_http_and_safe_dry_run(tmp_path, monkeypatch):
    image = tmp_path / "reference.png"
    image.write_bytes(b"image")
    dry_run = Hunyuan3DAdapter().image_to_3d(image, asset_id="character-1")
    assert dry_run["state"] == "dry_run_only"
    assert [stage["name"] for stage in dry_run["stages"]] == ["geometry", "texturing"]

    calls = []

    def fake_json(url, payload, **kwargs):
        calls.append((url, payload))
        if url.endswith("/geometry"):
            return {"status": "complete", "job_id": "geometry-job", "mesh_data_base64": "omitted"}
        return {
            "status": "complete",
            "job_id": "texture-job",
            "model": {"url": "file:///workspace/model.glb", "vertices": [1, 2, 3]},
            "textures": ["file:///workspace/albedo.png"],
        }

    monkeypatch.setattr("modules.video_studio.adapters.hunyuan_3d.request_json", fake_json)
    adapter = Hunyuan3DAdapter("http://localhost:9090", poll_interval=0)
    result = adapter.image_to_3d(image, asset_id="character-1", prompt="stylized")
    assert result["ok"] and result["state"] == "local_ready"
    assert [url.rsplit("/", 1)[-1] for url, _ in calls] == ["geometry", "texturing"]
    assert "image_base64" in calls[0][1]
    assert "mesh_data_base64" not in json.dumps(result)
    assert "vertices" not in json.dumps(result)


def test_unirig_asset_link_dry_run_and_http_result(tmp_path, monkeypatch):
    model = tmp_path / "character.glb"
    model.write_bytes(b"model")
    dry_run = UniRigAdapter().auto_rig("character-1", model, rig_type="creature")
    assert dry_run["state"] == "dry_run_only"
    assert dry_run["character_asset_id"] == "character-1"

    monkeypatch.setattr(
        "modules.video_studio.adapters.unirig.request_json",
        lambda url, payload, **kwargs: {
            "job_id": payload["job_id"],
            "status": "complete",
            "skeleton_url": "file:///workspace/rig.glb",
            "rig_data_base64": "omitted",
        },
    )
    result = UniRigAdapter("http://127.0.0.1:9091").auto_rig(
        "character-1", model
    )
    assert result["state"] == "local_ready"
    assert result["character_asset_id"] == "character-1"
    assert "rig_data_base64" not in json.dumps(result)
    monkeypatch.setattr(
        "modules.video_studio.adapters.unirig.request_json",
        lambda *_args, **_kwargs: {"status": "failed", "error": "no skeleton"},
    )
    failed = UniRigAdapter("http://127.0.0.1:9091").auto_rig(
        "character-1", model
    )
    assert not failed["ok"]
    assert failed["state"] == "dry_run_only"
    assert "no skeleton" in failed["error"]
    with pytest.raises(ValueError):
        UniRigAdapter().auto_rig("character-1", model, rig_type="unknown")


def test_map_anything_metric_report_and_dry_run(tmp_path, monkeypatch):
    images = [tmp_path / "room-a.jpg", tmp_path / "room-b.jpg"]
    for image in images:
        image.write_bytes(b"image")
    dry_run = MapAnythingAdapter().reconstruct(images, scene_id="room-1")
    assert dry_run["state"] == "dry_run_only"
    assert not dry_run["validation_report"]["valid"]
    with pytest.raises(ValueError):
        MapAnythingAdapter().reconstruct(images[:1])

    monkeypatch.setattr(
        "modules.video_studio.adapters.map_anything.request_json",
        lambda *args, **kwargs: {
            "status": "complete",
            "dimensions": {"width": 4.2, "height": 2.8, "depth": 3.1},
            "unit": "meters",
            "confidence": 0.94,
            "scene": {"url": "file:///workspace/room.glb", "mesh_data_base64": "omitted"},
        },
    )
    result = MapAnythingAdapter("http://localhost:9092").reconstruct(
        images, scene_id="room-1"
    )
    assert result["ok"]
    assert result["state"] == "local_ready"
    assert result["validation_report"]["dimensions"]["width"] == 4.2
    assert "mesh_data_base64" not in json.dumps(result)

def test_video_pipeline_rejects_bad_utf8_and_forbidden_output_drives(tmp_path):
    script = tmp_path / "story.txt"
    script.write_bytes(b"\xff")
    image = tmp_path / "reference.jpg"
    image.write_bytes(b"image")

    invalid_script = validate_inputs(script, [image], tmp_path / "film.mp4")
    assert not invalid_script["valid"]
    assert invalid_script["script_utf8"] is False

    script.write_text("A UTF-8 story", encoding="utf-8")
    forbidden = validate_inputs(script, [image], "C:/Salma/outputs/film.mp4")
    assert not forbidden["valid"]
    assert forbidden["forbidden_drive"] is True
    assert not Path("C:/Salma/outputs").exists()


def test_video_pipeline_project_bridge_forwards_profile_and_fps(tmp_path, monkeypatch):
    import modules.video_studio.render_engine as render_engine

    script = tmp_path / "story.json"
    script.write_text("{}", encoding="utf-8")
    output = tmp_path / "render.mp4"
    captured = {}

    class FakeRenderEngine:
        def __init__(self, **kwargs):
            captured["engine"] = kwargs

        def render_project(self, project, **kwargs):
            captured["project"] = project
            captured["render"] = kwargs
            return {"ok": True, "output_path": str(output), "segments": []}

    monkeypatch.setattr(render_engine, "FFmpegRenderEngine", FakeRenderEngine)
    result = build_film(
        script,
        [],
        output,
        ffmpeg_exe="/mock/ffmpeg",
        render_mode="draft_720p",
        project_spec=make_project().to_dict(),
        fps=30,
    )
    assert result["ok"] is True
    assert captured["render"]["profile"] == "draft_720p"
    assert captured["render"]["fps_override"] == 30
    assert result["diagnostics"]["fallback_ken_burns"] is False


def test_video_pipeline_project_bridge_preserves_engine_failure(tmp_path, monkeypatch):
    import modules.video_studio.render_engine as render_engine

    script = tmp_path / "story.json"
    script.write_text("{}", encoding="utf-8")

    class FailedRenderEngine:
        def __init__(self, **kwargs):
            pass

        def render_project(self, project, **kwargs):
            return {"ok": False, "reason": "segment_failed", "diagnostics": {"shot": "shot-1"}}

    monkeypatch.setattr(render_engine, "FFmpegRenderEngine", FailedRenderEngine)
    result = build_film(
        script,
        [],
        tmp_path / "render.mp4",
        ffmpeg_exe="/mock/ffmpeg",
        render_mode="draft_720p",
        project_spec=make_project().to_dict(),
    )
    assert result["ok"] is False
    assert result["reason"] == "segment_failed"
    assert result["diagnostics"] == {"shot": "shot-1"}


def test_expanded_capabilities_manifest(tmp_path):
    config = Path(__file__).resolve().parents[1] / "config" / "studio_capabilities.json"
    data = json.loads(config.read_text(encoding="utf-8"))
    assert data["schema_version"] == 2
    assert set(data["provider_states"]) == {"REAL", "LOCAL_OLLAMA", "FFMPEG", "MOCK", "OFFLINE"}
    assert len(data["modes"]) == 7
    assert len(data["extended_features"]) >= 30
    assert len(data["extended_tools"]) >= 30

def test_patch_versions_shot_and_extend(tmp_path):
    project = make_project()
    assembler = TimelineAssembler(GenerationRouter(MockVideoProvider()))
    assembler.build(project)
    shot = assembler.patch_shot(project, "shot-1", {"prompt": "Golden sunrise"})
    assert shot.status == "needs_regen"
    assert shot.variants[0]["prompt"] == "A sunrise over the sea"
    assembler.build(project)
    assembler.extend_shot(project, "shot-1", 2)
    assert shot.mode == "extend"
    assert shot.duration_sec == 6
    assert shot.source_video is not None
    save_project(project, tmp_path / "variants.json")
    assert len(load_project(tmp_path / "variants.json").find_shot("shot-1").variants) == 2


def test_invalid_patch_does_not_change_shot_and_controller_exposes_state():
    project = make_project()
    assembler = TimelineAssembler(GenerationRouter(MockVideoProvider()))
    try:
        assembler.patch_shot(project, "shot-1", {"duration_sec": 0})
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid patch should be rejected")
    assert project.find_shot("shot-1").duration_sec == 4
    controller = ProjectController(project, assembler)
    assert controller.state()["shot_count"] == 1
    controller.patch_shot("shot-1", {"prompt": "A new scene"})
    assert controller.state()["shots"][0]["status"] == "needs_regen"


def test_assets_registry_versions_and_role_binding():
    registry = AssetsRegistry()
    registry.add(AssetRef(asset_id="hero", kind="character"))
    registry.bind("character", "hero")
    latest = registry.add(AssetRef(asset_id="hero", kind="character", uri="asset://v2"))
    assert latest.version == 2
    assert registry.get("hero", 1).uri is None
    assert registry.get("hero").uri == "asset://v2"
    assert registry.to_dict()["bindings"]["character"] == ["hero"]
    project = make_project()
    registry.apply_to_project(project)
    restored = AssetsRegistry.from_project(project)
    assert restored.get("hero", 1).asset_id == "hero"
    assert "hero" in project.asset_bindings["character"]


def test_cli_build_status_and_validate(tmp_path, capsys):
    scenario = tmp_path / "scene.md"
    project_path = tmp_path / "project.json"
    scenario.write_text("# CLI film\n\n## Scene\n\n### Shot\nA moving camera.\n")

    assert main(["build", str(scenario), "--project", str(project_path)]) == 0
    built = json.loads(capsys.readouterr().out)
    assert len(built["generated"]) == 1
    assert main(["status", str(project_path)]) == 0
    assert json.loads(capsys.readouterr().out)["completed"] == 1
    assert main(["validate", str(project_path)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True


def test_provider_modes_and_failed_provider_errors_are_recorded():
    project = make_project()
    shot = project.find_shot("shot-1")
    shot.mode = "frames_to_video"

    class BrokenProvider:
        def generate(self, request: GenerationRequest) -> GenerationResult:
            raise RuntimeError("provider unavailable")

    report = TimelineAssembler(GenerationRouter(BrokenProvider())).build(project)
    assert report["failed"] == ["shot-1"]
    assert shot.errors == [
        {"type": "RuntimeError", "message": "provider unavailable"}
    ]
    assert shot.status == "needs_regen"
    try:
        MockVideoProvider().generate(
            GenerationRequest("p", "s", "prompt", "frames_to_video", 2)
        )
    except ValueError as exc:
        assert "frame" in str(exc)
    else:
        raise AssertionError("frames_to_video without frames should fail")


def test_per_shot_provider_routing_uses_explicit_and_mode_routes():
    project = make_project()
    routed_requests = []

    class CaptureProvider:
        def generate(self, request: GenerationRequest) -> GenerationResult:
            routed_requests.append(request)
            return GenerationResult(
                "mock://routed/wan.mp4",
                "wan",
                {"job_id": "job-123"},
            )

    router = PerShotProviderRouter(
        providers={
            "mock": MockVideoProvider(),
            "wan": CaptureProvider(),
        },
        routes={
            "default": "mock",
            "text_to_video": "wan",
        },
    )
    report = TimelineAssembler(GenerationRouter(router)).build(project)
    assert report["generated"] == ["shot-1"]
    assert routed_requests[0].mode == "text_to_video"
    assert project.find_shot("shot-1").last_provider == "wan"
    assert project.find_shot("shot-1").job_id == "job-123"


def test_continuity_guard_warns_for_locked_identity_and_style_conflicts():
    project = make_project()
    project.assets = [
        AssetRef(asset_id="maya", kind="character", metadata={"name": "Maya"}),
        AssetRef(asset_id="lena", kind="character", metadata={"name": "Lena"}),
    ]
    locked = project.find_shot("shot-1")
    locked.status = "locked"
    locked.asset_refs = ["maya"]
    locked.generation_params = {"camera_motion": "dolly", "palette": ["#111111"]}

    project.scenes[0].shots.append(
        Shot(
            shot_id="shot-2",
            prompt="Lena enters the harbor",
            asset_refs=["lena"],
            generation_params={"camera_motion": "handheld", "palette": ["#ff00ff"]},
        )
    )
    warnings = ContinuityGuard().check_project(project)
    assert "shot-1" not in warnings
    assert "shot-2" in warnings
    assert any("Identity/reference conflict" in item for item in warnings["shot-2"])
    assert any("Style/motion conflict" in item for item in warnings["shot-2"])


def test_validation_and_export_plan():
    project = make_project()
    project.timeline.aspect_ratio = "9:16"
    project.timeline.fps = 30
    project.timeline.upscale = "2x"
    project.find_shot("shot-1").output_uri = "mock://video/clip.mp4"
    plan = TimelineAssembler(GenerationRouter(MockVideoProvider())).export_plan(project)
    assert (plan["width"], plan["height"], plan["fps"]) == (1080, 1920, 30)
    assert plan["execution"].startswith("not_run")
    assert plan["ffmpeg_argv"][0] == "ffmpeg"
    assert plan["ffmpeg_argv"][-1].endswith("project-test-draft.mp4")
    assert "./media/shot-1.mp4" in plan["unresolved_inputs"]
    script = TimelineAssembler(GenerationRouter(MockVideoProvider())).export_script(project)
    assert "ffmpeg" in script and "./media/shot-1.mp4" in script
    assert "adelay=250:all=1" in plan["ffmpeg_command"]
    assert "volume=-6.00dB" in plan["ffmpeg_command"]
    assert plan["subtitle_cues"][0]["kind"] == "dialogue"
    encoded_srt = script.split("printf '%s' ", 1)[1].split(" | base64", 1)[0]
    decoded_srt = base64.b64decode(encoded_srt.strip("'")).decode()
    assert "00:00:00,250 --> 00:00:05,250" in decoded_srt
    partial = TimelineAssembler(GenerationRouter(MockVideoProvider())).export_plan(
        project,
        scene_id="scene-1",
    )
    assert [item["shot_id"] for item in partial["inputs"]] == ["shot-1"]


def test_ffmpeg_plan_maps_visual_transition_to_crossfade_filter():
    project = make_project()
    project.scenes[0].shots.append(Shot(shot_id="shot-2", prompt="Moonrise"))
    project.rebuild_timeline_order()
    project.style.transition = "dissolve"
    plan = TimelineAssembler(GenerationRouter(MockVideoProvider())).export_plan(project)
    assert "xfade=transition=fade" in plan["ffmpeg_command"]
    assert plan["command"]["transition"] == "dissolve"


def test_style_presets_and_render_parameters_reach_provider(tmp_path):
    assert len(STYLE_PRESETS) == 9
    manga = style_spec("Manga")
    assert manga.motion_fps == 12
    assert manga.cel_shading is True
    assert manga.stroke_width == 2
    assert manga.screentone == 0.8
    cyberpunk = style_spec(
        "Cyberpunk Neon",
        {"palette": ["#010203", "#aabbcc"], "motion_speed": 1.7},
    )
    assert cyberpunk.color_grading == "magenta cyan neon"
    assert cyberpunk.palette == ["#010203", "#aabbcc"]
    project = make_project()
    project.style = cyberpunk
    captured = []

    class CaptureProvider:
        def generate(self, request: GenerationRequest) -> GenerationResult:
            captured.append(request)
            return GenerationResult("mock://capture/shot.mp4", "capture")

    TimelineAssembler(GenerationRouter(CaptureProvider())).build(project)
    assert captured[0].parameters["camera_motion"] == "handheld"
    assert captured[0].parameters["motion_speed"] == 1.7
    assert captured[0].parameters["palette"] == ["#010203", "#aabbcc"]
    app = StudioApplication(tmp_path / "custom-style.json")
    app.update_style(
        {
            "name": "Harbor watercolor",
            "palette": ["#113344", "#ccaa88"],
            "color_grading": "blue-hour wash",
            "brush_strength": 0.6,
        }
    )
    assert app.project.style.name == "Harbor watercolor"
    assert app.project.style.brush_strength == 0.6


def test_scene_batch_build_resumes_only_selected_unlocked_shots():
    project = make_project()
    project.scenes.append(
        Scene(
            scene_id="scene-2",
            title="Night",
            shots=[Shot(shot_id="shot-2", prompt="City lights at night")],
        )
    )
    project.rebuild_timeline_order()
    assembler = TimelineAssembler(GenerationRouter(MockVideoProvider()))
    first = assembler.build(project, scene_id="scene-1")
    assert first["generated"] == ["shot-1"]
    assert project.find_shot("shot-2").status == "draft"
    resumed = assembler.build(project)
    assert resumed["generated"] == ["shot-2"]
    assert resumed["skipped"] == ["shot-1"]


def test_regenerating_different_output_records_comparable_variant():
    project = make_project()
    outputs = iter(["mock://video/one.mp4", "mock://video/two.mp4"])

    class VariationProvider:
        def generate(self, request: GenerationRequest) -> GenerationResult:
            return GenerationResult(next(outputs), "variation")

    assembler = TimelineAssembler(GenerationRouter(VariationProvider()))
    assembler.build(project)
    shot = project.find_shot("shot-1")
    shot.status = "needs_regen"
    assembler.build(project)
    assert shot.output_uri == "mock://video/two.mp4"
    assert len(shot.variants) == 1
    assert shot.variants[0]["output_uri"] == "mock://video/one.mp4"


def test_multi_seed_variations_are_deterministic_and_record_previous_outputs():
    project = make_project()
    seeds = []

    class SeedProvider:
        def generate(self, request: GenerationRequest) -> GenerationResult:
            seeds.append(request.parameters["seed"])
            return GenerationResult(f"mock://video/seed-{seeds[-1]}.mp4", "seed-test")

    assembler = TimelineAssembler(GenerationRouter(SeedProvider()))
    first = assembler.generate_variations(project, "shot-1", count=3)
    assert seeds == [first[0]["seed"] + offset for offset in range(3)]
    assert len(seeds) == 3
    assert project.find_shot("shot-1").variants


def test_render_falls_back_to_downloadable_plan_without_ffmpeg(monkeypatch):
    project = make_project()
    project.find_shot("shot-1").output_uri = "mock://video/clip.mp4"
    monkeypatch.setattr("modules.video_studio.timeline.shutil.which", lambda _: None)
    result = TimelineAssembler(GenerationRouter(MockVideoProvider())).render(
        project, dry_run=False
    )
    assert result["ok"] is False
    assert result["reason"] == "ffmpeg_not_found"
    assert result["plan"]["ffmpeg_command"].startswith("ffmpeg ")


def test_generate_full_film_builds_then_returns_safe_render_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr("modules.video_studio.timeline.shutil.which", lambda _: None)
    app = StudioApplication(tmp_path / "produce.json")
    app.project = make_project()
    app._save()
    result = app.produce_film()
    assert result["build"]["generated"] == ["shot-1"]
    assert result["render"]["reason"] == "ffmpeg_not_found"
    assert result["render"]["plan"]["unresolved_inputs"]
    assert app.project.export["last_render"]["status"] == "ffmpeg_not_found"


def test_chapter_render_job_contains_only_selected_scene(tmp_path, monkeypatch):
    app = StudioApplication(tmp_path / "chapter-project.json")
    app.project = make_project()
    app.project.scenes.append(
        Scene(
            scene_id="scene-2",
            title="Night",
            shots=[Shot(shot_id="shot-2", prompt="A lantern in the rain")],
        )
    )
    app.project.rebuild_timeline_order()
    app._save()
    monkeypatch.setattr(
        app.render_engine,
        "validate_project",
        lambda project, profile: {"valid": True, "errors": []},
    )
    captured = {}
    monkeypatch.setattr(
        app.render_queue,
        "enqueue",
        lambda payload: captured.update(payload) or {"job_id": "job-test"},
    )

    job = app.enqueue_render({"profile": "draft", "scene_id": "scene-2", "fps": 30})

    assert job["job_id"] == "job-test"
    assert [shot["shot_id"] for scene in captured["project"]["scenes"] for shot in scene["shots"]] == ["shot-2"]
    assert captured["project"]["timeline"]["shot_order"] == ["shot-2"]
    assert captured["output_path"].endswith("-scene-2-draft_720p.mp4")
    assert captured["fps"] == 30


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_real_ffmpeg_render_merges_video_audio_subtitles_and_portrait(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    clips = []
    for color in ("red", "blue"):
        clip = tmp_path / f"{color}.mp4"
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=64x64:d=0.25:r=24",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(clip),
            ],
            check=True,
            capture_output=True,
        )
        clips.append(clip)
    audio_path = tmp_path / "voice.wav"
    with wave.open(str(audio_path), "wb") as audio_file:
        audio_file.setnchannels(1)
        audio_file.setsampwidth(2)
        audio_file.setframerate(16000)
        audio_file.writeframes(b"\x00\x00" * 8000)

    project = make_project()
    project.find_shot("shot-1").output_uri = str(clips[0])
    project.scenes[0].shots.append(
        Shot(shot_id="shot-2", prompt="Second shot", output_uri=str(clips[1]))
    )
    project.rebuild_timeline_order()
    project.assets.append(
        AssetRef(asset_id="voice", kind="dialogue", uri=str(audio_path))
    )
    project.timeline.audio_cues = [
        AudioCue(
            cue_id="dialogue",
            kind="dialogue",
            asset_id="voice",
            start_sec=0,
            duration_sec=0.5,
            offset_sec=0,
            gain_db=-3,
            text="The journey begins.",
        )
    ]
    project.timeline.aspect_ratio = "9:16"
    project.timeline.fps = 24
    project.export["resolution"] = 720
    output = tmp_path / "final.mp4"
    result = TimelineAssembler(GenerationRouter(MockVideoProvider())).render(
        project,
        output_path=str(output),
        dry_run=False,
        timeout=120,
    )
    assert result["ok"] is True, result.get("stderr_tail")
    assert output.is_file() and output.stat().st_size > 0
    assert Path(project.export["subtitle_path"]).is_file()
    assert result["plan"]["render_width"] == 720
    assert result["plan"]["render_height"] == 1280


def test_json_scenario_is_accepted():
    project = DirectorAgent().from_json(
        json.dumps(
            {
                "project_id": "p",
                "title": "JSON film",
                "scenes": [
                    {
                        "scene_id": "s",
                        "title": "Scene",
                        "shots": [{"shot_id": "sh", "prompt": "Moving clouds"}],
                    }
                ],
            }
        )
    )
    assert project.find_shot("sh").status == "draft"


def test_http_video_provider_requires_endpoint_and_accepts_output_url(monkeypatch):
    provider = HTTPVideoProvider("Local model", "SALMA_TEST_VIDEO_ENDPOINT", "SALMA_TEST_VIDEO_KEY")
    try:
        provider.generate(
            GenerationRequest("p", "s", "A cinematic scene", "text_to_video", 4)
        )
    except RuntimeError as exc:
        assert "endpoint is not configured" in str(exc)
    else:
        raise AssertionError("Missing endpoint should fail explicitly")

    received = {}

    from http.server import BaseHTTPRequestHandler

    class HTTPHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            received.update(json.loads(self.rfile.read(length)))
            payload = json.dumps({"output_uri": "https://media.example/clip.mp4"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), HTTPHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("SALMA_TEST_VIDEO_ENDPOINT", f"http://127.0.0.1:{server.server_port}/generate")
    try:
        result = provider.generate(
            GenerationRequest("p", "s", "A cinematic scene", "text_to_video", 4)
        )
        assert result.output_uri == "https://media.example/clip.mp4"
        assert received["prompt"] == "A cinematic scene"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_kling_provider_dry_run_direct_output_and_async_poll(monkeypatch, tmp_path):
    import modules.video_studio.providers as providers_module

    provider = KlingVideoProvider(output_dir=tmp_path)
    try:
        provider.generate(
            GenerationRequest("p", "s", "A Kling cinema scene", "text_to_video", 5)
        )
    except RuntimeError as exc:
        assert "endpoint is not configured" in str(exc)
    else:
        raise AssertionError("Missing Kling endpoint should fail explicitly")

    monkeypatch.setenv("SALMA_KLING_ENDPOINT", "http://127.0.0.1:8181/kling")
    monkeypatch.setenv("SALMA_KLING_MODEL", "kling-configured-model")
    monkeypatch.setenv("SALMA_KLING_API_KEY", "test-only-key")
    monkeypatch.setenv("SALMA_KLING_STATUS_ENDPOINT_TEMPLATE", "http://127.0.0.1:8181/jobs/{task_id}")
    provider = KlingVideoProvider(output_dir=tmp_path)

    submitted = {}

    class Response:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size=-1):
            return self.body

    def fake_urlopen(request, timeout):
        url = request.full_url
        if url == "http://127.0.0.1:8181/kling/health":
            return Response(b'{"status":"ready"}')
        if url == "http://127.0.0.1:8181/kling":
            submitted["payload"] = json.loads(request.data.decode("utf-8"))
            submitted["authorization"] = request.headers.get("Authorization")
            return Response(
                b'{"task_id":"task-123","status":"queued"}'
            )
        if url == "http://127.0.0.1:8181/jobs/task-123":
            return Response(
                b'{"status":"succeeded","output_uri":"mock://video/kling-result.mp4"}'
            )
        raise AssertionError(f"Unexpected Kling URL: {url}")

    monkeypatch.setattr(providers_module, "urlopen", fake_urlopen)
    provider.poll_interval = 0.25
    provider.poll_timeout = 2
    result = provider.generate(
        GenerationRequest(
            "project-1",
            "shot-1",
            "A rainy rooftop",
            "text_to_video",
            5,
            parameters={"camera": "dolly"},
        )
    )
    assert result.output_uri == "mock://video/kling-result.mp4"
    assert result.metadata["task_id"] == "task-123"
    assert submitted["payload"]["model"] == "kling-configured-model"
    assert submitted["authorization"] == "Bearer test-only-key"
    assert provider.health()["state"] == "http_provider"


def test_kling_provider_times_out_and_reports_task_failure(monkeypatch, tmp_path):
    import modules.video_studio.providers as providers_module

    monkeypatch.setenv("SALMA_KLING_ENDPOINT", "http://127.0.0.1:8182/kling")
    monkeypatch.setenv(
        "SALMA_KLING_STATUS_ENDPOINT_TEMPLATE",
        "http://127.0.0.1:8182/jobs/{task_id}",
    )
    provider = KlingVideoProvider(output_dir=tmp_path)
    provider.poll_interval = 0.25
    provider.poll_timeout = 0.05

    class Response:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size=-1):
            return self.body

    def fake_urlopen(request, timeout):
        if request.full_url.endswith("/kling"):
            return Response(b'{"task_id":"task-timeout","status":"queued"}')
        if "/jobs/" in request.full_url:
            return Response(b'{"status":"running"}')
        raise AssertionError(request.full_url)

    monkeypatch.setattr(providers_module, "urlopen", fake_urlopen)
    try:
        provider.generate(
            GenerationRequest("p", "s", "A timed scene", "text_to_video", 4)
        )
    except RuntimeError as exc:
        assert "did not complete" in str(exc)
        assert "task-timeout" in str(exc)
    else:
        raise AssertionError("Kling polling timeout should fail explicitly")


def test_http_video_provider_retries_transient_failures(monkeypatch):
    import modules.video_studio.providers as providers_module
    from urllib.error import URLError

    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"output_uri":"http://127.0.0.1/media.mp4"}'

    def fake_urlopen(_request, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise URLError("temporary network error")
        return Response()

    monkeypatch.setattr(providers_module, "urlopen", fake_urlopen)
    monkeypatch.setenv("SALMA_RETRY_ENDPOINT", "http://local.invalid/generate")
    provider = HTTPVideoProvider(
        "test",
        "SALMA_RETRY_ENDPOINT",
        "SALMA_UNUSED_KEY",
        timeout=0.25,
        retries=1,
        retry_backoff=0,
    )
    result = provider.generate(
        GenerationRequest("p", "s", "A shot", "text_to_video", 4)
    )
    assert result.output_uri.endswith("/media.mp4")
    assert calls == [0.25, 0.25]


def test_capability_profiles_expose_dry_run_and_local_modes():
    profiles = capability_profiles(
        {
            "mock": {"label": "Mock", "active": True},
            "comfyui": {
                "label": "ComfyUI",
                "active": False,
                "adapter_ready": True,
                "modes": ["text_to_video", "frames_to_video"],
            },
        },
        {"video": "mock"},
    )
    assert profiles["mock"]["modes"]["extend"]["status"] == "dry_run_only"
    assert profiles["mock"]["provider_id"] == "mock"
    assert profiles["comfyui"]["modes"]["frames_to_video"]["status"] == "supported_locally"
    assert profiles["comfyui"]["modes"]["extend"]["status"] == "unsupported"
    assert profiles["_studio_traits"]["traits"]["motion"]["status"] == "prompt_parameters"


def test_ollama_local_director_and_health_with_mock_http_server():
    response_text = json.dumps(
        {
            "title": "The Quiet Planet",
            "scenes": [
                {
                    "title": "Arrival",
                    "description": "A traveler reaches a silent planet.",
                    "shots": [
                        {
                            "prompt": "Wide dolly shot, blue hour, a lone traveler crosses a silver plain.",
                            "duration_sec": 5,
                            "generation_params": {"camera_motion": "dolly"},
                        }
                    ],
                }
            ],
        }
    )

    from http.server import BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = json.dumps({"models": [{"name": "llama3:latest"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert data["model"] == "llama3"
            assert data["format"] == "json"
            payload = json.dumps({"response": response_text}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        director = OllamaDirector(
            base_url=f"http://127.0.0.1:{server.server_port}",
            model="llama3",
        )
        assert director.health()["model_available"] is True
        project = director.generate_project("A quiet sci-fi short film")
        assert project.title == "The Quiet Planet"
        assert project.all_shots()[0].generation_params["camera_motion"] == "dolly"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_comfyui_submit_poll_download_and_resume(tmp_path):
    from http.server import BaseHTTPRequestHandler

    calls = {"submitted": 0, "job": None, "inputs": None}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/system_stats":
                payload = b'{"devices":[]}'
            elif self.path.startswith("/history/"):
                job_id = self.path.rsplit("/", 1)[-1]
                payload = json.dumps(
                    {
                        job_id: {
                            "status": {"status_str": "success"},
                            "outputs": {
                                "9": {
                                    "videos": [
                                        {
                                            "filename": "result.mp4",
                                            "subfolder": "",
                                            "type": "output",
                                        }
                                    ]
                                }
                            },
                        }
                    }
                ).encode()
            elif self.path.startswith("/view?"):
                payload = b"small mock video payload"
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            calls["submitted"] += 1
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls["inputs"] = data["prompt"]
            payload = b'{"prompt_id":"job-resume-1"}'
            calls["job"] = "job-resume-1"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            return

    workflow = tmp_path / "workflow.json"
    workflow.write_text(
        json.dumps(
            {
                "1": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}},
                "2": {"class_type": "Seed", "inputs": {"seed": 0}},
            }
        )
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        provider = ComfyUIVideoProvider(
            base_url=f"http://127.0.0.1:{server.server_port}",
            workflow_path=workflow,
            input_map={"prompt": "1.text", "seed": "2.seed"},
            output_dir=tmp_path / "generated",
            poll_timeout=0.1,
            poll_interval=0.001,
        )
        request = GenerationRequest(
            "project",
            "shot",
            "A cinematic establishing shot",
            "text_to_video",
            4,
        )
        result = provider.generate(request)
        assert calls["submitted"] == 1
        assert calls["inputs"]["1"]["inputs"]["text"] == request.prompt
        assert result.metadata["job_id"] == "job-resume-1"
        assert Path(result.output_uri).read_bytes() == b"small mock video payload"

        resumed = provider.generate(
            GenerationRequest(
                "project",
                "shot",
                request.prompt,
                "text_to_video",
                4,
                job_id="job-resume-1",
            )
        )
        assert calls["submitted"] == 1
        assert resumed.metadata["job_id"] == "job-resume-1"
        assert provider.health()["status"] == "online"

        submitted = []
        interrupted = ComfyUIVideoProvider(
            base_url=f"http://127.0.0.1:{server.server_port}",
            workflow_path=workflow,
            input_map={"prompt": "1.text"},
            output_dir=tmp_path / "generated",
            poll_timeout=0,
            on_job_submitted=lambda job_id, _request: submitted.append(job_id),
        )
        try:
            interrupted.generate(
                GenerationRequest(
                    "project",
                    "shot-new",
                    "A second cinematic shot",
                    "text_to_video",
                    4,
                )
            )
        except GenerationPendingError as exc:
            assert exc.job_id == "job-resume-1"
        else:
            raise AssertionError("A zero poll budget should return a resumable job.")
        assert submitted == ["job-resume-1"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_comfyui_pending_job_id_is_saved_for_resume(tmp_path):
    project = make_project()

    class PendingProvider:
        name = "comfyui"

        def generate(self, request: GenerationRequest) -> GenerationResult:
            raise GenerationPendingError("comfy-job-9", "still running")

    report = TimelineAssembler(GenerationRouter(PendingProvider())).build(project)
    shot = project.find_shot("shot-1")
    assert report["failed"] == ["shot-1"]
    assert shot.job_id == "comfy-job-9"
    assert shot.last_provider == "comfyui"
    assert "still running" in shot.errors[0]["message"]


def test_timeline_resumes_pending_batch_with_saved_job_id():
    project = make_project()
    seen_job_ids = []
    calls = 0

    class ResumableProvider:
        name = "comfyui"

        def generate(self, request: GenerationRequest) -> GenerationResult:
            nonlocal calls
            calls += 1
            seen_job_ids.append(request.job_id)
            if calls == 1:
                raise GenerationPendingError("job-resume-2", "ComfyUI is rendering")
            return GenerationResult(
                "file:///tmp/finished.mp4",
                "comfyui",
                {"job_id": request.job_id or "job-resume-2"},
            )

    assembler = TimelineAssembler(GenerationRouter(ResumableProvider()))
    first = assembler.build(project)
    assert first["failed"] == ["shot-1"]
    assert project.find_shot("shot-1").job_id == "job-resume-2"
    saved = project.find_shot("shot-1")
    saved.status = "needs_regen"
    second = assembler.build(project)
    assert second["generated"] == ["shot-1"]
    assert seen_job_ids == [None, "job-resume-2"]
    assert saved.job_id == "job-resume-2"
    assert project.export["batches"]["full"]["shots"][0]["job_id"] == "job-resume-2"


def test_local_audio_generator_saves_audio_outside_project(tmp_path):
    from http.server import BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            payload = b"RIFFlocal-audio"
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        generator = LocalAudioGenerator(
            tts_endpoint=f"http://127.0.0.1:{server.server_port}/tts",
            output_dir=tmp_path / "media",
        )
        generated = generator.generate("dialogue", "Welcome home.", "cue-1")
        assert Path(generated["uri"]).read_bytes() == b"RIFFlocal-audio"
        assert generator.health()["tts"]["status"] == "ready"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_image_project_and_variant_restore(tmp_path):
    app = StudioApplication(tmp_path / "image-studio.json")
    image_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jXioAAAAASUVORK5CYII="
    )
    created = app.create_project(
        {
            "source_type": "image",
            "scenario": "A cyclist travels through a neon market at midnight.",
            "title": "Neon Ride",
            "mime_type": "image/png",
            "data_base64": base64.b64encode(image_bytes).decode(),
        }
    )
    shot = created["state"]["project"]["scenes"][0]["shots"][0]
    assert shot["mode"] == "frames_to_video"
    assert shot["start_frame"]
    assert shot["asset_refs"]

    original_prompt = shot["prompt"]
    patched = app.patch_shot(
        shot["shot_id"],
        {"prompt": "A cyberpunk cyclist turns beneath neon signs"},
    )
    assert patched["shot"]["variants"][0]["prompt"] == original_prompt
    asset_id = shot["asset_refs"][0]
    original_asset = next(asset for asset in app.project.assets if asset.asset_id == asset_id)
    app.add_asset(
        {
            "name": "Opening reference",
            "role": "location",
            "description": "Replacement reference",
            "uri": "file:///tmp/replacement.png",
        }
    )
    assert max(
        (asset for asset in app.project.assets if asset.asset_id == asset_id),
        key=lambda asset: asset.version,
    ).metadata["description"] == "Replacement reference"
    restored = app.restore_variant(shot["shot_id"], 0)
    assert restored["shot"]["prompt"] == original_prompt
    assert restored["shot"]["status"] == "needs_regen"
    latest_asset = max(
        (asset for asset in app.project.assets if asset.asset_id == asset_id),
        key=lambda asset: asset.version,
    )
    assert latest_asset.uri == original_asset.uri
    assert latest_asset.metadata["description"] == original_asset.metadata["description"]
    tree = app.state()["variant_trees"][shot["shot_id"]]
    assert tree["shot_id"] == shot["shot_id"]
    assert tree["variants"]


def test_variant_restore_restores_audio_associated_with_shot(tmp_path):
    app = StudioApplication(tmp_path / "variant-audio.json")
    app.project = make_project()
    app.project.timeline.audio_cues[0].shot_id = "shot-1"
    shot_id = "shot-1"
    original_text = app.project.timeline.audio_cues[0].text
    app.patch_shot(shot_id, {"prompt": "A different harbor shot"})
    app.patch_audio(
        "cue-1",
        {"text": "Replacement dialogue"},
    )
    restored = app.restore_variant(shot_id, 0)
    assert restored["shot"]["prompt"] == "A sunrise over the sea"
    assert app.project.timeline.audio_cues[0].text == original_text
    assert app.project.timeline.audio_cues[0].shot_id == shot_id


def test_three_d_ui_controls_are_bound_to_api_routes():
    html = (Path(__file__).resolve().parents[1] / "modules/video_studio/web/index.html").read_text(
        encoding="utf-8"
    )
    js = (Path(__file__).resolve().parents[1] / "modules/video_studio/web/studio.js").read_text(
        encoding="utf-8"
    )
    for control in (
        "three-d-panel",
        "blender-room-run",
        "polyhaven-search",
        "hunyuan-run",
        "unirig-run",
        "map-run",
    ):
        assert f'id="{control}"' in html
    for route in (
        "/api/3d/blender/room",
        "/api/3d/polyhaven/search",
        "/api/3d/polyhaven/download",
        "/api/3d/hunyuan3d/image-to-3d",
        "/api/3d/unirig/auto-rig",
        "/api/3d/map-anything/reconstruct",
    ):
        assert route in js


def test_local_web_ui_and_api_persist_project_mutations(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    monkeypatch.setenv("SALMA_WORKSPACE_ROOT", str(workspace))
    for env_key in (
        "SALMA_BLENDER_MCP_URL",
        "SALMA_HUNYUAN3D_ENDPOINT",
        "SALMA_UNIRIG_ENDPOINT",
        "SALMA_MAP_ANYTHING_ENDPOINT",
    ):
        monkeypatch.delenv(env_key, raising=False)
    project_path = tmp_path / "studio.json"
    app = StudioApplication(project_path)
    monkeypatch.setattr(
        app.three_d_adapters.polyhaven,
        "health",
        lambda: {
            "label": "Poly Haven",
            "status": "online",
            "state": "http_provider",
            "cache_writable": True,
        },
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"

    def call(path, method="GET", body=None, headers=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            base + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        with urllib.request.urlopen(request) as response:
            return response.status, response.read()

    try:
        status, html = call("/")
        assert status == 200
        assert b"Salma Video Studio" in html
        assert call("/api/state")[0] == 200
        state_status, state_payload = call("/api/state")
        state = json.loads(state_payload)
        expected_3d = {
            "blender_mcp",
            "polyhaven",
            "hunyuan_3d",
            "unirig",
            "map_anything",
        }
        assert expected_3d <= set(state["three_d_integrations"])
        assert expected_3d <= set(state["capability_profiles"]["_3d_integrations"])
        assert state_status == 200
        capability_status, capability_payload = call("/api/3d/capabilities")
        assert capability_status == 200
        assert expected_3d <= set(json.loads(capability_payload)["health"])
        _, blender_job = call(
            "/api/3d/blender/scene",
            "POST",
            {"scene": {"name": "Atrium", "objects": []}},
        )
        blender_result = json.loads(blender_job)
        assert blender_result["state"] == "dry_run_only"
        assert (workspace / "state" / "blender_mcp_jobs.jsonl").is_file()
        health_status, health_payload = call("/api/health")
        health = json.loads(health_payload)
        assert health_status == 200
        assert {"ollama", "comfyui", "ffmpeg", "tts", "music"} <= set(health)
        assert expected_3d <= set(health["three_d_integrations"])
        assert health["error_code"] in {"HEALTH_OK", "LOCAL_SERVICES_MISSING"}
        tool_status, tool_payload = call("/api/devtools/status")
        assert tool_status == 200
        assert json.loads(tool_payload)["tools"]["project_validator"]["available"]

        _, created = call(
            "/api/project",
            "POST",
            {
                "source_type": "markdown",
                "scenario": "# Harbor story\n\n## At dusk\n\n### Arrival\nA traveler reaches the harbor.",
            },
        )
        state = json.loads(created)["state"]
        shot_id = state["project"]["scenes"][0]["shots"][0]["shot_id"]
        scene_id = state["project"]["scenes"][0]["scene_id"]
        _, chapter = call(f"/api/scenes/{scene_id}/build", "POST", {})
        assert json.loads(chapter)["build"]["skipped"] == [shot_id]
        _, added = call(
            "/api/assets",
            "POST",
            {"name": "Maya", "role": "character", "description": "Red coat"},
        )
        asset_id = json.loads(added)["asset"]["asset_id"]
        _, versioned = call(
            "/api/assets",
            "POST",
            {
                "name": "Maya",
                "role": "character",
                "description": "Updated red coat reference",
            },
        )
        assert json.loads(versioned)["asset"]["version"] == 2
        image_bytes = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jXioAAAAASUVORK5CYII="
        )
        _, uploaded = call(
            "/api/assets",
            "POST",
            {
                "name": "Harbor ref",
                "role": "location",
                "mime_type": "image/png",
                "data_base64": base64.b64encode(image_bytes).decode(),
            },
        )
        image_asset_id = json.loads(uploaded)["asset"]["asset_id"]
        assert call(f"/api/assets/{image_asset_id}/image")[1] == image_bytes
        _, multi_view = call(
            "/api/assets",
            "POST",
            {
                "name": "Maya turnaround",
                "role": "character",
                "views_base64": {
                    "front": base64.b64encode(image_bytes).decode(),
                    "side": base64.b64encode(image_bytes).decode(),
                },
                "view_mime_types": {
                    "front": "image/png",
                    "side": "image/png",
                },
            },
        )
        multi_asset = json.loads(multi_view)["asset"]
        assert set(multi_asset["views"]) == {"front", "side"}
        assert call(
            f"/api/assets/{multi_asset['asset_id']}/view/side"
        )[1] == image_bytes
        storyboard_status, storyboard = call("/api/storyboard/download")
        assert storyboard_status == 200
        assert b"Harbor story" in storyboard
        assert b"A traveler reaches the harbor." in storyboard
        call(
            f"/api/shots/{shot_id}/patch",
            "POST",
            {"prompt": "Maya walks toward the harbor", "asset_refs": [asset_id]},
        )
        call(f"/api/shots/{shot_id}/extend", "POST", {"seconds": 2})
        call(f"/api/shots/{shot_id}/regenerate", "POST", {})
        call(f"/api/shots/{shot_id}/lock", "POST", {"locked": False})
        _, variation_payload = call(
            f"/api/shots/{shot_id}/variations", "POST", {"count": 2}
        )
        assert len(json.loads(variation_payload)["variations"]) == 2
        _, added_audio = call(
            "/api/audio",
            "POST",
            {
                "kind": "music",
                "text": "Distant piano",
                "start_sec": 1.5,
                "duration_sec": 12,
                "gain_db": -8,
            },
        )
        audio_id = json.loads(added_audio)["cue"]["cue_id"]
        call(
            f"/api/audio/{audio_id}/patch",
            "POST",
            {"offset_sec": 0.75, "gain_db": -9},
        )
        call("/api/export", "POST", {"aspect_ratio": "9:16", "fps": 30, "upscale": "2x"})
        call("/api/export", "POST", {"resolution": 720, "output_path": str(tmp_path / "final.mp4")})
        _, dry_run = call(
            "/api/export/render",
            "POST",
            {
                "dry_run": True,
                "output_path": str(tmp_path / "final.mp4"),
                "aspect_ratio": "9:16",
                "fps": 30,
                "resolution": 720,
                "upscale": "2x",
            },
        )
        render_result = json.loads(dry_run)
        assert render_result["ok"] and render_result["dry_run"]
        assert render_result["plan"]["render_width"] == 1440
        rendered_file = tmp_path / "final.mp4"
        rendered_file.write_bytes(b"0123456789")
        status, media = call(
            "/api/rendered-video",
            headers={"Range": "bytes=2-5"},
        )
        assert status == 206 and media == b"2345"
        shot_file = tmp_path / "shot-preview.mp4"
        shot_file.write_bytes(b"preview bytes")
        app.project.find_shot(shot_id).output_uri = str(shot_file)
        app.project.find_shot(shot_id).variants = [
            {"prompt": "Prior take", "output_uri": str(shot_file)}
        ]
        status, preview = call(
            f"/api/shots/{shot_id}/preview",
            headers={"Range": "bytes=0-6"},
        )
        assert status == 206 and preview == b"preview"
        status, variant_preview = call(
            f"/api/shots/{shot_id}/variants/0/preview",
            headers={"Range": "bytes=0-6"},
        )
        assert status == 206 and variant_preview == b"preview"
        _, styled = call(
            "/api/style",
            "POST",
            {
                "name": "Cyberpunk Neon",
                "palette": ["#111111", "#ff00ff"],
                "contrast": 1.3,
                "motion_speed": 1.5,
            },
        )
        assert json.loads(styled)["project"]["style"]["palette"] == ["#111111", "#ff00ff"]
        _, providers = call("/api/providers", "POST", {"video": "wan"})
        provider_state = json.loads(providers)
        assert provider_state["project"]["provider_settings"]["video"] == "wan"
        assert provider_state["provider_templates"]["wan"]["adapter_ready"] is False
        failed_generation = json.loads(
            call(f"/api/shots/{shot_id}/regenerate", "POST", {})[1]
        )
        assert failed_generation["shot"]["errors"][0]["type"] == "RuntimeError"

        persisted = load_project(project_path)
        saved_shot = persisted.find_shot(shot_id)
        assert saved_shot.prompt == "Maya walks toward the harbor"
        assert saved_shot.asset_refs == [asset_id]
        assert saved_shot.mode == "extend"
        assert saved_shot.duration_sec == 6
        assert persisted.timeline.audio_cues[0].gain_db == -9
        assert persisted.timeline.audio_cues[0].offset_sec == 0.75
        assert persisted.timeline.aspect_ratio == "9:16"
        assert persisted.timeline.fps == 30
        assert persisted.export["resolution"] == 720
        assert persisted.export["last_render"]["status"] == "dry_run"
        assert persisted.style.name == "Cyberpunk Neon"
        assert len(persisted.assets) == 4
        assert call("/api/render-plan")[0] == 200
        _, script = call("/api/render-plan/script")
        assert b"ffmpeg" in script and b"Replace these placeholder paths" in script
        try:
            call(f"/api/assets/{asset_id}", "DELETE")
        except urllib.error.HTTPError as error:
            assert error.code == 409
        else:
            raise AssertionError("Referenced assets must not be deleted")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
