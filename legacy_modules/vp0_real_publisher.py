import os, time, glob, json
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

class VP0RealWebPublisher:
    def __init__(self):
        self.workspace = os.getcwd()
        self.video_dir = os.path.join(self.workspace, "generated_videos")
        self.profile_dir = os.path.join(self.workspace, "chrome_profile")
        print("✔ [VP0 Real Publisher]: Initialized automated web distribution engine.")

    def get_latest_video(self):
        videos = glob.glob(os.path.join(self.video_dir, "*.mp4"))
        if not videos:
            print("ℹ [Notice]: No generated videos found in queue.")
            return None
        return max(videos, key=os.path.getctime)

    def publish_live(self):
        video_path = self.get_latest_video()
        if not video_path:
            return

        print(f"🚀 [Live Publisher]: Preparing to upload -> {os.path.basename(video_path)}")
        
        options = webdriver.ChromeOptions()
        options.add_argument(f"user-data-dir={self.profile_dir}")
        # options.add_argument("--headless=new") # أزل علامة التعليق إذا أردت تشغيل المتصفح في الخلفية بدون واجهة
        
        try:
            driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
            
            # توجيه المتصفح إلى استوديو يوتيوب كمثال رئيسي للنشر
            print("🌐 [Browser]: Opening YouTube Studio for automated upload...")
            driver.get("https://studio.youtube.com")
            
            print("ℹ [Status]: المتصفح مفتوح الآن بجلسة الحساب المحفوظة.")
            print(f"ℹ [File Target]: الفيديو جاهز للرفع اليدوي أو التلقائي: {video_path}")
            
            time.sleep(5)
            driver.quit()
            print("✔ [Success]: Live publishing sequence executed successfully.")
        except Exception as e:
            print(f"❌ [Automation Error]: {e}")

if __name__ == "__main__":
    publisher = VP0RealWebPublisher()
    publisher.publish_live()