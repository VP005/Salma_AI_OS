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
from .workspace import default_project_path
from . import devtools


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
    ui.add_argument("--project", default=str(default_project_path()))
    ui.add_argument("--host", default="127.0.0.1")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--no-browser", action="store_true")

    render = commands.add_parser("render", help="Render with ffmpeg or print a dry-run plan.")
    render.add_argument("project")
    render.add_argument("--output")
    render.add_argument("--dry-run", action="store_true")

    tools = commands.add_parser("devtools", help="Run local studio diagnostics and safe tooling.")
    tool_commands = tools.add_subparsers(dest="tool", required=True)
    python_check = tool_commands.add_parser("check-python")
    python_check.add_argument("paths", nargs="+")
    workspace_check = tool_commands.add_parser("check-workspace")
    workspace_check.add_argument("--config")
    project_check = tool_commands.add_parser("validate-project")
    project_check.add_argument("project")
    motion = tool_commands.add_parser("motion-curve")
    motion.add_argument("project")
    motion.add_argument("shot_id")
    motion.add_argument("--samples", type=int, default=21)
    arabic = tool_commands.add_parser("arabic-check")
    arabic.add_argument("text")
    media = tool_commands.add_parser("media-check")
    media.add_argument("path")
    media.add_argument("--operation", choices=("integrity", "loudness"), default="integrity")
    keyframes = tool_commands.add_parser("keyframes")
    keyframes.add_argument("media")
    keyframes.add_argument("output_dir")
    keyframes.add_argument("--every-seconds", type=float, default=2)
    smoke = tool_commands.add_parser("smoke-test")
    smoke.add_argument("--output")
    tool_commands.add_parser("capabilities")
    patch = tool_commands.add_parser("export-diff")
    patch.add_argument("destination")
    patch.add_argument("--repository", default=".")
    sync = tool_commands.add_parser("safe-sync")
    sync.add_argument("--repository", default=".")
    sync.add_argument("--patch")
    bundle = tool_commands.add_parser("release-bundle")
    bundle.add_argument("project")
    bundle.add_argument("destination")
    bundle.add_argument("--readme")
    draft = tool_commands.add_parser("issue-pr-draft")
    draft.add_argument("--title", required=True)
    draft.add_argument("--summary", required=True)
    draft.add_argument("--test", action="append", default=[])
    editor = tool_commands.add_parser("open-editor")
    editor.add_argument("path")
    fallback = tool_commands.add_parser("simulate-fallback")
    fallback.add_argument("--reference-available", action="store_true")
    seeds = tool_commands.add_parser("seed-vault")
    seeds.add_argument("project")
    seeds.add_argument("--shot-id")
    seeds.add_argument("--seed", type=int)
    contact_sheet = tool_commands.add_parser("contact-sheet")
    contact_sheet.add_argument("project")
    contact_sheet.add_argument("destination")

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

    if args.command == "devtools":
        if args.tool == "check-python":
            result = devtools.check_python(args.paths)
        elif args.tool == "check-workspace":
            result = devtools.check_workspace_paths(args.config)
        elif args.tool == "validate-project":
            result = devtools.validate_project_file(args.project)
        elif args.tool == "motion-curve":
            result = devtools.motion_curve(args.project, args.shot_id, args.samples)
        elif args.tool == "arabic-check":
            result = devtools.arabic_text_status(args.text)
        elif args.tool == "media-check":
            result = devtools.ffmpeg_media_diagnostic(args.path, args.operation)
        elif args.tool == "keyframes":
            result = devtools.extract_keyframes(args.media, args.output_dir, args.every_seconds)
        elif args.tool == "smoke-test":
            result = devtools.ffmpeg_smoke_test(args.output)
        elif args.tool == "capabilities":
            result = devtools.capability_report()
        elif args.tool == "export-diff":
            result = devtools.export_git_patch(args.destination, args.repository)
        elif args.tool == "safe-sync":
            result = devtools.safe_branch_sync(args.repository, args.patch)
        elif args.tool == "release-bundle":
            result = devtools.build_release_bundle(args.project, args.destination, args.readme)
        elif args.tool == "issue-pr-draft":
            print(devtools.issue_pr_draft(args.title, args.summary, args.test))
            return 0
        elif args.tool == "open-editor":
            result = devtools.open_in_editor(args.path)
        elif args.tool == "simulate-fallback":
            result = devtools.simulate_fallback(args.reference_available)
        elif args.tool == "seed-vault":
            result = devtools.seed_vault(args.project, args.shot_id, args.seed)
        elif args.tool == "contact-sheet":
            result = devtools.create_contact_sheet(args.project, args.destination)
        else:
            return 2
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok", True) else 1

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
