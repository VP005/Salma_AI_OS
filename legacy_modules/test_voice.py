import pyttsx3

def speak(text):
    try:
        engine = pyttsx3.init()
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        print(f"Voice Error: {e}")

if __name__ == "__main__":
    print("جاري اختبار الصوت...")
    speak("أهلاً بك يا أحمد، نظام في بي زيرو يعمل بكامل طاقته الصوتية.")
    print("تم اختبار الصوت بنجاح!")