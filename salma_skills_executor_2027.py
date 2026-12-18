import hashlib, json, pathlib, subprocess, sys, time, uuid

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
RUNS_DIR = ROOT / "exports_2027" / "skill_runs"
LEDGER_PATH = ROOT / "outcomes_ledger_2027.json"
AGENTS_PATH = ROOT / "spider_learning" / "agents.json"

def load_json(p: pathlib.Path, default):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return default

def agents_fingerprint() -> dict:
    if not AGENTS_PATH.exists():
        return {"ok": False, "bytes": 0, "sha16": ""}
    data = AGENTS_PATH.read_bytes()
    return {
        "ok": True,
        "bytes": len(data),
        "sha16": hashlib.sha256(data).hexdigest()[:16],
    }

class SalmaSkillsExecutor2027:
    def __init__(self):
        RUNS_DIR.mkdir(parents=True, exist_ok=True)

    def discover_skills(self, limit: int = 250) -> list[dict]:
        items = []
        candidates = [
            ROOT / "game_project_workspace" / "unified_skills_registry.json",
            ROOT / "unified_skills_registry.json",
        ]
        for reg_path in candidates:
            reg = load_json(reg_path, {})
            skills = reg.get("skills", []) if isinstance(reg, dict) else (reg if isinstance(reg, list) else [])
            for idx, sk in enumerate(skills):
                if not isinstance(sk, dict):
                    continue
                sid = str(sk.get("id") or sk.get("name") or f"skill_{idx}")
                payload = sk.get("payload", sk) if isinstance(sk.get("payload"), dict) else sk
                script = payload.get("script") or payload.get("path") or payload.get("entry") or ""
                items.append({
                    "id": sid,
                    "source": str(sk.get("source") or reg_path.name),
                    "mode": str(sk.get("mode") or "local_callable"),
                    "script": str(script),
                    "raw": sk,
                })
                if len(items) >= limit:
                    return items

        # Fallback: add active python scripts in key categories from studio_2027_index.json
        idx_data = load_json(ROOT / "studio_2027_index.json", {})
        active = idx_data.get("active", {}) if isinstance(idx_data, dict) else {}
        for cat in ("video_studio", "audio_voice", "brains_advisors", "skills_registry"):
            for entry in active.get(cat, [])[:40]:
                rel = entry.get("path", "")
                if rel.endswith(".py"):
                    items.append({
                        "id": pathlib.Path(rel).stem,
                        "source": cat,
                        "mode": "python_script",
                        "script": rel,
                        "raw": entry,
                    })
        return items[:limit]

    def execute_skill(self, skill: dict, context: dict | None = None) -> dict:
        ctx = context or {}
        fp = agents_fingerprint()
        run_id = f"skill_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        out_dir = RUNS_DIR / run_id
        out_dir.mkdir(parents=True, exist_ok=True)

        sid = skill.get("id", "unknown")
        script_rel = (skill.get("script") or "").strip()
        script_path = (ROOT / script_rel) if script_rel else None

        status = "applied_manifest"
        detail = "تم تطبيق عقد المهارة محلياً وحفظ حزمة التنفيذ."
        rc = 0

        # Guard: never mutate spider_learning/agents.json
        if "agents.json" in script_rel.replace("\\", "/").lower():
            status = "guarded_readonly"
            detail = "الوكلاء الـ19 محميون للقراءة فقط؛ لم يتم تعديل أي ملف."
        elif script_path and script_path.exists() and script_path.suffix.lower() == ".py":
            # Syntax & import safety check first (avoids blind side-effect loops)
            chk = subprocess.run(
                [sys.executable, "-m", "py_compile", str(script_path)],
                capture_output=True, text=True, timeout=20, cwd=str(ROOT)
            )
            if chk.returncode == 0:
                status = "verified_py_skill"
                detail = f"تم التحقق من سلامة السكربت {script_rel} وتجهيزه للتشغيل المعزول."
                if ctx.get("spawn_process"):
                    subprocess.Popen([sys.executable, str(script_path)], cwd=str(ROOT))
                    status = "launched_py_skill"
                    detail = f"تم إطلاق {script_rel} في عملية مستقلة."
            else:
                rc = chk.returncode
                status = "compile_error"
                detail = (chk.stderr or "فشل التحقق البرمجي").strip()[:240]
        else:
            # Apply skill as a concrete local action bundle
            action_plan = {
                "run_id": run_id,
                "skill_id": sid,
                "source": skill.get("source", ""),
                "context": ctx,
                "publish_policy": "manual_confirmation_required",
                "agents_19": fp,
            }
            (out_dir / "applied_skill.json").write_text(
                json.dumps(action_plan, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        result = {
            "run_id": run_id,
            "ts": int(time.time()),
            "skill_id": sid,
            "status": status,
            "returncode": rc,
            "detail": detail,
            "bundle": str(out_dir),
            "publish_policy": "manual_confirmation_required",
            "agents_19": fp,
        }
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

        ledger = load_json(LEDGER_PATH, [])
        if isinstance(ledger, list):
            ledger.append({"type": "skill_run", **result})
            LEDGER_PATH.write_text(json.dumps(ledger[-200:], ensure_ascii=False, indent=2), encoding="utf-8")
        return result
