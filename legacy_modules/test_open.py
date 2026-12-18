import json, os, webbrowser

settings_path = "vp0_settings.json"
if os.path.exists(settings_path):
    with open(settings_path, "r", encoding="utf-8") as f:
        data = json.load(f)
else:
    data = {
        "master_email": "vp0.autonomous.bot@gmail.com",
        "youtube": "https://studio.youtube.com",
        "tiktok": "https://www.tiktok.com/creator-center",
        "instagram": "https://www.instagram.com",
        "facebook": "https://business.facebook.com"
    }

print("📌 الروابط المستقلة المخزنة حالياً:")
for k, v in data.items():
    print(f" - {k}: {v}")

# فتح المتصفح مع توجيه واضح للمستخدم
url = data.get("youtube", "https://studio.youtube.com")
print(f"\n🌐 جاري فتح الرابط المستقل: {url}")
print("💡 تنبيه: لضمان عدم فتح حسابك الشخصي، تأكد من فتح نافذة تصفح مخفية (Incognito) أو تسجيل الخروج من حسابك الشخصي في نافذة المتصفح المستقلة لمرة واحدة فقط باستخدام الإيميل الموحد: vp0.autonomous.bot@gmail.com")
webbrowser.open(url)
