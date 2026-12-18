from dataclasses import dataclass
import re

@dataclass
class RoutedIntent:
    intent: str
    lang: str
    dry_run: bool = True
    params: dict | None = None

def detect_lang(text: str) -> str:
    return "ar" if re.search(r"[\u0600-\u06FF]", text) else "fr"

def route_command(text: str, repo_dir: str = r"E:\Salma_AI_OS", dry_run: bool = True) -> RoutedIntent:
    raw = (text or "").strip()
    low = raw.lower()
    lang = detect_lang(raw)

    # GitHub / Git
    if any(k in low for k in ["git status", "statut git", "حالة git", "حالة المستودع"]):
        return RoutedIntent("git_status", lang, dry_run=True, params={"repo_dir": repo_dir})
    if any(k in low for k in ["git pull", "سحب التعديلات", "mettre à jour"]):
        return RoutedIntent("git_pull", lang, dry_run=dry_run, params={"repo_dir": repo_dir})

    # Mouse / Keyboard
    m_move = re.search(r"(?:move|déplacer|حرك)\s*(?:to|vers|إلى)?\s*(\d+)\s*[,x\s]\s*(\d+)", low)
    if m_move:
        return RoutedIntent(
            "mouse_move",
            lang,
            dry_run=dry_run,
            params={"x": int(m_move.group(1)), "y": int(m_move.group(2))},
        )
    if any(k in low for k in ["stop", "arrêt", "إيقاف", "طوارئ"]):
        return RoutedIntent("emergency_stop", lang, dry_run=False, params={})

    # Video / Film Studio
    if any(k in low for k in ["assemble", "montage", "تجميع الفيديو", "فيديو"]):
        return RoutedIntent("assemble_timeline", lang, dry_run=dry_run, params={"output_dir": r"E:\Salma_Film_Test"})

    return RoutedIntent("unknown", lang, dry_run=True, params={"raw": raw})
