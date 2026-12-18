import json, os

data = {
    "master_email": "vp0.autonomous.bot@gmail.com",
    "youtube": "https://studio.youtube.com",
    "tiktok": "https://www.tiktok.com/creator-center",
    "instagram": "https://www.instagram.com",
    "facebook": "https://business.facebook.com"
}

with open("vp0_settings.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=4)

print("✔ تم إنشاء ملف الإعدادات المستقلة وحسابات الـ AI بنجاح!")
