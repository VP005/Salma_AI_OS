import json, pathlib, re, time, urllib.request, webbrowser

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
EXPORTS = ROOT / "exports_2027"
REGISTRY = EXPORTS / "learned_tools.json"
PAGES_DIR = EXPORTS / "tool_pages"

def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return s or f"tool_{int(time.time())}"

def load_tools() -> list[dict]:
    EXPORTS.mkdir(parents=True, exist_ok=True)
    if not REGISTRY.exists():
        return []
    try:
        data = json.loads(REGISTRY.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, list) else []
    except Exception:
        return []

def save_tools(tools: list[dict]) -> None:
    EXPORTS.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(tools, ensure_ascii=False, indent=2), encoding="utf-8")

def fetch_page_specs(url: str) -> dict:
    title, desc = "", ""
    if not url:
        return {"title": "", "description": "", "reachable": False}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SalmaToolLearner/1.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            html = resp.read(65536).decode("utf-8", errors="ignore")
        m_title = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        if m_title:
            title = re.sub(r"\s+", " ", m_title.group(1)).strip()
        m_desc = re.search(
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
            html,
            re.I | re.S,
        )
        if m_desc:
            desc = re.sub(r"\s+", " ", m_desc.group(1)).strip()
        return {"title": title, "description": desc, "reachable": True}
    except Exception as exc:
        return {"title": "", "description": "", "reachable": False, "error": str(exc)}

def learn_and_build_tool_page(
    name: str,
    url: str = "",
    capability_title: str = "",
    what_you_can_do: str = "",
    specs: dict | None = None,
) -> dict:
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    fetched = fetch_page_specs(url) if url else {"title": "", "description": "", "reachable": False}
    tool_id = _slug(name)

    final_title = capability_title.strip() or fetched.get("title") or name.strip()
    final_desc = (
        what_you_can_do.strip()
        or fetched.get("description")
        or "أداة متعلَّمة داخل سلمى: راجع المواصفات وابدأ التوليد أو التعديل محلياً."
    )
    tool_entry = {
        "id": tool_id,
        "name": name.strip(),
        "url": url.strip(),
        "title": final_title,
        "what_you_can_do": final_desc,
        "specs": specs or {"mode": "local_workspace", "publish_policy": "manual_confirmation_required"},
        "fetched": fetched,
        "updated_at": int(time.time()),
    }

    tools = load_tools()
    tools = [t for t in tools if t.get("id") != tool_id]
    tools.insert(0, tool_entry)
    save_tools(tools)

    page_path = PAGES_DIR / f"{tool_id}.html"
    ref_link = (
        f'<a href="{tool_entry["url"]}" target="_blank" rel="noopener">فتح الرابط المرجعي للأداة</a>'
        if tool_entry["url"]
        else "<span>بدون رابط خارجي (محلي)</span>"
    )
    html = f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8"/>
<title>{tool_entry["name"]} — صفحة الأداة المتعلّمة</title>
<style>
  body{{font-family:system-ui,sans-serif;background:#070b14;color:#e2e8f0;margin:0;padding:28px}}
  .box{{max-width:920px;margin:auto;background:#0f172a;border:1px solid #1e293b;border-radius:14px;padding:24px}}
  .badge{{display:inline-block;background:#1d4ed8;color:#fff;padding:4px 10px;border-radius:999px;font-size:12px}}
  .desc{{background:#111827;border-right:4px solid #38bdf8;padding:14px;border-radius:8px;margin:16px 0;line-height:1.7}}
  textarea{{width:100%;height:130px;background:#070b14;color:#f8fafc;border:1px solid #334155;border-radius:10px;padding:12px;box-sizing:border-box}}
  button{{margin-top:10px;background:#16a34a;color:#fff;border:0;padding:10px 16px;border-radius:8px;cursor:pointer;font-weight:bold}}
  pre{{background:#070b14;padding:12px;border-radius:8px;overflow:auto;font-size:12px;color:#93c5fd}}
  a{{color:#38bdf8}}
</style>
</head>
<body>
  <div class="box">
    <span class="badge">أداة متعلّمة محفوظة</span>
    <h1>{tool_entry["name"]} — {tool_entry["title"]}</h1>
    <div class="desc"><strong>ماذا يمكنك فعله بهذه الأداة:</strong><br/>{tool_entry["what_you_can_do"]}</div>
    <p>{ref_link}</p>
    <h3>مساحة عمل داخل التطبيق</h3>
    <textarea id="prompt" placeholder="اكتب طلبك هنا لتجهيز حزمة عمل بنفس المواصفات..."></textarea>
    <button onclick="exportPack()">حفظ مسودة التنفيذ (JSON)</button>
    <pre id="out">{json.dumps(tool_entry["specs"], ensure_ascii=False, indent=2)}</pre>
  </div>
  <script>
    function exportPack() {{
      const payload = {{
        tool: {json.dumps(tool_entry["name"], ensure_ascii=False)},
        url: {json.dumps(tool_entry["url"], ensure_ascii=False)},
        prompt: document.getElementById("prompt").value,
        saved_at: new Date().toISOString()
      }};
      const blob = new Blob([JSON.stringify(payload, null, 2)], {{type: "application/json"}});
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "{tool_id}_pack.json";
      a.click();
      document.getElementById("out").textContent = JSON.stringify(payload, null, 2);
    }}
  </script>
</body>
</html>"""
    page_path.write_text(html, encoding="utf-8")
    tool_entry["page_html"] = str(page_path)
    return tool_entry

def open_learned_tools_hub(parent=None):
    import tkinter as tk
    from tkinter import messagebox

    win = tk.Toplevel(parent) if parent else tk.Tk()
    win.title("مركز الأدوات المتعلّمة (ثابت لا يختفي)")
    win.geometry("760x520")
    win.configure(bg="#090d16")

    name_var = tk.StringVar()
    url_var = tk.StringVar()
    title_var = tk.StringVar()
    desc_var = tk.StringVar()

    form = tk.Frame(win, bg="#0f172a", padx=12, pady=10)
    form.pack(fill="x", padx=12, pady=10)

    tk.Label(form, text="اسم الأداة:", bg="#0f172a", fg="#e2e8f0").grid(row=0, column=0, sticky="w")
    tk.Entry(form, textvariable=name_var, width=26).grid(row=0, column=1, padx=6, pady=4)
    tk.Label(form, text="الرابط المرجعي:", bg="#0f172a", fg="#e2e8f0").grid(row=0, column=2, sticky="w")
    tk.Entry(form, textvariable=url_var, width=36).grid(row=0, column=3, padx=6, pady=4)

    tk.Label(form, text="عنوان القدرة:", bg="#0f172a", fg="#e2e8f0").grid(row=1, column=0, sticky="w")
    tk.Entry(form, textvariable=title_var, width=26).grid(row=1, column=1, padx=6, pady=4)
    tk.Label(form, text="ماذا يمكنك فعله بها:", bg="#0f172a", fg="#e2e8f0").grid(row=1, column=2, sticky="w")
    tk.Entry(form, textvariable=desc_var, width=36).grid(row=1, column=3, padx=6, pady=4)

    listbox = tk.Listbox(win, bg="#0f172a", fg="#f8fafc", selectbackground="#2563eb", height=14, font=("Segoe UI", 10))
    listbox.pack(fill="both", expand=True, padx=12, pady=(0, 8))

    info = tk.Label(win, text="", bg="#090d16", fg="#38bdf8", anchor="w", justify="left")
    info.pack(fill="x", padx=12, pady=(0, 8))

    current_items = []

    def refresh():
        current_items.clear()
        listbox.delete(0, "end")
        for t in load_tools():
            current_items.append(t)
            listbox.insert("end", f"{t['name']} — {t['title']}")

    def add_tool():
        if not name_var.get().strip():
            messagebox.showwarning("تنبيه", "اكتب اسم الأداة أولاً.")
            return
        entry = learn_and_build_tool_page(
            name=name_var.get(),
            url=url_var.get(),
            capability_title=title_var.get(),
            what_you_can_do=desc_var.get(),
        )
        refresh()
        webbrowser.open(entry["page_html"])

    def open_selected(_=None):
        sel = listbox.curselection()
        if not sel:
            return
        t = current_items[sel[0]]
        info.config(text=f"ماذا يمكنك فعله: {t['what_you_can_do']}  |  الرابط: {t.get('url') or 'محلي'}")
        page = PAGES_DIR / f"{t['id']}.html"
        if not page.exists():
            t = learn_and_build_tool_page(t["name"], t.get("url", ""), t.get("title", ""), t.get("what_you_can_do", ""), t.get("specs"))
            page = pathlib.Path(t["page_html"])
        webbrowser.open(str(page))

    btns = tk.Frame(win, bg="#090d16")
    btns.pack(fill="x", padx=12, pady=(0, 12))
    tk.Button(btns, text="＋ تعلّم الأداة وأنشئ صفحتها", bg="#16a34a", fg="#fff", relief="flat", padx=12, pady=6, command=add_tool).pack(side="left", padx=(0, 8))
    tk.Button(btns, text="▶ فتح صفحة الأداة المحددة", bg="#2563eb", fg="#fff", relief="flat", padx=12, pady=6, command=open_selected).pack(side="left")

    listbox.bind("<Double-Button-1>", open_selected)
    refresh()
    if not parent:
        win.mainloop()

if __name__ == "__main__":
    open_learned_tools_hub()
