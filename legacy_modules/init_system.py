# ﻿import os, sys, json, time

print("جاري تهيئة نظام VP0 التنفيذي...")
tasks_path = "tasks.json"
if not os.path.exists(tasks_path):
    with open(tasks_path, "w", encoding="utf-8") as f:
        json.dump([{"id": 1, "task": "مهمة تجريبية أولية", "time": time.strftime("%Y-%m-%d %H:%M:%S"), "status": "نشطة"}], f, ensure_ascii=False, indent=4)

print("النظام جاهز تماماً للاستخدام!")
