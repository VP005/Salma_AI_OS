import os, sys, time, threading, subprocess
import tkinter as tk
from tkinter import scrolledtext, simpledialog

class VP0OmniMasterDashboard:
    def __init__(self, root):
        self.root = root
        self.root.title("VP0 - Ultimate Universal AI Master Control Center")
        self.root.geometry("900x650")
        self.root.configure(bg="#0f172a")

        title_label = tk.Label(root, text="VP0 & VP1: The Ultimate Unified AI Ecosystem", font=("Arial", 16, "bold"), fg="#38bdf8", bg="#0f172a")
        title_label.pack(pady=15)

        control_frame = tk.Frame(root, bg="#1e293b", bd=2, relief="groove")
        control_frame.pack(fill="x", padx=20, pady=10)

        btn_style = {"font": ("Arial", 11, "bold"), "bg": "#334155", "fg": "white", "activebackground": "#475569", "activeforeground": "white", "padx": 10, "pady": 5}

        self.btn_run_apex = tk.Button(control_frame, text="⚡ تشغيل محرك التطوير المضاعف", command=self.trigger_apex, **btn_style)
        self.btn_run_apex.pack(side="left", padx=10, pady=10)

        self.btn_compile = tk.Button(control_frame, text="📦 فتح مجلد الملفات التنفيذية (.exe)", command=self.open_binaries, **btn_style)
        self.btn_compile.pack(side="left", padx=10, pady=10)

        self.btn_clear = tk.Button(control_frame, text="🧹 مسح السجل", command=self.clear_logs, **btn_style)
        self.btn_clear.pack(side="right", padx=10, pady=10)

        console_frame = tk.Frame(root, bg="#0f172a")
        console_frame.pack(fill="both", expand=True, padx=20, pady=10)

        console_label = tk.Label(console_frame, text="سجلات النظام الموحد وعمليات العقل المدبر:", font=("Arial", 11), fg="#94a3b8", bg="#0f172a", anchor="w")
        console_label.pack(fill="x", pady=5)

        self.log_area = scrolledtext.ScrolledText(console_frame, wrap=tk.WORD, font=("Consolas", 10), bg="#020617", fg="#22c55e", insertbackground="white")
        self.log_area.pack(fill="both", expand=True)

        self.log("✔ [System Ready]: VP0 Master Dashboard initialized successfully.")
        self.log("ℹ [Info]: All AI capabilities are integrated and active in the background workspace.")

    def log(self, message):
        self.log_area.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] {message}\n")
        self.log_area.see(tk.END)

    def trigger_apex(self):
        self.log("🚀 [Command]: Launching background engine...")
        threading.Thread(target=self.run_background_script, daemon=True).start()

    def run_background_script(self):
        try:
            process = subprocess.Popen([sys.executable, "vp0_imperial_apex_system.py"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                self.log(line.strip())
        except Exception as e:
            self.log(f"❌ [Error]: {e}")

    def open_binaries(self):
        bin_path = os.path.join(os.getcwd(), "apex_binaries")
        os.makedirs(bin_path, exist_ok=True)
        os.startfile(bin_path)
        self.log(f"📁 [Explorer]: Opened binary executables folder -> {bin_path}")

    def clear_logs(self):
        self.log_area.delete("1.0", tk.END)
        self.log("🧹 [Clean]: Log console cleared.")

if __name__ == "__main__":
    root = tk.Tk()
    app = VP0OmniMasterDashboard(root)
    root.mainloop()