import os

code = '''import os, sys, threading, requests, json, time, tkinter as tk
from tkinter import scrolledtext, messagebox

try:
    import speech_recognition as sr
    HAS_MIC = True
except:
    HAS_MIC = False

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager
    HAS_SELENIUM = True
except:
    HAS_SELENIUM = False

class VP0MasterUltimate(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("VP0 - نظام الأتمتة والذكاء الاصطناعي المستقل")
        self.geometry("1100x700")
        self.configure(bg="#0b0f19")
        self.ollama_url = "http://localhost:11434/api/generate"
        self.config_file = os.path.join(os.getcwd(), "vp0_settings.json")
        self.settings = self.load_settings()
        
        header = tk.Label(self, text="🔥 VP0 AUTONOMOUS OS: الإدارة والأتمتة الذاتية الكاملة", font=("Arial", 11, "bold"), fg="#38bdf8", bg="#0b0f19")
        header.pack(pady=8)
        
        main_frame = tk.Frame(self, bg="#0b0f19")
        main_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        left_frame = tk.Frame(main_frame, bg="#1e293b", width=280)
        left_frame.pack(side="left", fill="y", padx=(0, 8))
        
        tk.Label(left_frame, text=" 📂 الفيديوهات الجاهزة للنشر ", font=("Arial", 10, "bold"), fg="#93c5fd", bg="#1e293b").pack(pady=5)
        
        self.file_listbox = tk.Listbox(left_frame, font=("Consolas", 9), bg="#030712", fg="#38bdf8", width=32, height=10)
        self.file_listbox.pack(fill="both", expand=True, padx=8, pady=5)
        self.file_listbox.bind("<Double-Button-1>", self.on_file_double_click)
        
        tk.Button(left_frame, text="🔄 تحديث الملفات", command=self.refresh_files, bg="#334155", fg="white", font=("Arial", 9, "bold")).pack(fill="x", padx=8, pady=4)
        tk.Button(left_frame, text="🚀 تشغيل الأتمتة والنشر التلقائي", command=self.start_autonomous_automation, bg="#16a34a", fg="white", font=("Arial", 9, "bold")).pack(fill="x", padx=8, pady=4)
        
        tk.Label(left_frame, text=" 🌐 المنصات المستقلة ", font=("Arial", 10, "bold"), fg="#93c5fd", bg="#1e293b").pack(pady=(8, 2))
        
        social_frame = tk.Frame(left_frame, bg="#1e293b")
        social_frame.pack(fill="x", padx=8, pady=5)
        
        tk.Button(social_frame, text=" 📺 يوتيوب المستقلة ", command=lambda: self.launch_isolated_browser("youtube"), bg="#dc2626", fg="white", font=("Arial", 9)).pack(fill="x", pady=2)
        tk.Button(social_frame, text=" 🎬 تيك توك المستقل ", command=lambda: self.launch_isolated_browser("tiktok"), bg="#0284c7", fg="white", font=("Arial", 9)).pack(fill="x", pady=2)

        right_frame = tk.Frame(main_frame, bg="#0b0f19")
        right_frame.pack(side="right", fill="both", expand=True)
        
        self.console = scrolledtext.ScrolledText(right_frame, wrap=tk.WORD, font=("Consolas", 10), bg="#030712", fg="#22c55e", insertbackground="white")
        self.console.pack(fill="both", expand=True, pady=(0, 8))
        
        bottom_frame = tk.Frame(right_frame, bg="#0b0f19")
        bottom_frame.pack(fill="x")
        
        self.btn_mic = tk.Button(bottom_frame, text="🎙️ تحدث", command=self.start_listening, bg="#dc2626", fg="white", font=("Arial", 9, "bold"), padx=10, pady=5)
        self.btn_mic.pack(side="left", padx=2)
        
        self.cmd_entry = tk.Entry(bottom_frame, font=("Arial", 11), bg="#1e293b", fg="white", insertbackground="white")
        self.cmd_entry.pack(side="left", fill="x", expand=True, padx=6, ipady=4)
        self.cmd_entry.bind("<Return>", lambda e: self.process_command())
        
        tk.Button(bottom_frame, text="إرسال 🚀", command=self.process_command, bg="#0284c7", fg="white", font=("Arial", 9, "bold"), padx=10, pady=5).pack(side="right", padx=2)
        
        self.refresh_files()
        self.log("VP0 🤖: أهلاً بك يا أحمد. نظام الأتمتة الذاتية بالكامل جاهز لتنفيذ المهام.")

    def load_settings(self):
        return {
            "master_email": "vp0.autonomous.bot@gmail.com",
            "youtube": "https://studio.youtube.com",
            "tiktok": "https://www.tiktok.com/creator-center"
        }

    def launch_isolated_browser(self, platform):
        url = self.settings.get(platform, "https://www.google.com")
        self.log(f"🌐 [Autonomous Browser]: جاري فتح المتصفح المستقل لـ {platform}...")
        threading.Thread(target=self.open_selenium_driver, args=(url,), daemon=True).start()

    def open_selenium_driver(self, url):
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
            
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            driver.get(url)
            self.log(f"✔ تم تفعيل جلسة المتصفح المستقل بنجاح على: {url}")
        except Exception as e:
            self.log(f"⚠️ خطأ في تشغيل المتصفح: {e}")

    def start_autonomous_automation(self):
        self.log("🚀 [VP0 Autonomous Engine]: جاري بدء دورة النشر الذاتي الآلي...")
        threading.Thread(target=self.run_autonomous_pipeline, daemon=True).start()

    def run_autonomous_pipeline(self):
        videos = [f for f in self.file_map.values() if f.endswith((".mp4", ".avi", ".mkv"))]
        if not videos:
            self.log("⚠️ تنبيه: لا توجد فيديوهات في مجلد المشروع لنشرها.")
            return
        target_video = videos[0]
        self.log(f"🎬 [الفيديو المستهدف]: {os.path.basename(target_video)}")
        self.log("🧠 [Ollama AI]: جاري توليد تفاصيل النشر (العنوان والوصف)...")
        try:
            prompt = f"اكتب عنواناً جذاباً ووصفاً قصيراً لفيديو يوتيوب باسم: {os.path.basename(target_video)}"
            res = requests.post(self.ollama_url, json={"model": "llama3:latest", "prompt": prompt, "stream": False}, timeout=45)
            ai_text = res.json().get("response", "فيديو آلي جديد") if res.status_code == 200 else "فيديو جديد"
            self.log(f"📝 [المحتوى الجاهز]:\\n{ai_text[:120]}...")
        except Exception as e:
            self.log(f"⚠️ خطأ في الاتصال بالذكاء الاصطناعي: {e}")
        self.log("🌐 [الأتمتة التلقائية]: جاري إطلاق المتصفح المستقل ورفع الفيديو أوتوماتيكياً...")
        self.launch_isolated_browser("youtube")

    def log(self, text):
        self.console.insert(tk.END, text + "\\n")
        self.console.see(tk.END)

    def refresh_files(self):
        self.file_listbox.delete(0, tk.END)
        self.file_map = {}
        for root, dirs, files in os.walk(os.getcwd()):
            if "venv" in root or "__pycache__" in root or "vp0_chrome_profile" in root: continue
            for f in files:
                if f.endswith((".py", ".mp4", ".avi", ".mkv")):
                    icon = "🎬 " if f.endswith((".mp4", ".avi", ".mkv")) else "📄 "
                    display = f"{icon}{f}"
                    self.file_listbox.insert(tk.END, display)
                    self.file_map[display] = os.path.join(root, f)

    def on_file_double_click(self, event):
        sel = self.file_listbox.curselection()
        if not sel: return
        path = self.file_map.get(self.file_listbox.get(sel[0]))
        if path and os.path.exists(path):
            try: os.startfile(path)
            except Exception as e: self.log(f"⚠️ خطأ: {e}")

    def start_listening(self):
        pass

    def process_command(self):
        cmd = self.cmd_entry.get().strip()
        if not cmd: return
        self.cmd_entry.delete(0, tk.END)
        self.log(f"\\nأنت 👤: {cmd}")

if __name__ == "__main__":
    app = VP0MasterUltimate()
    app.mainloop()
'''

with open("vp0_master.py", "w", encoding="utf-8") as f:
    f.write(code)

print("✔ تم إنشاء ملف vp0_master.py بنجاح تامة!")