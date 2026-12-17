import json
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(r"E:\Salma_AI_OS")
SPECS_DIR = ROOT_DIR / "pro_studio_specs"
LEARN_LOG = SPECS_DIR / "platform_learning_log.json"

DOMAIN_BENCHMARKS = {
    "games": {
        "sources": ["Godot", "Unity", "Unreal Engine"],
        "keep_strengths": [
            "فصل منطق اللعب عن واجهة العرض والمشاهد",
            "إعدادات عرض ودقة عالية (مثل 4K) قابلة للتوسع",
            "حفظ التقدم والبيانات محلياً ببنية واضحة",
        ],
        "drop_weaknesses": [
            "تجنب ربط كل شيء في ملف واحد ضخم يصعب صيانته",
            "تجنب إثقال النموذج الأولي بأصول ضخمة قبل اختبار حلقة اللعب الأساسية",
        ],
    },
    "apps": {
        "sources": ["Desktop Modular UI", "Local-First Storage", "Task Pipelines"],
        "keep_strengths": [
            "واجهة مقسّمة بوضوح مع استجابة فورية دون تجميد الشاشة",
            "حفظ محلي منظم وسهل الاسترجاع",
            "أزرار ذات أفعال واضحة ومحددة",
        ],
        "drop_weaknesses": [
            "تجنب حشو الشاشة بنصوص مكررة أو عناصر بلا وظيفة واضحة",
            "تجنب تعديل البيانات الأساسية تلقائياً دون تحقق",
        ],
    },
    "publishing": {
        "sources": ["YouTube", "Instagram", "TikTok"],
        "keep_strengths": [
            "بداية قوية في الثواني الأولى تناسب سرعة المنصة",
            "ملاءمة الأبعاد والإيقاع لكل منصة بدلاً من نسخ أعمى",
            "تأكيد بشري صريح قبل أي نشر خارجي",
        ],
        "drop_weaknesses": [
            "تجنب العناوين المضللة أو الحشو الطويل في البداية",
            "تجنب النشر العشوائي دون مراجعة الجاهزية",
        ],
    },
    "security": {
        "sources": ["Input Validation", "Local Isolation", "Explicit Consent"],
        "keep_strengths": [
            "التحقق من الروابط والمسارات قبل التنفيذ",
            "إبقاء النشر الخارجي مقيداً بتأكيد بشري صريح",
            "حماية سجل الوكلاء من التعديل غير المقصود",
        ],
        "drop_weaknesses": [
            "تجنب التشغيل التلقائي العشوائي للأوامر الحساسة",
        ],
    },
    "media": {
        "sources": ["4K Visual Pipeline", "Hook and Retention Framing", "Audio Balance"],
        "keep_strengths": [
            "بداية قوية وملائمة لإيقاع كل منصة",
            "تنظيم المشاهد والأصول بدقة عالية",
        ],
        "drop_weaknesses": [
            "تجنب الحشو الطويل أو تشتيت الصوت مع الصورة",
        ],
    },
}


def synthesize_best_of_breed(domain: str, goal: str) -> dict:
    key = domain.strip().lower()
    bench = DOMAIN_BENCHMARKS.get(
        key,
        {
            "sources": ["Source A", "Source B", "Source C"],
            "keep_strengths": [
                "الوضوح والبساطة في التنفيذ مع قابلية التوسع",
                "توثيق الخطوات وحفظ النتائج محلياً",
            ],
            "drop_weaknesses": [
                "تجنب التعقيد غير المبرر والخطوات العشوائية",
            ],
        },
    )

    result = {
        "created_at": datetime.now().isoformat(),
        "domain": domain,
        "goal": goal,
        "evaluated_sources": bench["sources"],
        "adopted_strengths": bench["keep_strengths"],
        "excluded_weaknesses": bench["drop_weaknesses"],
    }

    SPECS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = SPECS_DIR / f"synthesized_{key}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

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
        "event": "best_of_breed_synthesis",
        "domain": domain,
        "goal": goal,
        "file": str(out_file),
    })
    LEARN_LOG.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"saved_file": str(out_file), "synthesis": result}


if __name__ == "__main__":
    print("Domains ready:", list(DOMAIN_BENCHMARKS.keys()))
