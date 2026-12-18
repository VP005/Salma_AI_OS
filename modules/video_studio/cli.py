from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .director import DirectorAgent
from .models import ProjectSpec
from .project_io import load_project, save_project
from .providers import GenerationRouter, MockVideoProvider
from .timeline import TimelineAssembler


def _read_changes(value: str) -> dict[str, Any]:
    path = Path(value)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return json.loads(value)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="salma-video")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="Build shots from a Markdown or JSON scenario.")
    build.add_argument("scenario")
    build.add_argument("--project", required=True)

    patch = commands.add_parser("patch-shot", help="Update a shot and record its prior variant.")
    patch.add_argument("project")
    patch.add_argument("shot_id")
    patch.add_argument("--set", dest="changes", required=True, help="JSON object or JSON file.")

    extend = commands.add_parser("extend-shot", help="Extend a generated shot.")
    extend.add_argument("project")
    extend.add_argument("shot_id")
    extend.add_argument("--seconds", type=float, required=True)

    ui = commands.add_parser("ui", help="Run the local Video Studio web application.")
    ui.add_argument("--project", default="salma_video_project.json")
    ui.add_argument("--host", default="127.0.0.1")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--no-browser", action="store_true")

    render = commands.add_parser("render", help="Render with ffmpeg or print a dry-run plan.")
    render.add_argument("project")
    render.add_argument("--output", default="salma_video_output.mp4")
    render.add_argument("--dry-run", action="store_true")

    for name in ("status", "validate"):
        sub = commands.add_parser(name)
        sub.add_argument("project")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    director = DirectorAgent()
    router = GenerationRouter(MockVideoProvider())
    assembler = TimelineAssembler(router)

    if args.command == "build":
        project = director.load(args.scenario)
        result = assembler.build(project)
        save_project(project, args.project)
        print(json.dumps({"project": args.project, **result}, ensure_ascii=False))
        return 0 if not result["failed"] else 1

    if args.command == "ui":
        from .web_server import serve

        serve(
            project_path=args.project,
            host=args.host,
            port=args.port,
            open_browser=not args.no_browser,
        )
        return 0

    if args.command == "render":
        project = load_project(args.project)
        result = assembler.render(
            project,
            output_path=args.output,
            dry_run=args.dry_run,
        )
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 1

    project: ProjectSpec = load_project(args.project)
    if args.command == "patch-shot":
        assembler.patch_shot(project, args.shot_id, _read_changes(args.changes))
        save_project(project, args.project)
        print(json.dumps({"shot_id": args.shot_id, "status": "needs_regen"}))
        return 0
    if args.command == "extend-shot":
        shot = assembler.extend_shot(project, args.shot_id, args.seconds)
        save_project(project, args.project)
        print(json.dumps({"shot_id": shot.shot_id, "duration_sec": shot.duration_sec}))
        return 0
    if args.command == "status":
        shots = project.all_shots()
        print(
            json.dumps(
                {
                    "project_id": project.project_id,
                    "title": project.title,
                    "shots": len(shots),
                    "completed": sum(bool(shot.output_uri) for shot in shots),
                    "failed": sum(bool(shot.errors) for shot in shots),
                },
                ensure_ascii=False,
            )
        )
        return 0
    if args.command == "validate":
        errors = project.validate()
        print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=False))
        return 0 if not errors else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
