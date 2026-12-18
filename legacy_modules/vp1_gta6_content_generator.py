import os, time, json, requests

class GTA6ContentEngine:
    def __init__(self):
        self.workspace = os.getcwd()
        self.output_dir = os.path.join(self.workspace, "gta6_generated_content")
        os.makedirs(self.output_dir, exist_ok=True)
        self.ollama_url = "http://localhost:11434/api/generate"
        print("✔ [GTA 6 Content Engine]: Initialized successfully under VP0 Master Control.")

    def generate_content_package(self):
        prompt = (
            "Create a viral content package for GTA 6. "
            "Provide: 1. A catchy Title for a long YouTube video. "
            "2. A short script description for a TikTok / YouTube Short. "
            "3. Relevant hashtags and tags. "
            "Return the output in clean JSON format with keys: 'youtube_title', 'short_script', 'tags'."
        )
        
        try:
            payload = {
                "model": "llama3:latest",
                "prompt": prompt,
                "stream": False
            }
            res = requests.post(self.ollama_url, json=payload, timeout=90)
            if res.status_code == 200:
                response_text = res.json().get("response", "{}")
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                filepath = os.path.join(self.output_dir, f"gta6_package_{timestamp}.json")
                
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(response_text)
                
                print(f"✔ [Content Generated]: Successfully created GTA 6 content package -> {filepath}")
                return response_text
        except Exception as e:
            print(f"ℹ [Engine Notice]: {e}")
        return None

if __name__ == "__main__":
    engine = GTA6ContentEngine()
    print("🚀 [Executing]: Generating first automated GTA 6 viral content batch...")
    engine.generate_content_package()