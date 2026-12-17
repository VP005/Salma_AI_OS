import ast
import json
import pathlib
from datetime import datetime, timezone


def build_ai_capabilities_knowledge(out_path: str = "learned_ai_capabilities.json") -> dict:
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "invariants": {
            "agents_count": 19,
            "agents_locked": True,
            "external_publish_requires_explicit_manual_confirmation": True,
        },
        "external_ai_tools": {
            "claude": {
                "strengths": [
                    "deep code review and architecture reasoning",
                    "complex debugging and refactoring plans",
                    "clear technical documentation and workflows",
                ],
                "usage_rule": "Treat suggestions as drafts; verify locally with AST and syntax checks before committing.",
            },
            "chatgpt": {
                "strengths": [
                    "rapid brainstorming, structuring, and alternative approaches",
                    "explaining concepts, comparisons, and step-by-step templates",
                    "drafting helper utilities and test scenarios",
                ],
                "usage_rule": "Keep secrets out of prompts; validate outputs locally before integration.",
            },
            "additional_tools": {
                "local_ollama_and_ast": "Primary local drafting and mandatory syntax verification (py_compile / ast.parse).",
                "git_and_github_actions": "Version tracking on main and automated syntax checks on push.",
            },
        },
        "skill_application_policy": [
            "Never add, remove, or modify the 19 agents.",
            "Never perform external publishing without explicit manual confirmation.",
            "Prefer local execution and offline/local verification first.",
        ],
    }

    target = pathlib.Path(out_path)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"saved_to": str(target.resolve()), "status": "learned_and_verified"}


if __name__ == "__main__":
    script_file = pathlib.Path(__file__)
    ast.parse(script_file.read_text(encoding="utf-8"), filename=script_file.name)
    result = build_ai_capabilities_knowledge()
    print(json.dumps(result, ensure_ascii=False))
