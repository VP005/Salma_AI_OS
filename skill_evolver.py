import hashlib, json, os, re, time
import skill_registry

BASE_DIR = r"E:\Salma_AI_OS"
SKILLS_DIR = os.path.join(BASE_DIR, "generated_skills")
os.makedirs(SKILLS_DIR, exist_ok=True)

def _slugify(text):
    cleaned = re.sub(r"[^a-zA-Z0-9_\u0600-\u06FF]+", "_", (text or "").strip().lower()).strip("_")
    h = hashlib.sha1((text or "").encode("utf-8", errors="ignore")).hexdigest()[:6]
    return f"skill_{(cleaned[:24] or 'custom')}_{h}"

def learn_from_request(prompt_text, action_kind="workflow_template", meta=None):
    """يحوّل طلبك أو خطوة عملك إلى مهارة محفوظة وقابلة للاستدعاء عند الطلب."""
    skill_id = _slugify(prompt_text)
    title = (prompt_text or "").strip()[:80] or "مهارة مكتسبة تلقائياً"
    entry = skill_registry.register_skill(
        skill_id=skill_id,
        title=title,
        kind=action_kind,
        meta={
            "prompt": prompt_text,
            "learned_at": int(time.time()),
            **(meta or {}),
        },
    )
    return skill_id, entry

def execute_by_request(prompt_text):
    """يبحث عن مهارة مطابقة لطلبك وينفّذها، أو يسجّلها كمهارة جديدة إذا كانت جديدة."""
    q = (prompt_text or "").strip().lower()
    if q.startswith("????") or q.startswith("game"):
        try:
            import game_builder
            g_info = game_builder.build_or_evolve_game(prompt_text)
            sid, _ = learn_from_request(prompt_text, action_kind="game_builder", meta=g_info)
            return {"game_built": sid, "game": g_info}
        except Exception as e:
            return {"game_error": str(e)}
    skills = skill_registry.load_skills()
    for sid, spec in skills.items():
        title = str(spec.get("title", "")).lower()
        prompt_ref = str((spec.get("meta") or {}).get("prompt", "")).lower()
        if q and (q in title or q in prompt_ref or title in q):
            return {"matched": sid, "result": skill_registry.run_skill(sid)}
    new_id, _ = learn_from_request(prompt_text)
    return {"learned_new": new_id, "result": skill_registry.run_skill(new_id)}
