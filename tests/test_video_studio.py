import json
import base64
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from modules.video_studio.assets import AssetsRegistry
from modules.video_studio.cli import main
from modules.video_studio.controller import ProjectController
from modules.video_studio.continuity import ContinuityGuard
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
    MockVideoProvider,
    PerShotProviderRouter,
)
from modules.video_studio.timeline import TimelineAssembler
from modules.video_studio.web_server import StudioApplication, make_handler
from modules.video_studio.style_engine import STYLE_PRESETS, style_spec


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
    assert plan["ffmpeg_argv"][-1] == "salma_video_output.mp4"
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


def test_style_presets_and_render_parameters_reach_provider(tmp_path):
    assert len(STYLE_PRESETS) == 8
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
    restored = app.restore_variant(shot["shot_id"], 0)
    assert restored["shot"]["prompt"] == original_prompt
    assert restored["shot"]["status"] == "needs_regen"
    tree = app.state()["variant_trees"][shot["shot_id"]]
    assert tree["shot_id"] == shot["shot_id"]
    assert tree["variants"]


def test_local_web_ui_and_api_persist_project_mutations(tmp_path):
    project_path = tmp_path / "studio.json"
    app = StudioApplication(project_path)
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
        call(
            f"/api/shots/{shot_id}/patch",
            "POST",
            {"prompt": "Maya walks toward the harbor", "asset_refs": [asset_id]},
        )
        call(f"/api/shots/{shot_id}/extend", "POST", {"seconds": 2})
        call(f"/api/shots/{shot_id}/regenerate", "POST", {})
        call(f"/api/shots/{shot_id}/lock", "POST", {"locked": False})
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
        status, preview = call(
            f"/api/shots/{shot_id}/preview",
            headers={"Range": "bytes=0-6"},
        )
        assert status == 206 and preview == b"preview"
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
        assert len(persisted.assets) == 3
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
