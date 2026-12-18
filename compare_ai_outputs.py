import ast
import hashlib
import json
import pathlib
import re
from datetime import datetime, timezone

BASE_DIR = pathlib.Path(r"E:\Salma_AI_OS")
DEFAULT_OUT = BASE_DIR / "distilled_ai_rules.json"


def _extract_python_blocks(text: str) -> list[str]:
    return re.findall(r"```(?:python)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)


def _verify_code_blocks(blocks: list[str]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    for idx, code in enumerate(blocks, start=1):
        try:
            ast.parse(code.lstrip("\ufeff"), filename=f"<ai_block_{idx}>")
        except SyntaxError as exc:
            errors.append(f"block_{idx}_syntax_error: {exc.msg} (line {exc.lineno})")
    return (len(errors) == 0, errors)


def _split_candidate_rules(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        cleaned = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s*", "", raw).strip()
        if len(cleaned) >= 12 and not cleaned.startswith("```"):
            lines.append(cleaned)
    return lines


def compare_and_distill(
    topic: str,
    responses_by_ai: dict[str, str],
    min_score: float = 0.5,
    out_path: pathlib.Path = DEFAULT_OUT,
) -> dict:
    """Compares outputs from multiple AI tools locally and distills high-accuracy rules."""
    normalized_items = []
    ai_rule_sets: dict[str, set[str]] = {}

    for ai_name, output_text in responses_by_ai.items():
        ai_key = ai_name.strip()
        blocks = _extract_python_blocks(output_text)
        code_ok, code_errors = _verify_code_blocks(blocks)
        rules = _split_candidate_rules(output_text)
        ai_rule_sets[ai_key] = set(rules)

        for rule_text in rules:
            rule_id = hashlib.sha256(rule_text.lower().encode("utf-8")).hexdigest()[:12]
            normalized_items.append({
                "rule_id": rule_id,
                "source_ai": ai_key,
                "rule": rule_text,
                "has_python_code": len(blocks) > 0,
                "python_ast_valid": code_ok,
                "code_errors": code_errors,
            })

    all_ais = list(ai_rule_sets.keys())
    total_ais = max(len(all_ais), 1)
    scored_rules = []

    for item in normalized_items:
        agreement_count = sum(
            1 for ai_name, rset in ai_rule_sets.items()
            if item["rule"] in rset
        )
        agreement_ratio = agreement_count / total_ais

        score = round(agreement_ratio * 0.7 + (0.3 if item["python_ast_valid"] else 0.0), 3)
        scored_rules.append({
            **item,
            "agreement_count": agreement_count,
            "total_ais_compared": len(all_ais),
            "accuracy_score": score,
            "accepted_locally": score >= min_score and item["python_ast_valid"],
        })

    best_by_id: dict[str, dict] = {}
    for entry in scored_rules:
        rid = entry["rule_id"]
        if rid not in best_by_id or entry["accuracy_score"] > best_by_id[rid]["accuracy_score"]:
            best_by_id[rid] = entry

    distilled = sorted(best_by_id.values(), key=lambda x: x["accuracy_score"], reverse=True)
    accepted = [r for r in distilled if r["accepted_locally"]]

    existing = {"runs": []}
    if out_path.exists():
        loaded = json.loads(out_path.read_text(encoding="utf-8-sig"))
        if isinstance(loaded, dict) and isinstance(loaded.get("runs"), list):
            existing = loaded

    run_record = {
        "compared_at": datetime.now(timezone.utc).isoformat(),
        "topic": topic,
        "compared_tools": all_ais,
        "min_score": min_score,
        "accepted_rules_count": len(accepted),
        "total_candidate_rules": len(distilled),
        "accepted_rules": accepted,
        "all_evaluated_rules": distilled,
        "guards": {
            "agents_19_untouched": True,
            "external_publish_requires_manual_confirmation": True,
            "execution_mode": "local_only",
        },
    }
    existing["runs"].append(run_record)
    existing["updated_at"] = datetime.now(timezone.utc).isoformat()

    serialized = json.dumps(existing, ensure_ascii=False, indent=2)
    json.loads(serialized)
    out_path.write_text(serialized + "\n", encoding="utf-8")

    return {
        "saved_to": str(out_path),
        "topic": topic,
        "compared_tools": all_ais,
        "accepted_rules_count": len(accepted),
        "total_candidate_rules": len(distilled),
        "top_rules": [r["rule"] for r in accepted[:5]],
        "status": "distilled_locally",
    }
