import hashlib

DOMAINS = [
    "programming", "ml_learning", "systems", "security",
    "data_eng", "ui_ux", "automation", "bio_strategy"
]
PILLARS = ["thinking", "organization", "ordering", "problem_solving"]
ORGANISMS = [
    "ant_swarm", "bee_hive", "spider_web", "octopus_distributed",
    "crow_reasoning", "mycelium_network", "neural_circuit", "slime_mold"
]
SPACE_SIZE = 10_000_000_000_000_000

TOPIC_HINTS = {
    "programming": ["python", "code", "برمجة", "كود", "api", "script", "git", "bug"],
    "ml_learning": ["ml", "ai", "model", "train", "تعلم", "نموذج", "embeddings", "llm"],
    "systems": ["os", "memory", "thread", "io", "نظام", "ملفات", "ffmpeg", "cache"],
    "security": ["auth", "token", "hash", "أمان", "صلاحيات", "policy", "audit"],
    "data_eng": ["json", "sql", "pipeline", "etl", "بيانات", "manifest", "schema"],
    "ui_ux": ["ui", "ux", "tkinter", "layout", "واجهة", "عرض", "utf8"],
    "automation": ["bot", "cron", "playwright", "أتمتة", "workflow", "queue"],
    "bio_strategy": ["ant", "bee", "bio", "نمل", "نحل", "تنظيم", "ترتيب"],
}

def materialize_skill(index: int, salt: str = "salma_v1") -> dict:
    if not (0 <= index < SPACE_SIZE):
        raise ValueError("index out of 10^16 procedural skill space")
    digest = hashlib.blake2b(f"{salt}:{index}".encode("utf-8"), digest_size=16).hexdigest()
    h_int = int(digest, 16)
    return {
        "id": f"PROC_{index:016d}",
        "domain": DOMAINS[h_int % len(DOMAINS)],
        "pillar": PILLARS[(h_int >> 8) % len(PILLARS)],
        "organism_advisor": ORGANISMS[(h_int >> 16) % len(ORGANISMS)],
        "tier": ((h_int >> 24) % 5) + 1,
        "priority_weight": round(0.5 + (((h_int >> 32) % 250) / 100.0), 2),
        "digest_128": digest,
        "mode": "advisor_mode_only",
    }

def _topic_domains(topic_lower: str) -> set[str]:
    matched = {d for d, hints in TOPIC_HINTS.items() if any(h in topic_lower for h in hints)}
    return matched or {"programming", "ml_learning"}

def query_procedural_skills(topic: str, k: int = 5, salt: str = "salma_v1", window: int = 400) -> list[dict]:
    if k <= 0:
        return []
    topic_norm = (topic or "").strip().lower()
    target_domains = _topic_domains(topic_norm)
    seed_int = int.from_bytes(hashlib.blake2b(f"{salt}:{topic_norm}".encode("utf-8"), digest_size=8).digest(), "big")
    base_index = seed_int % SPACE_SIZE
    candidates, seen = [], set()
    for offset in range(max(window, k * 20)):
        skill = materialize_skill((base_index + offset) % SPACE_SIZE, salt=salt)
        score = skill["tier"] * 1.2 + skill["priority_weight"] + (2.0 if skill["domain"] in target_domains else 0.0) + (0.5 if skill["domain"] not in seen else 0.0)
        skill["query_topic"] = topic
        skill["match_score"] = round(score, 2)
        candidates.append(skill)
        if skill["domain"] in target_domains:
            seen.add(skill["domain"])
    candidates.sort(key=lambda s: (s["match_score"], s["tier"], s["priority_weight"]), reverse=True)
    return candidates[:k]