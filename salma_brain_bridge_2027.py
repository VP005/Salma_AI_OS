import json, re, urllib.request, urllib.error

OLLAMA_URL = "http://localhost:11434/api/generate"

def is_noise(text: str) -> bool:
    t = (text or "").strip().lower()
    if len(t) < 2:
        return True
    if re.fullmatch(r"[a-z]{1,3}", t):
        return True
    if re.fullmatch(r"(.)\1{2,}", t):
        return True
    letters = re.findall(r"[a-z\u0600-\u06ff]", t)
    if len(letters) >= 4:
        vowels = set("aeiouأإآوي")
        v_ratio = sum(1 for c in letters if c in vowels) / len(letters)
        if v_ratio < 0.12:
            return True
    return False

def ask_local_llm(prompt: str, model: str = "llama3", timeout: int = 8) -> str | None:
    payload = json.dumps({
        "model": model,
        "prompt": (
            "أنت سلمى 2027. أجب بالعربية بإيجاز ووضوح وعمق عملي، "
            "دون قوالب مكررة ودون اقتراح أي push خارجي.\n\n" + prompt
        ),
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL, data=payload,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return (data.get("response") or "").strip() or None
    except (urllib.error.URLError, TimeoutError, Exception):
        return None

def reply_smart(text: str) -> dict:
    if is_noise(text):
        return {
            "mode": "noise_guard",
            "reply": "لم ألتقط عبارة واضحة؛ اكتب هدفك (فيديو، مانغا، لعبة، صوت، أو مهارة) أو فعّل الميكروفون.",
        }
    llm = ask_local_llm(text)
    if llm:
        return {"mode": "ollama_local", "reply": llm}

    # Fallback local router using real engines if Ollama is offline
    low = text.lower()
    if any(k in low for k in ["فيديو", "mp4", "مونتاج", "يوتيوب", "تيك"]):
        from salma_engine_2027 import SalmaEngine2027
        sb = SalmaEngine2027().compile_storyboard({"title": text, "platform": "YouTube"})
        return {"mode": "engine_storyboard", "reply": f"جهّزت سيناريو ({sb['res']}) بعنوان: {sb['hook']}"}
    if any(k in low for k in ["مهارة", "مهارات", "شغّل", "نفّذ"]):
        from salma_skills_executor_2027 import SalmaSkillsExecutor2027
        sks = SalmaSkillsExecutor2027().discover_skills(5)
        return {"mode": "skills_ready", "reply": f"تم رصد {len(sks)} مهارات جاهزة للتطبيق المحلي عبر بوابة SKILLS."}
    return {
        "mode": "local_router",
        "reply": f"تم توجيه «{text}» إلى المسار المحلي الآمن (manual_confirmation_required / NO PUSH). اختر بوابة أو اكتب تفصيلاً أدق.",
    }
