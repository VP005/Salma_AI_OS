import os

def clean_python_files():
    workspace = os.getcwd()
    fixed_count = 0
    total_checked = 0
    
    for root, dirs, files in os.walk(workspace):
        for file in files:
            if file.endswith(".py") and file != "vp0_master_control_center.py" and file != "vp0_code_cleaner.py":
                filepath = os.path.join(root, file)
                total_checked += 1
                try:
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                        lines = f.readlines()
                    
                    new_lines = []
                    modified = False
                    for line in lines:
                        stripped = line.strip()
                        # إذا كان السطر عبارة عن نص عادي بدون تعليق أو علامات كود صحيحة
                        if stripped.startswith("*") or stripped.startswith("-") or (not any(stripped.startswith(k) for k in ["import", "def", "class", "if", "for", "while", "return", "print", "try", "except", "with", "from", "#", "\"", "'", "os", "sys", "tk", "root", "app", "self", "pass", "="]) and len(stripped) > 0 and not stripped.endswith(":") and "=" not in stripped):
                            if not stripped.startswith("#"):
                                new_lines.append(f"# {line}")
                                modified = True
                                continue
                        new_lines.append(line)
                    
                    if modified:
                        with open(filepath, "w", encoding="utf-8") as f:
                            f.writelines(new_lines)
                        fixed_count += 1
                except Exception as e:
                    pass
                    
    print(f"✔ تم فحص {total_checked} ملف، وإصلاح وتطهير {fixed_count} ملف بنجاح تام!")

if __name__ == "__main__":
    clean_python_files()