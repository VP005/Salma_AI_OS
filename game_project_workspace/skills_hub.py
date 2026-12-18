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

def search_unified(q, k=5):
    u = json.loads((WS / "unified_skills_registry.json").read_text(encoding="utf-8-sig"))
    ql = (q or "").lower()
    hits = [s for s in u.get("skills", []) if ql in json.dumps(s, ensure_ascii=False).lower()]
    return hits[:k] if hits else u.get("skills", [])[:k]

def unified_bundle(topic, k=5):
    return {
        "integrity": verify_core(),
        "static_hits": search_unified(topic, k),
        "procedural_hits": proc.query_procedural_skills(topic, k=k),
    }

if __name__ == "__main__":
    t = " ".join(sys.argv[1:]) or "python ffmpeg"
    print(json.dumps(unified_bundle(t, 3), ensure_ascii=False, indent=2))