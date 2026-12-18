# ﻿import sys, os, time, threading, wave, json, requests
import sounddevice as sd
import speech_recognition as sr
import edge_tts
import asyncio
import ctypes

winmm = ctypes.windll.winmm

def play_mp3(fp):
    al = f"s_{int(time.time()*1000)}"
#     winmm.mciSendStringW(f'open "{fp}" type mpegvideo alias {al}', None, 0, None)
#     winmm.mciSendStringW(f'play {al} wait', None, 0, None)
#     winmm.mciSendStringW(f'close {al}', None, 0, None)

class SalmaSingleWindow:
    def __init__(self):
        self.spk = False
        self.memory_file = "salma_memory.json"
        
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

    def speak(self, t):
        if not t or "يويو" in t:
            return
        print(f"\n[سلمى 🤖]: {t}")
        print("-" * 50)
        self.auto_save("سلمى", t)
        self.spk = True
        try:
            fp = f"resp_{int(time.time())}.mp3"
#             asyncio.run(edge_tts.Communicate(t, "ar-SA-ZariyahNeural").save(fp))
#             play_mp3(fp)
            if os.path.exists(fp):
                os.remove(fp)
        except Exception as e:
            print(f"[خطأ في الصوت]: {e}")
        self.spk = False

    def ask(self, msg):
        self.auto_save("أنت", msg)
        try:
            res = requests.post("http://localhost:5000/ask", json={"message": msg}, timeout=30)
            if res.status_code == 200:
                reply_text = res.json().get("reply", "أهلاً بك، تم تنفيذ طلبك.")
            else:
                reply_text = "عذراً، لم أستطع الوصول للخادم المركزي."
        except Exception:
            reply_text = "تعذر الاتصال بالمحرك المركزي على المنفذ 5000."
        self.speak(reply_text)

    def run(self):
        print("=" * 60)
        print("      نظام سلمى الموحد - نافذة العمل المركزية (الضغط للتحدث)")
        print("=" * 60)
        self.speak("أهلاً بك يا أحمد، أنا جاهزة في نافذتك المركزية. اضغط إنتر وقتما تشاء لأسمعك.")
        
        samplerate = 16000
        duration = 6
        
        while True:
            if self.spk:
#                 time.sleep(0.5)
#                 continue
                
            print("\n" + "="*60)
            try:
#                 input("🎙️ اضغط [Enter] في هذه النافذة ثم ابدأ بالكلام لسلمى...")
            except EOFError:
#                 break
                
            if self.spk:
#                 continue
                
            print("[🔴 جاري الاستماع الآن... تحدث بوضوح]")
            try:
                audio_data = sd.rec(int(duration * samplerate), samplerate=samplerate, channels=1, dtype='int16')
#                 sd.wait()
                
                wav_path = "stt.wav"
                with wave.open(wav_path, 'wb') as wf:
#                     wf.setnchannels(1)
#                     wf.setsampwidth(2)
#                     wf.setframerate(samplerate)
#                     wf.writeframes(audio_data.tobytes())
                
                rec = sr.Recognizer()
                with sr.AudioFile(wav_path) as source:
                    audio = rec.record(source)
                    text = rec.recognize_google(audio, language="ar-SA")
                    if text:
                        print(f"[أنت 👤]: {text}")
                        self.ask(text)
                    else:
                        print("[⚠️ لم أسمع بوضوح، حاول مرة أخرى.]")
            except Exception as e:
                print(f"[⚠️ خطأ في التسجيل أو التعرف على الصوت: {e}]")

if __name__ == "__main__":
    app = SalmaSingleWindow()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n[إيقاف النظام المركزى].")
