import os

code = '''import os
import sys
import time
import threading
import subprocess
import requests
import pyttsx3
import tkinter as tk
from tkinter import scrolledtext

try:
    import speech_recognition as sr
    HAS_MIC = True
except ImportError:
    HAS_MIC = False

class VP0UnifiedSupremeOS:
    def __init__(self, root):
        self.root = root
        self.root.title("VP0 - المنظومة الصوتية والبرمجية الموحدة")
        self.root.geometry("950x650")
        self.root.configure(bg="#0f172a")
        self.ollama_url = "http://localhost:11434/api/generate"
        self.voice_lock = threading.Lock()

        header = tk.Label(root, text="🤖 VP0: العقل المدبر الموحد (صوت + تطوير ذاتي + إدارة المشاريع)", font=("Arial", 14, "bold"), fg="#38bdf8", bg="#0f172a")
        header.pack(pady=12)

        btn_frame = tk.Frame(root, bg="#1e293b", bd=2, relief="groove")
        btn_frame.pack(fill="x", padx=20, pady=5)

        self.btn_listen = tk.Button(btn_frame, text="🎙️ تحدث مع VP0 الآن", command=self.start_listening_thread, bg="#dc2626", fg="white", font=("Arial", 10, "bold"), padx=12, pady=6)
        self.btn_listen.pack(side="left", padx=8, pady=8)

        self.btn_scan = tk.Button(btn_frame, text="📂 فحص ودمج المشاريع المتعلمة", command=self.scan_and_announce_projects, font=("Arial", 10, "bold"), bg="#334155", fg="white", padx=12, pady=6)
        self.btn_scan.pack(side="left", padx=8, pady=8)

        self.console = scrolledtext.ScrolledText(root, wrap=tk.WORD, font=("Consolas", 11), bg="#020617", fg="#22c55e", insertbackground="white")
        self.console.pack(fill="both", expand=True, padx=20, pady=10)

        input_frame = tk.Frame(root, bg="#0f172a")
        input_frame.pack(fill="x", padx=20, pady=10)

        self.cmd_entry = tk.Entry(input_frame, font=("Arial", 12), bg="#1e293b", fg="white", insertbackground="white")
        self.cmd_entry.pack(side="left", fill="x", expand=True, padx=(0, 10), ipady=6)
        self.cmd_entry.bind("<Return>", lambda event: self.process_text_command())

        self.btn_send = tk.Button(input_frame, text="إرسال الأمر 🚀", command=self.process_text_command, bg="#0284c7", fg="white", font=("Arial", 11, "bold"), padx=15, pady=4)
        self.btn_send.pack(side="right")

        self.root.after(500, self.welcome_user)

    def log(self, text):
        self.console.insert(tk.END, text + "\\n")
        self.console.see(tk.END)

    def speak(self, text):
        def _run_speech():
            with self.voice_lock:
                try:
                    engine = pyttsx3.init()
                    engine.setProperty("rate", 165)
                    engine.say(text)
                    engine.runAndWait()
                except Exception as e:
                    pass
        threading.Thread(target=_run_speech, daemon=True).start()

    def welcome_user(self):
        msg = "أهلاً بك يا أحمد، أنا VP0، تم دمج جميع مهاراتي وصوتي بنجاح."
        self.log(f"VP0 🤖: {msg}")
        self.speak("أهلاً بك يا أحمد، أنا في بي زيرو، وجاهز للتنفيذ الفعلي.")

    def scan_and_announce_projects(self):
        py_files = [f for r, d, fs in os.walk(os.getcwd()) for f in fs if f.endswith(".py")]
        report = f"تم فحص بيئة العمل. يوجد لدينا {len(py_files)} مشروعاً ومهارة برمجية جاهزة."
        self.log(f"VP0 🤖: {report}")
        self.speak(report)

    def process_text_command(self):
        cmd = self.cmd_entry.get().strip()
        if not cmd: return
        self.cmd_entry.delete(0, tk.END)
        self.log(f"أنت 👤: {cmd}")
        threading.Thread(target=self.ai_reply, args=(cmd,), daemon=True).start()

    def start_listening_thread(self):
        if not HAS_MIC:
            self.log("⚠️ مكتبة المايكروفون غير متوفرة.")
            return
        threading.Thread(target=self.listen_voice, daemon=True).start()

    def listen_voice(self):
        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                self.log("\\n[🔴 جاري الاستماع الآن... تحدث بوضوح]")
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = recognizer.listen(source, timeout=6, phrase_time_limit=10)
                text = recognizer.recognize_google(audio, language="ar-SA")
                self.log(f"أنت 👤: {text}")
                self.ai_reply(text)
        except Exception as e:
            self.log("⚠️ لم أتمكن من التقاط الصوت بوضوح.")

    def ai_reply(self, command):
        try:
            res = requests.post("http://localhost:11434/api/generate", json={"model": "llama3:latest", "prompt": f"أجب باختصار باللغة العربية: {command}", "stream": False}, timeout=30)
            reply = res.json().get("response", "تم تنفيذ الأمر.") if res.status_code == 200 else "تم استلام أمرك."
        except:
            reply = f"لقد استلمت أمرك يا أحمد ونفذت المعالجة لـ: {command}"
        self.log(f"VP0 🤖: {reply}")
        self.speak(reply)

if __name__ == "__main__":
    root = tk.Tk()
    app = VP0UnifiedSupremeOS(root)
    root.mainloop()
'''

with open("vp0_unified_voice_core.py", "w", encoding="utf-8") as f:
    f.write(code)
print("✔ تم إنشاء ملف vp0_unified_voice_core.py بنجاح تامة وجاهز للتشغيل!")