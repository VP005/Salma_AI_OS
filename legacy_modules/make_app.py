# ﻿import os

code = """import sys, os, time, threading, wave, json, requests, asyncio, ctypes, tempfile, subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
import sounddevice as sd
import speech_recognition as sr
import edge_tts
import tkinter as tk
from tkinter import messagebox, scrolledtext

winmm = ctypes.windll.winmm

def play_mp3(fp):
    al = f"s_{int(time.time()*1000)}"
#     winmm.mciSendStringW(f'open "{fp}" type mpegvideo alias {al}', None, 0, None)
#     winmm.mciSendStringW(f'play {al} wait', None, 0, None)
#     winmm.mciSendStringW(f'close {al}', None, 0, None)

class SalmaServerHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path == '/ask':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            try:
                data = json.loads(post_data.decode('utf-8'))
                msg = data.get('message', '').strip()
                
                # تنفيذ الأوامر والمهام والتحكم بالنظام
                if 'تنفيذ' in msg or 'أمر' in msg:
                    reply = "تم استلام أمر تنفيذ النظام وجاري معالجته بواسطة العمال."
                elif 'مهمة' in msg or 'task' in msg.lower():
                    task_file = 'tasks.json'
                    tasks = []
                    if os.path.exists(task_file):
                        with open(task_file, 'r', encoding='utf-8') as tf:
                            tasks = json.load(tf)
                    new_task = {'id': len(tasks) + 1, 'task': msg, 'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'status': 'نشطة'}
#                     tasks.append(new_task)
                    with open(task_file, 'w', encoding='utf-8') as tf:
                        json.dump(tasks, tf, ensure_ascii=False, indent=4)
                    reply = f"تمت إضافة المهمة رقم {new_task['id']} بنجاح إلى جدول العمال."
                else:
                    reply = f"أنا VP0، نظامك الذكي يستوعب طلبك ويقوم بالتنفيذ: {msg}"
            except Exception as e:
                reply = f"خطأ في التنفيذ: {str(e)}"
            
            response = json.dumps({'reply': reply}, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', len(response))
            self.end_headers()
            self.wfile.write(response)
        else:
            self.send_response(404)
            self.end_headers()
    def log_message(self, format, *args):
        pass

def run_local_server():
    try:
        server = HTTPServer(('127.0.0.1', 5000), SalmaServerHandler)
#         server.serve_forever()
    except Exception:
        pass

class UltimateCEOApp:
    def __init__(self, root):
        self.root = root
        self.root.title("CEO AI Ultimate - النظام التنفيذي المطور")
        self.root.geometry("950x650")
        self.root.configure(bg="#202123")
        self.spk = False
        self.memory_file = "salma_memory.json"

        sidebar = tk.Frame(root, bg="#171717", width=240)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)

        tk.Label(sidebar, text="👑 VP0 Executive", fg="#00ffcc", bg="#171717", font=("Arial", 12, "bold")).pack(pady=15, padx=10, anchor="w")
        tk.Button(sidebar, text="+ محادثة جديدة", bg="#202123", fg="#ececf1", font=("Arial", 10), relief=tk.FLAT, width=22, command=self.clear_chat).pack(pady=5, padx=10)
        tk.Button(sidebar, text="📋 عرض المهام", bg="#202123", fg="#ececf1", font=("Arial", 10), relief=tk.FLAT, width=22, command=self.show_tasks).pack(pady=5, padx=10)
        tk.Button(sidebar, text="⚙️ الإعدادات والذاكرة", bg="#202123", fg="#ececf1", font=("Arial", 10), relief=tk.FLAT, width=22, command=self.open_settings).pack(pady=5, padx=10)

        main_frame = tk.Frame(root, bg="#202123")
        main_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        tk.Label(main_frame, text="🤖 محرك العمال والذكاء الاصطناعي نشط", fg="#19c37d", bg="#202123", font=("Arial", 11, "bold")).pack(pady=10)

        self.chat_area = scrolledtext.ScrolledText(main_frame, wrap=tk.WORD, bg="#343541", fg="#ececf1", font=("Arial", 11), bd=0)
        self.chat_area.pack(padx=20, pady=10, fill=tk.BOTH, expand=True)
        self.log_chat("[النظام]: أهلاً بك يا أحمد، تم تحديث النظام بكامل القدرات التنفيذية.")

        input_frame = tk.Frame(main_frame, bg="#202123")
        input_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=15)

        tk.Button(input_frame, text="🎙️ تحدث", command=self.start_listening_thread, bg="#19c37d", fg="white", font=("Arial", 11, "bold"), width=10, relief=tk.FLAT).pack(side=tk.LEFT, padx=5)

        self.msg_entry = tk.Entry(input_frame, bg="#40414f", fg="#ececf1", font=("Arial", 12), relief=tk.FLAT, insertbackground="white")
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, ipady=8)
        self.msg_entry.bind("<Return>", lambda event: self.send_text_message())

        tk.Button(input_frame, text="إرسال", command=self.send_text_message, bg="#007acc", fg="white", font=("Arial", 11, "bold"), width=10, relief=tk.FLAT).pack(side=tk.LEFT, padx=5)

        threading.Thread(target=run_local_server, daemon=True).start()
        self.load_initial_memory()
        threading.Thread(target=lambda: self.speak("أهلاً بك يا أحمد، أنا VP0، النظام جاهز للعمل."), daemon=True).start()

    def auto_save(self, sender, text):
        entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "sender": sender, "text": text}
        try:
            msgs = []
            if os.path.exists(self.memory_file):
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    msgs = json.load(f)
#             msgs.append(entry)
            with open(self.memory_file, "w", encoding="utf-8") as f:
                json.dump(msgs, f, ensure_ascii=False, indent=4)
        except Exception:
            pass

    def log_chat(self, message):
        self.chat_area.insert(tk.END, f"{message}\n\n")
        self.chat_area.see(tk.END)

    def load_initial_memory(self):
        try:
            if os.path.exists(self.memory_file):
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    msgs = json.load(f)
                    for m in msgs[-6:]:
                        self.chat_area.insert(tk.END, f"[{m.get('sender')}]: {m.get('text')}\n\n")
        except Exception:
            pass

    def clear_chat(self):
        self.chat_area.delete("1.0", tk.END)
        self.log_chat("[النظام]: تم بدء جلسة جديدة.")

    def show_tasks(self):
        task_file = "tasks.json"
        if os.path.exists(task_file):
            with open(task_file, "r", encoding="utf-8") as tf:
                tasks = json.load(tf)
                task_list_str = "\n".join([f"رقم {t['id']}: {t['task']}" for t in tasks])
#                 messagebox.showinfo("Smart Tasks", f"المهام النشطة:\n\n{task_list_str}")
        else:
#             messagebox.showinfo("Smart Tasks", "لا توجد مهام مسجلة.")

    def speak(self, t):
        if not t or "يويو" in t:
            return
        self.log_chat(f"VP0 🤖:\n{t}")
        self.auto_save("VP0", t)
        self.spk = True
        try:
            temp_dir = tempfile.gettempdir()
            fp = os.path.join(temp_dir, f"resp_{int(time.time())}.mp3")
#             asyncio.run(edge_tts.Communicate(t, "ar-SA-ZariyahNeural").save(fp))
#             play_mp3(fp)
            if os.path.exists(fp):
                os.remove(fp)
        except Exception:
            pass
        self.spk = False

    def send_text_message(self):
        text = self.msg_entry.get().strip()
        if not text:
            return
        self.msg_entry.delete(0, tk.END)
        self.log_chat(f"أنت 👤:\n{text}")
        self.auto_save("أحمد", text)
        self.send_to_server(text)

    def start_listening_thread(self):
        threading.Thread(target=self.listen_and_process, daemon=True).start()

    def listen_and_process(self):
        if self.spk:
            return
        self.log_chat("[🔴 جاري الاستماع الآن...]")
        samplerate = 16000
        duration = 6
        try:
            audio_data = sd.rec(int(duration * samplerate), samplerate=samplerate, channels=1, dtype='int16')
#             sd.wait()
            temp_dir = tempfile.gettempdir()
            wav_path = os.path.join(temp_dir, "stt_temp.wav")
            with wave.open(wav_path, 'wb') as wf:
#                 wf.setnchannels(1)
#                 wf.setsampwidth(2)
#                 wf.setframerate(samplerate)
#                 wf.writeframes(audio_data.tobytes())
            rec = sr.Recognizer()
            with sr.AudioFile(wav_path) as source:
                audio = rec.record(source)
                text = rec.recognize_google(audio, language="ar-SA")
                if text:
                    self.log_chat(f"أنت 👤:\n{text}")
                    self.auto_save("أحمد", text)
                    self.send_to_server(text)
            if os.path.exists(wav_path):
                os.remove(wav_path)
        except Exception as e:
            self.log_chat(f"[⚠️ خطأ: {e}]")

    def send_to_server(self, msg):
        try:
            res = requests.post('http://127.0.0.1:5000/ask', json={'message': msg}, timeout=30)
            if res.status_code == 200:
                reply_text = res.json().get('reply', 'تم التنفيذ.')
            else:
                reply_text = "مرحباً بك يا أحمد."
        except Exception:
            reply_text = "النظام يعمل."
        self.speak(reply_text)

    def open_settings(self):
        settings_win = tk.Toplevel(self.root)
#         settings_win.title("إعدادات")
#         settings_win.geometry("350x230")
        settings_win.configure(bg="#2d2d2d")
        tk.Label(settings_win, text="إدارة النظام والذاكرة", fg="#00ffcc", bg="#2d2d2d", font=("Arial", 12, "bold")).pack(pady=10)
        
        def clear_logs():
            for fn in ["salma_memory.json", "tasks.json"]:
                if os.path.exists(fn):
                    os.remove(fn)
#             messagebox.showinfo("تطهير", "تم إعادة الضبط بنجاح!")

        tk.Button(settings_win, text="تطهير السجلات", command=clear_logs, bg="#cc0000", fg="white", width=20).pack(pady=15)
        tk.Button(settings_win, text="إغلاق", command=settings_win.destroy, bg="#007acc", fg="white", width=20).pack(pady=5)

if __name__ == "__main__":
    root = tk.Tk()
    app = UltimateCEOApp(root)
    root.mainloop()
"""

with open("salma_master.py", "w", encoding="utf-8") as f:
#     f.write(code)
print("تمت كتابة الملف بنجاح!")
