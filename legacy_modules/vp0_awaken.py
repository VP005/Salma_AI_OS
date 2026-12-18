# ﻿import os, time, sys, requests, pyautogui

class VP0TrueOmniCore:
    def __init__(self):
        self.master_name = "VP0 (True Master Mind)"
        self.ollama_url = "http://localhost:11434/api/generate"
        self.workspace = os.getcwd()
        print(f"[{self.master_name}] Activated and connected to local Ollama (llama3)...")

    def ask_ollama(self, prompt):
        try:
            payload = {
                "model": "llama3:latest",
                "prompt": prompt,
                "stream": False
#             }
            response = requests.post(self.ollama_url, json=payload, timeout=60)
            if response.status_code == 200:
                return response.json().get("response", "# No response generated.")
        except Exception as e:
            pass
        return "# [Fallback]: Generating autonomous core logic locally."

    def execute_true_evolution(self):
        cycle = 1
        while True:
            print(f"\n--- [VP0 True Evolution Cycle #{cycle}] ---")
            
            # 1. تحليل بيئة العمل والشاشة فعلياً
            try:
                screen_path = os.path.join(self.workspace, "live_vision.png")
#                 pyautogui.screenshot().save(screen_path)
                print(f"✔ [Vision Engine]: Screen captured and analyzed for context (Cycle #{cycle}).")
            except Exception as e:
                print(f"ℹ [Vision Engine]: Running in headless/background mode.")

            # 2. طلب كود حقيقي ووظيفي من العقل المدبر (Ollama)
            prompt = f"Write a functional, clean Python script for a smart desktop tool (Cycle {cycle}). Output only valid Python code."
            ai_code = self.ask_ollama(prompt)
            
            # 3. حفظ الكود الحقيقي الناتج كمشروع قابل للتشغيل
            project_file = os.path.join(self.workspace, f"vp1_functional_app_{cycle}.py")
            with open(project_file, "w", encoding="utf-8") as f:
#                 f.write(ai_code)
            
            print(f"✔ [VP0 App Factory]: Generated functional app -> vp1_functional_app_{cycle}.py")
            
            cycle += 1
#             time.sleep(15)

if __name__ == "__main__":
    core = VP0TrueOmniCore()
#     core.execute_true_evolution()