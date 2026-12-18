from __future__ import annotations
from collections import namedtuple
from pathlib import Path
import pytest
from modules.video_studio.one_click_bridge import check_workspace_space, resolve_preset, run_one_click_bridge

DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])

@pytest.mark.parametrize(("name", "size"), [
    ("draft_720p", (1280, 720)),
    ("cinema_1080p", (1920, 1080)),
    ("cinema_4k", (3840, 2160)),
    ("master_8k", (7680, 4320)),
])
def test_presets(name: str, size: tuple[int, int]) -> None:
    p = resolve_preset(name, fps=24)
    assert (p.width, p.height) == size

def test_space_guard(tmp_path: Path) -> None:
    p = resolve_preset("master_8k", fps=60)
    r = check_workspace_space(tmp_path, tmp_path / "out", p, 10, disk_usage_fn=lambda _: DiskUsage(100, 99, 1))
    assert not r.ok

def test_resume_bridge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "Salma_Workspace"
    (ws / "Clean_Core").mkdir(parents=True)
    (ws / "Clean_Core" / "video_pipeline.py").write_text("def build_film(*a, **kw): return {}\n", encoding="utf-8")
    out = ws / "outputs" / "generated_videos"
    monkeypatch.setattr("shutil.which", lambda _: "ffmpeg.exe")
    shots = [{"id": i, "duration": 2.0, "fail": i == 2} for i in range(4)]
    def gen(shot, preset, job_id):
        if shot["fail"]:
            raise RuntimeError("boom")
        return out / f"{shot['id']}.mp4"
    r1 = run_one_click_bridge(script_text="s", reference_images=[], shots=shots, workspace_root=ws, outputs_dir=out, shots_per_chapter=2, ai_clip_generator=gen, build_film_fn=lambda *a, **kw: {"mode": "fallback_ken_burns"}, disk_usage_fn=lambda _: DiskUsage(10**13, 0, 10**12), job_id="j1")
    assert r1.chapters_completed == [0] and r1.chapters_remaining == [1]
    shots[2]["fail"] = False
    r2 = run_one_click_bridge(script_text="s", reference_images=[], shots=shots, workspace_root=ws, outputs_dir=out, shots_per_chapter=2, resume_manifest_path=r1.manifest_path, ai_clip_generator=gen, build_film_fn=lambda *a, **kw: {"mode": "clean_core_build_film"}, disk_usage_fn=lambda _: DiskUsage(10**13, 0, 10**12))
    assert r2.chapters_completed == [0, 1] and r2.chapters_remaining == []