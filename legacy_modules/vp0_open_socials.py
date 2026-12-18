import os, json, time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

def open_social_dashboards():
    workspace = os.getcwd()
    profile_dir = os.path.join(workspace, "chrome_profile")
    log_path = os.path.join(workspace, "apex_analytics", "publishing_log.json")

    print("📊 [VP0 Socials Audit]: Loading publishing logs...")
    if os.path.exists(log_path):
        with open(log_path, "r", encoding="utf-8") as f:
            logs = json.load(f)
            print(json.dumps(logs, indent=4, ensure_ascii=False))
    else:
        print("ℹ [Notice]: No publishing log found yet.")

    print("\n🌐 [Browser Launch]: Opening social media creator studios with persistent session...")
    options = webdriver.ChromeOptions()
    options.add_argument(f"user-data-dir={profile_dir}")

    try:
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        
        # فتح استوديو يوتيوب
        driver.get("https://studio.youtube.com")
        
        # فتح تيك توك في تبويب جديد
        driver.execute_script("window.open('https://www.tiktok.com/creator-center', '_blank');")
        
        # فتح إنستغرام في تبويب جديد
        driver.execute_script("window.open('https://www.instagram.com', '_blank');")

        print("✔ [Success]: Social media dashboards opened successfully!")
        print("ℹ المتصفح مفتوح الآن. يمكنك تفقد الفيديوهات والحسابات مباشرة. سيتم الإغلاق التلقائي بعد 5 دقائق أو عند إغلاق النافذة.")
        
        time.sleep(300)
        driver.quit()
    except Exception as e:
        print(f"❌ [Error]: {e}")

if __name__ == "__main__":
    open_social_dashboards()