import json, os

settings_path = "vp0_settings.json"
if os.path.exists(settings_path):
    with open(settings_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    print("📌 الإعدادات الحالية المخزنة:")
    print(json.dumps(data, indent=4, ensure_ascii=False))
else:
    print("⚠️ ملف الإعدادات غير موجود، جاري إنشاؤه...")
    data = {
        "master_email": "vp0.autonomous.bot@gmail.com",
        "youtube": "https://studio.youtube.com",
        "tiktok": "https://www.tiktok.com/creator-center",
        "instagram": "https://www.instagram.com",
        "facebook": "https://business.facebook.com"
    }
    with open(settings_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    print("✔ تم إنشاء الإعدادات بنجاح!")
