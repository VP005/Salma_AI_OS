from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .models import ProjectSpec, Scene, Shot, new_id


class DirectorAgent:
    """Convert structured JSON or a small Markdown screenplay into a project."""

    def from_json(self, source: str | dict[str, Any]) -> ProjectSpec:
        data = json.loads(source) if isinstance(source, str) else source
        if "project" in data and isinstance(data["project"], dict):
            data = data["project"]
        return ProjectSpec.from_dict(data)

    def from_markdown(self, markdown: str, title: str | None = None) -> ProjectSpec:
        scenes: list[Scene] = []
        project_title = title or "Untitled video"
        scene_title: str | None = None
        scene_lines: list[str] = []
        shot_title: str | None = None
        shot_lines: list[str] = []

        def finish_shot() -> None:
            nonlocal shot_title, shot_lines
            if shot_title is not None and scene_title is not None:
                prompt = " ".join(line.strip() for line in shot_lines).strip()
                scenes[-1].shots.append(
                    Shot(
                        shot_id=new_id("shot"),
                        prompt=prompt or shot_title,
                        status="draft",
                    )
                )
            shot_title, shot_lines = None, []

        def finish_scene() -> None:
            nonlocal scene_title, scene_lines
            finish_shot()
            if scene_title is not None:
                scenes[-1].description = " ".join(
                    line.strip() for line in scene_lines
                ).strip()
                if scene_lines and not scenes[-1].shots:
                    scenes[-1].shots.append(
                        Shot(
                            shot_id=new_id("shot"),
                            prompt=" ".join(
                                line.strip() for line in scene_lines
                            ).strip(),
                        )
                    )
                scene_title, scene_lines = None, []

        for raw_line in markdown.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            heading = re.match(r"^(#{1,3})\s+(.+)$", line)
            if heading:
                level, text = len(heading.group(1)), heading.group(2).strip()
                if level == 1 and not scenes:
                    project_title = title or text
                elif level == 2:
                    finish_scene()
                    scene_title = text
                    scenes.append(Scene(scene_id=new_id("scene"), title=text))
                elif level == 3 and scene_title is not None:
                    finish_shot()
                    shot_title = text
                continue
            if scene_title is None:
                scene_title = "Scene 1"
                scenes.append(Scene(scene_id=new_id("scene"), title=scene_title))
            if shot_title is not None:
                shot_lines.append(line.lstrip("-* "))
            else:
                scene_lines.append(line.lstrip("-* "))
        finish_scene()
        return ProjectSpec(project_id=new_id("project"), title=project_title, scenes=scenes)

    def load(self, path: str | Path) -> ProjectSpec:
        file_path = Path(path)
        text = file_path.read_text(encoding="utf-8")
        if file_path.suffix.lower() == ".json":
            return self.from_json(text)
        if file_path.suffix.lower() in {".md", ".markdown"}:
            return self.from_markdown(text)
        raise ValueError("Scenario must be a .md, .markdown, or .json file.")
