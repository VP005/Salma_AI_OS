import json

from modules.video_studio.assets import AssetsRegistry
from modules.video_studio.cli import main
from modules.video_studio.controller import ProjectController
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
    MockVideoProvider,
)
from modules.video_studio.timeline import TimelineAssembler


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
                kind="music",
                asset_id=None,
                start_sec=0,
                duration_sec=5,
                offset_sec=0.25,
                gain_db=-6,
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
        assert "input frame" in str(exc)
    else:
        raise AssertionError("frames_to_video without frames should fail")


def test_validation_and_export_plan():
    project = make_project()
    project.timeline.aspect_ratio = "9:16"
    project.timeline.fps = 30
    project.timeline.upscale = "2x"
    project.find_shot("shot-1").output_uri = "mock://video/clip.mp4"
    plan = TimelineAssembler(GenerationRouter(MockVideoProvider())).export_plan(project)
    assert (plan["width"], plan["height"], plan["fps"]) == (1080, 1920, 30)
    assert plan["execution"] == "not_run"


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
