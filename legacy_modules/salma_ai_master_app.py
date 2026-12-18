import os, sys, threading, subprocess, requests
import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox

class SalmaAIMasterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Salma AI Master - The Ultimate Unified AI Ecosystem")
        self.root.geometry("1100x750")
        self.root.configure(bg="#0f172a")
        self.ollama_url = "http://localhost:11434/api/generate"
        
        # العنوان الرئيسي
        title = tk.Label(root, text="Salma AI Master OS - Ultimate Unified Intelligence", font=("Arial", 16, "bold"), fg="#38bdf8", bg="#0f172a")
        title.pack(pady=10)
        
        # التبويبات (Notebook)
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=15, pady=10)
        
        # تبويب الدردشة والمحادثة الذكية
        self.tab_chat = tk.Frame(self.notebook, bg="#1e293b")
        self.notebook.add(self.tab_chat, text="💬 الدردشة والمساعد الذكي")
        self.setup_chat_tab()
        
        # تبويب الأدوات والمختبر السيبراني
        self.tab_tools = tk.Frame(self.notebook, bg="#1e293b")
        self.notebook.add(self.tab_tools, text="⚡ مختبر الأتمتة والمشاريع")
        self.setup_tools_tab()
        
    def setup_chat_tab(self):
        # شاشة المحادثة
        self.chat_console = scrolledtext.ScrolledText(self.tab_chat, wrap=tk.WORD, font=("Consolas", 11), bg="#020617", fg="#38bdf8", insertbackground="white")
        self.chat_console.pack(fill="both", expand=True, padx=10, pady=10)
        self.chat_console.insert(tk.END, "[Salma AI System] جاهز تماماً. اكتب أي سؤال أو مهمة في الأسفل واضغط إرسال.\n\n")
        
        # إطار الإدخال
        input_frame = tk.Frame(self.tab_chat, bg="#1e293b")
        input_frame.pack(fill="x", padx=10, pady=10)
        
        self.chat_input = tk.Entry(input_frame, font=("Arial", 12), bg="#0f172a", fg="white", insertbackground="white")
        self.chat_input.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.chat_input.bind("<Return>", lambda event: self.send_chat())
        
        send_btn = tk.Button(input_frame, text="إرسال", command=self.send_chat, bg="#0284c7", fg="white", font=("Arial", 11, "bold"), padx=15)
        send_btn.pack(side="right")
        
    def send_chat(self):
        prompt = self.chat_input.get().strip()
        if not prompt:
            return
        self.chat_console.insert(tk.END, f"أنت: {prompt}\n")
        self.chat_input.delete(0, tk.END)
        self.chat_console.see(tk.END)
        
        threading.Thread(target=self._query_ollama, args=(prompt,), daemon=True).start()
        
    def _query_ollama(self, prompt):
        try:
            payload = {
                "model": "llama3:latest",
                "prompt": prompt,
                "stream": False
            }
            res = requests.post(self.ollama_url, json=payload, timeout=90)
            if res.status_code == 200:
                reply = res.json().get("response", "لا توجد استجابة.")
                self.chat_console.insert(tk.END, f"Salma AI: {reply}\n\n")
            else:
                self.chat_console.insert(tk.END, f"خطأ في الاتصال: رمز الاستجابة {res.status_code}\n\n")
        except Exception as e:
            self.chat_console.insert(tk.END, f"تعذر الاتصال بـ Ollama المحلي: {e}\n\n")
        self.chat_console.see(tk.END)
        
    def setup_tools_tab(self):
        lbl = tk.Label(self.tab_tools, text="إدارة مشاريع الإمبراطورية السيبرانية", font=("Arial", 12, "bold"), fg="#e2e8f0", bg="#1e293b")
        lbl.pack(pady=10)
        
        btn_frame = tk.Frame(self.tab_tools, bg="#1e293b")
        btn_frame.pack(pady=10)
        
        b1 = tk.Button(btn_frame, text="🚀 تشغيل نظام التطوير الخلفي", command=self.run_background_loop, bg="#16a34a", fg="white", font=("Arial", 11, "bold"), padx=10, pady=5)
        b1.pack(side="left", padx=10)
        
        b2 = tk.Button(btn_frame, text="📁 فتح مجلد العمل الحالي", command=lambda: os.startfile(os.getcwd()), bg="#334155", fg="white", font=("Arial", 11, "bold"), padx=10, pady=5)
        b2.pack(side="left", padx=10)
        
        self.tools_log = scrolledtext.ScrolledText(self.tab_tools, wrap=tk.WORD, font=("Consolas", 10), bg="#020617", fg="#22c55e", insertbackground="white")
        self.tools_log.pack(fill="both", expand=True, padx=10, pady=10)
        self.tools_log.insert(tk.END, "[Tools Hub] نظام إدارة العمليات جاهز.\n")
        
    def run_background_loop(self):
        self.tools_log.insert(tk.END, "⚡ جاري تشغيل سكريبت التطوير الإمبراطوري الخلفي...\n")
        self.tools_log.see(tk.END)
        threading.Thread(target=self._execute_apex, daemon=True).start()

    def _execute_apex(self):
        try:
            script_path = os.path.join(os.getcwd(), "vp0_imperial_apex_system.py")
            if os.path.exists(script_path):
                process = subprocess.Popen([sys.executable, script_path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                for line in process.stdout:
                    self.tools_log.insert(tk.END, line.strip() + "\n")
                    self.tools_log.see(tk.END)
            else:
                self.tools_log.insert(tk.END, "⚠️ ملف النظام الخلفي غير موجود.\n")
        except Exception as e:
            self.tools_log.insert(tk.END, f"❌ خطأ: {e}\n")

if __name__ == "__main__":
    root = tk.Tk()
    app = SalmaAIMasterApp(root)
    root.mainloop()