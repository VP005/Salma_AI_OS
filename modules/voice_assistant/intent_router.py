import re

APP_PATTERNS = {
    "notepad": [r"\bnotepad\b", r"المفكرة", r"المفكره", r"bloc-notes", r"bloc notes", r"ouvre.*notes"],
    "calculator": [r"\bcalc\b", r"الحاسبة", r"الحاسبه", r"calculatrice", r"calculette"],
    "explorer": [r"المستكشف", r"explorateur"],
}

FILE_LIST_PATTERNS = [
    r"اعرض الملفات", r"قائمة الملفات", r"الملفات الآمنة",
    r"liste les fichiers", r"afficher les fichiers", r"fichiers",
]

def route_command(text: str) -> dict:
    cleaned = (text or "").strip().lower()
    for app_key, rules in APP_PATTERNS.items():
        if any(re.search(rule, cleaned) for rule in rules):
            return {"action": "open_app", "app_key": app_key, "dry_run": True}
    if any(re.search(rule, cleaned) for rule in FILE_LIST_PATTERNS):
        return {"action": "list_files", "subpath": ""}
    return {"action": "unknown", "raw": text}
