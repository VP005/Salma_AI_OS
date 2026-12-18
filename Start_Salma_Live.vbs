Set WshShell = CreateObject("WScript.Shell")
' 1. تشغيل المحرك المركزي في الخلفية على المنفذ 5000
WshShell.Run "cmd /c cd /d E:\CEO_AI_ULTIMATE && python app.py", 0, False

' 2. انتظار ثانيتين لضمان استقرار الخادم
WScript.Sleep 2000

' 3. تشغيل واجهة سلمى الحية وفتح الشاشة الموحدة
WshShell.Run "cmd /c cd /d C:\Users\zeghina ahmed\Salma_AI_OS && python salma_live.py", 0, False
