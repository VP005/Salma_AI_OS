@echo off
chcp 65001 > nul
echo ========================================
echo   جاري إطلاق نظام سلمى الموحد بالكامل...
echo ========================================
start /min cmd /c "cd /d E:\CEO_AI_ULTIMATE && python app.py"
timeout /t 2 /nobreak > nul
cd /d C:\Users\zeghina ahmed\Salma_AI_OS
python salma_live.py
pause
