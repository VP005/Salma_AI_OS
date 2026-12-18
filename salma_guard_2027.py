import hashlib, json, pathlib, traceback

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
AGENTS_FILE = ROOT / "spider_learning" / "agents.json"
EXPECTED_AGENTS_SHA256 = "CB9FB5F8021DBFAB67A6D65567FBDE3632B2135D6EACE875F93BE466014D5E28"
LOG_FILE = ROOT / "exports_2027" / "salma_errors.log"

def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()

def verify_agents_lock() -> dict:
    if not AGENTS_FILE.exists():
        return {"ok": False, "reason": "missing_agents_json"}
    actual = sha256_file(AGENTS_FILE)
    size = AGENTS_FILE.stat().st_size
    ok = (actual == EXPECTED_AGENTS_SHA256 and size == 8084)
    return {"ok": ok, "size": size, "sha256": actual, "policy": "manual_confirmation_required"}

def log_exception(context: str, exc: BaseException) -> str:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = f"[{context}] {type(exc).__name__}: {exc}\n{traceback.format_exc()}\n"
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(entry)
    return str(LOG_FILE)

def safe_read_json(path: pathlib.Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        log_exception(f"json_read:{path}", exc)
        return default
