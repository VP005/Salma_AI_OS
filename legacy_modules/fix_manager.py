import re

with open('vp0_master.py', 'r', encoding='utf-8') as f:
    content = f.read()

# استيراد webdriver_manager في بداية الملف إذا لم يكن موجوداً
if 'webdriver_manager' not in content:
    import_target = "from selenium.webdriver.chrome.options import Options"
    new_imports = "from selenium.webdriver.chrome.options import Options\nfrom selenium.webdriver.chrome.service import Service\nfrom webdriver_manager.chrome import ChromeDriverManager"
    content = content.replace(import_target, new_imports)

# تحديث دالة فتح المتصفح لتستخدم مدير التعريفات التلقائي
old_func = '''    def open_selenium_driver(self, url):
        if not HAS_SELENIUM:
            self.log(\"⚠️ مكتبة selenium غير مثبتة.\")
            return
        try:
            options = Options()
            profile_dir = os.path.join(os.getcwd(), \"vp0_chrome_profile\")
            options.add_argument(f\"user-data-dir={profile_dir}\")
            options.add_argument(\"--start-maximized\")
            options.add_argument(\"--no-sandbox\")
            options.add_argument(\"--disable-dev-shm-usage\")
            options.add_argument(\"--disable-gpu\")
            options.add_argument(\"--remote-allow-origins=*\")
            
            driver = webdriver.Chrome(options=options)
            driver.get(url)
            self.log(f\"✔ تم تفعيل جلسة المتصفح المستقل بنجاح على: {url}\")
        except Exception as e:
            self.log(f\"⚠️ خطأ في تشغيل المتصفح: {e}\")'''

new_func = '''    def open_selenium_driver(self, url):
        if not HAS_SELENIUM:
            self.log("⚠️ مكتبة selenium غير مثبتة.")
            return
        try:
            options = Options()
            profile_dir = os.path.join(os.getcwd(), "vp0_chrome_profile")
            options.add_argument(f"user-data-dir={profile_dir}")
            options.add_argument("--start-maximized")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-gpu")
            options.add_argument("--remote-allow-origins=*")
            
            # استخدام ChromeDriverManager لضبط الإصدار تلقائياً ومنع الانهيار
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            driver.get(url)
            self.log(f"✔ تم تفعيل جلسة المتصفح المستقل بنجاح على: {url}")
        except Exception as e:
            self.log(f"⚠️ خطأ في تشغيل المتصفح: {e}")'''

if old_func in content:
    content = content.replace(old_func, new_func)

with open('vp0_master.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("✔ تم تحديث النظام بنجاح تام!")