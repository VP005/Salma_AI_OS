from pathlib import Path
from datetime import datetime
import shutil
import sys

p = Path(r"E:\Salma_AI_OS\vp0_master.py")
raw = p.read_text(encoding="utf-8-sig")

fixes = [
('for it in pself._as_dict(data).get("items", []):',
 'for it in self._as_dict(pdata).get("items", []):'),

('plat_algos = algo_self._as_dict(data).get("platforms", {}) if isinstance(algo_data, dict) else {}',
 'plat_algos = self._as_dict(algo_data).get("platforms", {})'),

('p_prof = profiles_self._as_dict(data).get(plat, {})',
 'p_prof = self._as_dict(profiles_data).get(plat, {})'),

('"profile_dir": profiles_self._as_dict(data).get(plat, {}).get("profile_dir", ""),',
 '"profile_dir": self._as_dict(profiles_data).get(plat, {}).get("profile_dir", ""),'),

('chosen_vid = plan_self._as_dict(data).get("selected_video")',
 'chosen_vid = self._as_dict(plan_data).get("selected_video")'),

('plat_prof = prof_self._as_dict(data).get("platforms", {}).get(platform, {})',
 'plat_prof = self._as_dict(prof_data).get("platforms", {}).get(platform, {})'),

('script_path = plan_self._as_dict(data).get("script_path")',
 'script_path = self._as_dict(plan_data).get("script_path")'),

('"cover_image": plan_self._as_dict(data).get("cover_image"),',
 '"cover_image": self._as_dict(plan_data).get("cover_image"),'),

('self.add_title_self._as_dict(entry).get()',
 'self.add_title_entry.get()'),

('self.add_note_self._as_dict(entry).get()',
 'self.add_note_entry.get()'),
]

for old, new in fixes:
    count = raw.count(old)
    if count != 1:
        print("STOP: النص غير موجود مرة واحدة:", old)
        sys.exit(2)

backup = p.parent / "_backups_patch" / (
    "repair_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
backup.mkdir(parents=True, exist_ok=True)
shutil.copy2(p, backup / p.name)

for old, new in fixes:
    raw = raw.replace(old, new, 1)

p.write_text(raw, encoding="utf-8-sig")
print("تم تطبيق الإصلاحات العشرة بنجاح.")
print("النسخة الاحتياطية:", backup)
