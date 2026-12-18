import os

with open('vp0_master.py', 'r', encoding='utf-8') as f:
    code = f.read()

# استبدال إعدادات المتصفح القديمة بإعدادات تمويه متقدمة تمنع اكتشاف الأتمتة
old_options = '''            options = Options()
            profile_dir = os.path.abspath(os.path.join(os.getcwd(), \"vp0_chrome_profile\"))
            if not os.path.exists(profile_dir):
                os.makedirs(profile_dir)
            options.add_argument(f\"user-data-dir={profile_dir}\")
            options.add_argument(\"--no-first-run\")
            options.add_argument(\"--no-default-browser-check\")'''

new_options = '''            options = Options()
            profile_dir = os.path.abspath(os.path.join(os.getcwd(), "vp0_chrome_profile"))
            if not os.path.exists(profile_dir):
                os.makedirs(profile_dir)
            options.add_argument(f"user-data-dir={profile_dir}")
            options.add_argument("--no-first-run")
            options.add_argument("--no-default-browser-check")
            
            # إعدادات التمويه المتقدمة لتجاوز حظر جوجل للأتمتة
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option("useAutomationExtension", False)'''

if old_options in code:
    code = code.replace(old_options, new_options)
    with open('vp0_master.py', 'w', encoding='utf-8') as f:
        f.write(code)
    print("✔ تم تحديث إعدادات التمويه الأمني بنجاح!")
else:
    print("⚠️ تنبيه: الملف محدث مسبقاً.")