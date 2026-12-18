import os

with open('vp0_master.py', 'r', encoding='utf-8') as f:
    code = f.read()

# تحديث دالة المتصفح لتكون متوافقة 100% مع الإصدارات الحديثة لكروم وبدون تداخل
old_driver = '''    def open_selenium_driver(self, url):
        if not HAS_SELENIUM:
            self.log(\"⚠️ مكتبة selenium غير مثبتة.\")
            return
        try:
            # قتل أي عمليات كروم معلقة في الخلفية لتجنب تداخل الملفات
            os.system(\"taskkill /f /im chromedriver.exe >nul 2>&1\")
            
            options = Options()
            profile_dir = os.path.abspath(os.path.join(os.getcwd(), \"vp0_chrome_profile\"))
            if not os.path.exists(profile_dir):
                os.makedirs(profile_dir)
            options.add_argument(f\"user-data-dir={profile_dir}\")
            options.add_argument(\"--no-first-run\")
            options.add_argument(\"--no-default-browser-check\")
            
            # إعدادات التمويه المتقدمة لتجاوز حظر جوجل للأتمتة
            options.add_argument(\"--disable-blink-features=AutomationControlled\")
            options.add_experimental_option(\"excludeSwitches\", [\"enable-automation\"])
            options.add_experimental_option(\"useAutomationExtension\", False)
            
            options.add_argument(\"--start-maximized\")
            options.add_argument(\"--no-sandbox\")
            options.add_argument(\"--disable-dev-shm-usage\")
            options.add_argument(\"--disable-gpu\")
            options.add_argument(\"--remote-allow-origins=*\")
            options.add_argument(\"--disable-software-rasterizer\")
            
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            driver.get(url)
            self.log(f\"✔ تم تفعيل جلسة المتصفح المستقل بنجاح على: {url}\")
        except Exception as e:
            self.log(f\"⚠️ خطأ في تشغيل المتصفح: {e}\")'''

new_driver = '''    def open_selenium_driver(self, url):
        if not HAS_SELENIUM:
            self.log("⚠️ مكتبة selenium غير مثبتة.")
            return
        try:
            os.system("taskkill /f /im chromedriver.exe >nul 2>&1")
            
            options = Options()
            profile_dir = os.path.abspath(os.path.join(os.getcwd(), "vp0_chrome_profile"))
            if not os.path.exists(profile_dir):
                os.makedirs(profile_dir)
                
            options.add_argument(f"user-data-dir={profile_dir}")
            options.add_argument("--start-maximized")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-gpu")
            options.add_argument("--remote-allow-origins=*")
            options.add_argument("--disable-software-rasterizer")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option("useAutomationExtension", False)
            
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            driver.get(url)
            self.log(f"✔ تم تفعيل جلسة المتصفح المستقل بنجاح على: {url}")
        except Exception as e:
            self.log(f"⚠️ خطأ في تشغيل المتصفح: {e}")'''

if old_driver in code:
    code = code.replace(old_driver, new_driver)
    with open('vp0_master.py', 'w', encoding='utf-8') as f:
        f.write(code)
    print("✔ تم ضبط وتصحيح دالة المتصفح النهائية بنجاح!")
else:
    print("⚠️ تنبيه: الملف محدث مسبقاً.")