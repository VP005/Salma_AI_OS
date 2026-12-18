import hashlib, json, pathlib, sys
ROOT = pathlib.Path(r"E:\Salma_AI_OS")
WS = ROOT / "game_project_workspace"
sys.path.insert(0, str(WS))
import procedural_skills_engine as proc

def verify_core():
    ag = ROOT / "spider_learning/agents.json"
    uni = WS / "unified_skills_registry.json"
    return {
        "agents_19_bytes": ag.stat().st_size,
        "agents_19_sha256": hashlib.sha256(ag.read_bytes()).hexdigest()[:16],
        "unified_sha256": hashlib.sha256(uni.read_bytes()).hexdigest()[:16],
        "publish_policy": "manual_confirmation_required",
    }

def _score_skill(skill, terms, require_all=True):
    blob = json.dumps(skill, ensure_ascii=False).lower()
    src = str(skill.get("source", "")).lower()
    sid = str(skill.get("id", "")).lower()
    hits = sum(1 for t in terms if t in blob)
    if require_all and hits < len(terms):
        return -1
    if not require_all and hits == 0:
        return -1
    bonus = 30 if ("learned_skills" in src or sid.startswith("learned_")) else (20 if ("bio_skills_1050" in src or sid.startswith("bio_")) else 0)
    return bonus + hits * 10

def search_unified(q, k=5):
    u = json.loads((WS / "unified_skills_registry.json").read_text(encoding="utf-8-sig"))
    terms = [t for t in (q or "").lower().split() if t]
    skills = u.get("skills", [])
    if not terms:
        return skills[:k]
    exact = [s for _, _, s in sorted(((_score_skill(s, terms, True), i, s) for i, s in enumerate(skills)), key=lambda x: (-x[0], x[1])) if _score_skill(s, terms, True) >= 0]
    seen = {json.dumps(s, ensure_ascii=False, sort_keys=True) for s in exact}
    out = exact[:k]
    if len(out) < k:
        partial = sorted(((_score_skill(s, terms, False), i, s) for i, s in enumerate(skills)), key=lambda x: (-x[0], x[1]))
        for sc, _, s in partial:
            if sc < 0:
                break
            key = json.dumps(s, ensure_ascii=False, sort_keys=True)
            if key not in seen:
                seen.add(key)
                out.append(s)
                if len(out) >= k:
                    break
    return out if out else skills[:k]

def unified_bundle(topic, k=5):
    return {
        "integrity": verify_core(),
        "static_hits": search_unified(topic, k),
        "procedural_hits": proc.query_procedural_skills(topic, k=k),
    }

if __name__ == "__main__":
    t = " ".join(sys.argv[1:]) or "python ffmpeg"
    print(json.dumps(unified_bundle(t, 3), ensure_ascii=False, indent=2))