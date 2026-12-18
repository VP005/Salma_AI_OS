import importlib, json, os, time

BASE_DIR = r"E:\Salma_AI_OS"
SKILLS_FILE = os.path.join(BASE_DIR, "learned_skills.json")

DEFAULT_SKILLS = {
    "playbook_sync": {
        "title": "مزامنة خطة النشر والوصف الفرنسي",
        "kind": "local_data",
        "enabled": True,
    },
    "media_hooks": {
        "title": "تشغيل خطافات تجهيز واستيراد المقاطع",
        "kind": "python_modules",
        "modules": ["auto_import_clips", "highlight_pipeline", "studio_engine"],
        "enabled": True,
    },
    "security_path_guard": {
        "title": "فحص سلامة المسارات والملفات المحلية",
        "kind": "security_check",
        "enabled": True,
    },
    "llm_bridge": {
        "title": "جسر النماذج (Ollama / Gemini API)",
        "kind": "model_router",
        "enabled": True,
    },
}

def load_skills():
    if os.path.isfile(SKILLS_FILE):
        try:
            with open(SKILLS_FILE, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
                if isinstance(data, dict) and data:
                    return data
        except Exception:
            pass
    save_skills(DEFAULT_SKILLS)
    return dict(DEFAULT_SKILLS)

def save_skills(skills_dict):
    with open(SKILLS_FILE, "w", encoding="utf-8") as f:
        json.dump(skills_dict, f, ensure_ascii=False, indent=2)

def register_skill(skill_id, title, kind="custom", meta=None):
    skills = load_skills()
    skills[skill_id] = {
        "title": title,
        "kind": kind,
        "meta": meta or {},
        "enabled": True,
        "added_at": int(time.time()),
    }
    save_skills(skills)
    return skills[skill_id]

def run_skill(skill_id):
    skills = load_skills()
    spec = skills.get(skill_id)
    if not spec or not spec.get("enabled", True):
        return f"skill '{skill_id}' disabled or missing"

    kind = spec.get("kind")
    if kind == "python_modules":
        ran = []
        for mod_name in spec.get("modules", []):
            try:
                mod = importlib.import_module(mod_name)
                fn = getattr(mod, "main", None)
                if callable(fn):
                    fn()
                    ran.append(mod_name)
            except Exception:
                pass
        return f"ran={','.join(ran) or 'none'}"

    if kind == "security_check":
        ready = os.path.realpath(os.path.join(BASE_DIR, "videos", "ready_shorts"))
        ok = os.path.commonpath([os.path.realpath(BASE_DIR), ready]) == os.path.realpath(BASE_DIR)
        return f"ready_shorts_confined={ok}"

    return f"ready:{skill_id}"

def run_all_enabled():
    results = {}
    for sid, spec in load_skills().items():
        if spec.get("enabled", True):
            results[sid] = run_skill(sid)
    return results
