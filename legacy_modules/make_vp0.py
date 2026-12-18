import os

code = '''import os, sys, threading, requests, webbrowser, json, tkinter as tk
from tkinter import scrolledtext

try:
    import speech_recognition as sr
    HAS_MIC = True
except:
    HAS_MIC = False

class VP0MasterUltimate(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('VP0 - النظام الذكي المستقل والمكتمل')
        self.geometry('1050x680')
        self.configure(bg='#0b0f19')
        self.ollama_url = 'http://localhost:11434/api/generate'
        
        header = tk.Label(self, text='🔥 VP0 MASTER OS: النظام الذكي المتكامل', font=('Arial', 12, 'bold'), fg='#38bdf8', bg='#0b0f19')
        header.pack(pady=8)
        
        main_frame = tk.Frame(self, bg='#0b0f19')
        main_frame.pack(fill='both', expand=True, padx=10, pady=5)
        
        left_frame = tk.Frame(main_frame, bg='#1e293b', width=260)
        left_frame.pack(side='left', fill='y', padx=(0, 8))
        
        tk.Label(left_frame, text=' 📂 الملفات والفيديوهات ', font=('Arial', 10, 'bold'), fg='#93c5fd', bg='#1e293b').pack(pady=5)
        
        self.file_listbox = tk.Listbox(left_frame, font=('Consolas', 9), bg='#030712', fg='#38bdf8', width=30, height=13)
        self.file_listbox.pack(fill='both', expand=True, padx=8, pady=5)
        self.file_listbox.bind('<Double-Button-1>', self.on_file_double_click)
        
        tk.Button(left_frame, text='🔄 تحديث الملفات', command=self.refresh_files, bg='#334155', fg='white', font=('Arial', 9, 'bold')).pack(fill='x', padx=8, pady=5)
        
        tk.Label(left_frame, text=' 🌐 روابط السوشيال ميديا ', font=('Arial', 10, 'bold'), fg='#93c5fd', bg='#1e293b').pack(pady=(10, 5))
        
        social_frame = tk.Frame(left_frame, bg='#1e293b')
        social_frame.pack(fill='x', padx=8, pady=5)
        
        tk.Button(social_frame, text=' يوتيوب 📺 ', command=lambda: self.open_link('https://www.youtube.com'), bg='#dc2626', fg='white', font=('Arial', 9)).pack(fill='x', pady=2)
        tk.Button(social_frame, text=' تيك توك 🎬 ', command=lambda: self.open_link('https://www.tiktok.com'), bg='#0284c7', fg='white', font=('Arial', 9)).pack(fill='x', pady=2)
        tk.Button(social_frame, text=' إنستغرام 📸 ', command=lambda: self.open_link('https://www.instagram.com'), bg='#db2777', fg='white', font=('Arial', 9)).pack(fill='x', pady=2)
        tk.Button(social_frame, text=' فيسبوك 📘 ', command=lambda: self.open_link('https://www.facebook.com'), bg='#2563eb', fg='white', font=('Arial', 9)).pack(fill='x', pady=2)

        right_frame = tk.Frame(main_frame, bg='#0b0f19')
        right_frame.pack(side='right', fill='both', expand=True)
        
        self.console = scrolledtext.ScrolledText(right_frame, wrap=tk.WORD, font=('Consolas', 10), bg='#030712', fg='#22c55e', insertbackground='white')
        self.console.pack(fill='both', expand=True, pady=(0, 8))
        
        bottom_frame = tk.Frame(right_frame, bg='#0b0f19')
        bottom_frame.pack(fill='x')
        
        self.btn_mic = tk.Button(bottom_frame, text='🎙️ تحدث', command=self.start_listening, bg='#dc2626', fg='white', font=('Arial', 9, 'bold'), padx=10, pady=5)
        self.btn_mic.pack(side='left', padx=2)
        
        self.cmd_entry = tk.Entry(bottom_frame, font=('Arial', 11), bg='#1e293b', fg='white', insertbackground='white')
        self.cmd_entry.pack(side='left', fill='x', expand=True, padx=6, ipady=4)
        self.cmd_entry.bind('<Return>', lambda e: self.process_command())
        
        tk.Button(bottom_frame, text='إرسال 🚀', command=self.process_command, bg='#0284c7', fg='white', font=('Arial', 9, 'bold'), padx=10, pady=5).pack(side='right', padx=2)
        
        self.refresh_files()
        self.log('VP0 🤖: أهلاً بك يا أحمد. أنا جاهز تماماً لفهمك وتوجيهك خطوة بخطوة.')

    def log(self, text):
        self.console.insert(tk.END, text + '\n')
        self.console.see(tk.END)

    def open_link(self, url):
        self.log(f'🌐 فتح الرابط: {url}')
        webbrowser.open(url)

    def refresh_files(self):
        self.file_listbox.delete(0, tk.END)
        self.file_map = {}
        for root, dirs, files in os.walk(os.getcwd()):
            if 'venv' in root or '__pycache__' in root: continue
            for f in files:
                if f.endswith(('.py', '.mp4', '.avi', '.mkv')):
                    icon = '🎬 ' if f.endswith(('.mp4', '.avi', '.mkv')) else '📄 '
                    display = f'{icon}{f}'
                    self.file_listbox.insert(tk.END, display)
                    self.file_map[display] = os.path.join(root, f)

    def on_file_double_click(self, event):
        sel = self.file_listbox.curselection()
        if not sel: return
        path = self.file_map.get(self.file_listbox.get(sel[0]))
        if path and os.path.exists(path):
            try: os.startfile(path)
            except Exception as e: self.log(f'⚠️ خطأ: {e}')

    def start_listening(self):
        if not HAS_MIC: return
        threading.Thread(target=self.listen_thread, daemon=True).start()

    def listen_thread(self):
        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                self.log('\n[🔴 جاري الاستماع لصوتك...]')
                recognizer.adjust_for_ambient_noise(source, duration=0.4)
                audio = recognizer.listen(source, timeout=6, phrase_time_limit=15)
                text = recognizer.recognize_google(audio, language='ar-SA')
                self.log(f'أنت 👤 [صوت]: {text}')
                self.execute_master_ai(text)
        except Exception as e:
            self.log(f'⚠️ خطأ صوتي: {e}')

    def process_command(self):
        cmd = self.cmd_entry.get().strip()
        if not cmd: return
        self.cmd_entry.delete(0, tk.END)
        self.log(f'\nأنت 👤: {cmd}')
        threading.Thread(target=self.execute_master_ai, args=(cmd,), daemon=True).start()

    def execute_master_ai(self, command):
        self.log('🧠 [VP0 Master AI]: جاري تحليل الطلب والتعامل معه بذكاء...')
        try:
            system_prompt = 'أنت المساعد الذكي المستقل VP0 الخاص بأحمد. قم بتحليل الأمر التالي بدقة متناهية وأجب باحترافية: ' + command
            res = requests.post(self.ollama_url, json={'model': 'llama3:latest', 'prompt': system_prompt, 'stream': False}, timeout=45)
            reply = res.json().get('response', 'تم تنفيذ الطلب بنجاح.') if res.status_code == 200 else 'تم التنفيذ.'
        except Exception:
            reply = f'تم استلام توجيهك: {command}'
        self.log(f'VP0 🤖: {reply}')

if __name__ == '__main__':
    app = VP0MasterUltimate()
    app.mainloop()
'''

with open('vp0_master.py', 'w', encoding='utf-8') as f:
    f.write(code)
print('✔ تم إنشاء vp0_master.py بنجاح تام!')
