import json, os, time

BASE_DIR = r"E:\Salma_AI_OS"
BUS_FILE = os.path.join(BASE_DIR, "shared_memory.json")

def _default_bus():
    return {
        "updated_at": int(time.time()),
        "knowledge": {},
        "events": [],
    }

def load_bus():
    if os.path.isfile(BUS_FILE):
        try:
            with open(BUS_FILE, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("knowledge", {})
                    data.setdefault("events", [])
                    return data
        except Exception:
            pass
    d = _default_bus()
    save_bus(d)
    return d

def save_bus(data):
    data["updated_at"] = int(time.time())
    with open(BUS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def publish_info(source, key, value):
    bus = load_bus()
    bus["knowledge"][key] = {
        "from": source,
        "value": value,
        "at": int(time.time()),
    }
    bus["events"].append({
        "at": int(time.time()),
        "from": source,
        "type": "info",
        "key": key,
    })
    bus["events"] = bus["events"][-80:]
    save_bus(bus)

def query_info(key, default=None):
    bus = load_bus()
    item = bus.get("knowledge", {}).get(key)
    if isinstance(item, dict):
        return item.get("value", default)
    return default

def ask_helper(requester, target_skill_id, context_note=""):
    import skill_registry
    publish_info(requester, f"help_request:{target_skill_id}", {
        "requester": requester,
        "note": context_note,
    })
    res = skill_registry.run_skill(target_skill_id)
    publish_info(target_skill_id, f"help_response:{requester}", {
        "helper": target_skill_id,
        "result": res,
    })
    return res

def run_collaborative_cycle():
    import skill_registry
    skills = skill_registry.load_skills()
    results = {}
    for sid, spec in skills.items():
        if not spec.get("enabled", True):
            continue
        out = skill_registry.run_skill(sid)
        results[sid] = out
        publish_info(sid, f"last_output:{sid}", out)
        if "disabled" in str(out) or "missing" in str(out):
            helper_res = ask_helper(sid, "security_path_guard", f"fallback for {sid}")
            results[f"{sid}_helper"] = helper_res
    return results
