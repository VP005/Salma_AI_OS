import http.server, json, mimetypes, os, socketserver, threading, urllib.parse, webbrowser

BASE_DIR = r"E:\Salma_AI_OS"
READY_DIR = os.path.join(BASE_DIR, "videos", "ready_shorts")
DEFAULT_PORT = 5173
_SERVER_THREAD = None

class _ReusableTCP(socketserver.TCPServer):
    allow_reuse_address = True


def _safe_resolve_under(base_dir, rel_or_name):
    base_real = os.path.realpath(base_dir)
    clean = str(rel_or_name or "").lstrip("/\\")
    cand_real = os.path.realpath(os.path.join(base_real, clean))
    if os.path.commonpath([base_real, cand_real]) == base_real:
        return cand_real
    return None

def read_text_file(path):
    if not os.path.isfile(path):
        return ""
    for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as fh:
                return fh.read()
        except Exception:
            continue
    return ""

def collect_studio_payload():
    plan, playbook, clips = {}, {}, []
    for fname, key in (("publish_plan.json", "plan"), ("pro_creator_playbook.json", "playbook")):
        raw = read_text_file(os.path.join(BASE_DIR, fname))
        if raw:
            try:
                parsed = json.loads(raw)
                if key == "plan":
                    plan = parsed
                else:
                    playbook = parsed
            except Exception:
                pass

    if os.path.isdir(READY_DIR):
        for name in sorted(
            os.listdir(READY_DIR),
            key=lambda x: os.path.getmtime(os.path.join(READY_DIR, x)),
            reverse=True,
        ):
            if name.lower().endswith(".mp4"):
                full = os.path.join(READY_DIR, name)
                clips.append({
                    "name": name,
                    "sizeMb": round(os.path.getsize(full) / (1024 * 1024), 2),
                    "url": "/media/" + urllib.parse.quote(name),
                })

    return {
        "plan": plan,
        "playbook": playbook,
        "clips": clips,
        "playbook_txt": read_text_file(os.path.join(BASE_DIR, "pro_creator_playbook.txt")),
        "kit_txt": read_text_file(os.path.join(BASE_DIR, "gta6_publish_kit.txt")),
    }
class _StudioHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/studio-data"):
            body = json.dumps(collect_studio_payload(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path.startswith("/media/"):
            fname = os.path.basename(urllib.parse.unquote(parsed.path[len("/media/"):]))
            fpath = os.path.join(READY_DIR, fname)
            if os.path.isfile(fpath):
                ctype, _ = mimetypes.guess_type(fpath)
                size = os.path.getsize(fpath)
                self.send_response(200)
                self.send_header("Content-Type", ctype or "video/mp4")
                self.send_header("Content-Length", str(size))
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                with open(fpath, "rb") as fh:
                    while True:
                        chunk = fh.read(262144)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                return
            self.send_response(404)
            self.end_headers()
            return

        page_path = os.path.join(BASE_DIR, "web_studio", "page.html")
        html = read_text_file(page_path) or "<h1>Salma AI OS Studio</h1>"
        raw_html = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw_html)))
        self.end_headers()
        self.wfile.write(raw_html)

    def log_message(self, *args):
        pass

def launch_unified_studio(port=DEFAULT_PORT, open_browser=True):
    global _SERVER_THREAD
    httpd = _ReusableTCP(("127.0.0.1", port), _StudioHandler)
    url = f"http://127.0.0.1:{port}"
    if open_browser:
        webbrowser.open(url)
    _SERVER_THREAD = threading.Thread(target=httpd.serve_forever, daemon=True)
    _SERVER_THREAD.start()
    return url, httpd
