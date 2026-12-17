import ast
import json
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(r"E:\Salma_AI_OS")
SPECS_DIR = ROOT_DIR / "pro_studio_specs"
DRAFTS_DIR = ROOT_DIR / "evolved_drafts"
LEARN_LOG = SPECS_DIR / "platform_learning_log.json"


def _get_json(url: str, timeout: int = 18, method: str = "GET", payload: bytes | None = None) -> dict | list:
    headers = {"User-Agent": "SalmaAIOS/1.0"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=payload, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_web_knowledge(topic: str, timeout: int = 18) -> dict:
    q = urllib.parse.quote(topic.strip())
    sources_found = []

    # 1) محاولة جلب ملخص ويكيبيديا المباشر ثم البحث البديل Opensearch
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{q.replace('%20', '_')}"
        data = _get_json(url, timeout=timeout)
        extract = (data.get("extract") or "").strip() if isinstance(data, dict) else ""
        if extract:
            sources_found.append({"source": "wikipedia_summary", "summary": extract[:800]})
        else:
            raise ValueError("Empty summary")
    except Exception:
        try:
            s_url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={q}&limit=1&format=json"
            s_data = _get_json(s_url, timeout=timeout)
            titles = s_data[1] if isinstance(s_data, list) and len(s_data) > 1 and isinstance(s_data[1], list) else []
            if titles:
                t_slug = urllib.parse.quote(str(titles[0]).replace(" ", "_"))
                t_data = _get_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{t_slug}", timeout=timeout)
                t_ext = (t_data.get("extract") or "").strip() if isinstance(t_data, dict) else ""
                if t_ext:
                    sources_found.append({"source": "wikipedia_search", "title": titles[0], "summary": t_ext[:800]})
                else:
                    sources_found.append({"source": "wikipedia_search", "note": "No summary text"})
            else:
                sources_found.append({"source": "wikipedia_search", "note": "No matching article"})
        except Exception as e2:
            sources_found.append({"source": "wikipedia_summary", "error": str(e2)})

    # 2) محاولة تلخيص عبر Ollama المحلي إن كان متاحاً
    try:
        body = json.dumps({
            "model": "llama3:latest",
            "prompt": f"Summarize key technical best practices for: {topic}",
            "stream": False,
        }).encode("utf-8")
        data = _get_json("http://localhost:11434/api/generate", timeout=timeout, method="POST", payload=body)
        ans = (data.get("response") or "").strip() if isinstance(data, dict) else ""
        if ans:
            sources_found.append({"source": "ollama_local", "summary": ans[:800]})
    except Exception as e:
        sources_found.append({"source": "ollama_local", "error": str(e)})

    return {
        "topic": topic,
        "fetched_at": datetime.now().isoformat(),
        "findings": sources_found,
    }


def generate_and_verify_module(topic: str, knowledge: dict) -> dict:
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = "".join(ch if ch.isalnum() else "_" for ch in topic.lower()).strip("_")[:28] or "module"
    out_py = DRAFTS_DIR / f"evolved_{safe_name}_{stamp}.py"

    clean_notes = []
    for item in knowledge.get("findings", []):
        if "summary" in item:
            clean_notes.append(item["summary"].replace('"""', "'''"))

    code_text = (
        f'"""وحدة مقترحة ومولّدة ذاتياً حول الموضوع: {topic}"""\n\n'
        f"TOPIC = {topic!r}\n"
        f"GENERATED_AT = {datetime.now().isoformat()!r}\n"
        f"KNOWLEDGE_NOTES = {clean_notes!r}\n\n"
        "def run_evolved_capability(context: str = \"\") -> dict:\n"
        "    return {\n"
        "        \"topic\": TOPIC,\n"
        "        \"context\": context,\n"
        "        \"notes_count\": len(KNOWLEDGE_NOTES),\n"
        "        \"status\": \"verified_draft\",\n"
        "    }\n"
    )

    out_py.write_text(code_text, encoding="utf-8")

    syntax_ok = False
    syntax_err = ""
    try:
        ast.parse(code_text)
        syntax_ok = True
    except SyntaxError as exc:
        syntax_err = str(exc)

    result = {
        "module_path": str(out_py),
        "syntax_valid": syntax_ok,
        "syntax_error": syntax_err,
    }

    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    if LEARN_LOG.exists():
        try:
            records = json.loads(LEARN_LOG.read_text(encoding="utf-8"))
            if not isinstance(records, list):
                records = []
        except Exception:
            records = []
    records.append({
        "time": datetime.now().isoformat(),
        "event": "self_evolution_cycle",
        "topic": topic,
        "module_path": str(out_py),
        "syntax_valid": syntax_ok,
    })
    LEARN_LOG.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def learn_and_evolve(topic: str) -> dict:
    knowledge = fetch_web_knowledge(topic)
    module_info = generate_and_verify_module(topic, knowledge)
    return {"knowledge": knowledge, "module": module_info}


if __name__ == "__main__":
    res = learn_and_evolve("Game engine")
    print(json.dumps(res, ensure_ascii=False, indent=2))
