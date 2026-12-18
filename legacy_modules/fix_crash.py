import os

with open('vp0_master.py', 'r', encoding='utf-8') as f:
    code = f.read()

# دالة فتح المتصفح المحدثة التي تغلق العمليات العالقة وتضيف خيارات الاستقرار المطلقة
old_driver_code = '''    def open_selenium_driver(self, url):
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
            
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            driver.get(url)
            self.log(f\"✔ تم تفعيل جلسة المتصفح المستقل بنجاح على: {url}\")
        except Exception as e:
            self.log(f\"⚠️ خطأ في تشغيل المتصفح: {e}\")'''

new_driver_code = '''    def open_selenium_driver(self, url):
        if not HAS_SELENIUM:
            self.log("⚠️ مكتبة selenium غير مثبتة.")
            return
        try:
            # قتل أي عمليات كروم معلقة في الخلفية لتجنب تداخل الملفات
            os.system("taskkill /f /im chromedriver.exe >nul 2>&1")
            
            options = Options()
            profile_dir = os.path.join(os.getcwd(), "vp0_chrome_profile")
            options.add_argument(f"user-data-dir={profile_dir}")
            options.add_argument("--start-maximized")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-gpu")
            options.add_argument("--remote-allow-origins=*")
            options.add_argument("--disable-software-rasterizer")
            
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            driver.get(url)
            self.log(f"✔ تم تفعيل جلسة المتصفح المستقل بنجاح على: {url}")
        except Exception as e:
            self.log(f\"⚠️ خطأ في تشغيل المتصفح: {e}\")'''

if old_driver_code in code:
    code = code.replace(old_driver_code, new_driver_code)
    with open('vp0_master.py', 'w', encoding='utf-8') as f:
        f.write(code)
    print("✔ تم تحديث دالة المتصفح بنجاح تامة!")
else:
    print("⚠️ تنبيه: الملف محدث مسبقاً أو أن النص مختلف قليلاً.")