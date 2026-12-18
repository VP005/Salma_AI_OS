import os

with open('vp0_master.py', 'r', encoding='utf-8') as f:
    code = f.read()

# تحديث دالة المتصفح لتتعامل مع مسار الملف الشخصي بسلاسة وتمنع التعارض
old_block = '''            options = Options()
            profile_dir = os.path.join(os.getcwd(), \"vp0_chrome_profile\")
            options.add_argument(f\"user-data-dir={profile_dir}\")'''

new_block = '''            options = Options()
            profile_dir = os.path.abspath(os.path.join(os.getcwd(), "vp0_chrome_profile"))
            if not os.path.exists(profile_dir):
                os.makedirs(profile_dir)
            options.add_argument(f"user-data-dir={profile_dir}")
            options.add_argument("--no-first-run")
            options.add_argument("--no-default-browser-check")'''

if old_block in code:
    code = code.replace(old_block, new_block)
    with open('vp0_master.py', 'w', encoding='utf-8') as f:
        f.write(code)
    print("✔ تم تعديل مسار الملف الشخصي بنجاح!")
else:
    print("⚠️ الملف معدل مسبقاً.")