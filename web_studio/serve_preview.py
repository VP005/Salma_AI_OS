import http.server, json, mimetypes, os, socketserver, urllib.parse, webbrowser

PORT = 5173
BASE = r"E:\Salma_AI_OS"
READY_DIR = os.path.join(BASE, "videos", "ready_shorts")

class ReusableServer(socketserver.TCPServer):
    allow_reuse_address = True

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/studio-data"):
            plan, playbook, clips = {}, {}, []
            for p, target in [
                (os.path.join(BASE, "publish_plan.json"), "plan"),
                (os.path.join(BASE, "pro_creator_playbook.json"), "playbook"),
            ]:
                if os.path.isfile(p):
                    try:
                        data = json.load(open(p, "r", encoding="utf-8"))
                        if target == "plan":
                            plan = data
                        else:
                            playbook = data
                    except Exception:
                        pass
            if os.path.isdir(READY_DIR):
                for f in sorted(
                    os.listdir(READY_DIR),
                    key=lambda x: os.path.getmtime(os.path.join(READY_DIR, x)),
                    reverse=True,
                ):
                    if f.lower().endswith(".mp4"):
                        fp = os.path.join(READY_DIR, f)
                        clips.append({
                            "name": f,
                            "sizeMb": round(os.path.getsize(fp) / (1024 * 1024), 2),
                            "url": "/media/" + urllib.parse.quote(f),
                        })
            body = json.dumps({"plan": plan, "playbook": playbook, "clips": clips}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path.startswith("/media/"):
            fname = urllib.parse.unquote(parsed.path[len("/media/"):])
            safe_name = os.path.basename(fname)
            fpath = os.path.join(READY_DIR, safe_name)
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

        html = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Salma GTA 6 Studio</title>
        <script src="https://cdn.jsdelivr.net/npm/lenis@1.1.14/dist/lenis.min.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/ScrollTrigger.min.js"></script>
        <style>
          *{box-sizing:border-box}
          body{margin:0;font-family:Segoe UI,sans-serif;background:#07090f;color:#f3f6ff;padding:36px 20px 80px;overflow-x:clip}
          .wrap{max-width:1060px;margin:0 auto}
          .badge{display:inline-block;padding:6px 14px;border-radius:999px;background:rgba(255,190,46,.14);border:1px solid rgba(255,190,46,.35);color:#ffbe2e;font-size:12px;font-weight:700;letter-spacing:.06em}
          h1{font-size:clamp(2rem,4.5vw,3.3rem);margin:14px 0 8px;line-height:1.08}
          .sub{color:#9aa6c7;margin:0 0 22px}
          .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px;margin-top:20px}
          .card{background:rgba(16,20,34,.85);border:1px solid rgba(255,255,255,.12);border-radius:16px;padding:20px}
          textarea{width:100%;background:#06080e;color:#f3f6ff;border:1px solid rgba(255,255,255,.12);border-radius:10px;padding:12px;font-family:inherit;line-height:1.5}
          button{margin-top:12px;background:#ffbe2e;color:#090c14;border:0;border-radius:10px;padding:10px 16px;font-weight:700;cursor:pointer}
          .wins{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px}
          .chip{padding:7px 13px;border-radius:999px;background:rgba(34,211,238,.12);border:1px solid rgba(34,211,238,.32);font-size:.86rem;font-weight:600}
          video{width:100%;max-height:420px;border-radius:12px;background:#000;margin-top:10px}
          .clip{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:10px 12px;border-radius:10px;background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.08);margin-bottom:8px;cursor:pointer}
          .clip:hover{border-color:rgba(255,190,46,.45)}
        </style></head><body><div class="wrap">
        <span class="badge">GSAP + LENIS + REACT BITS STYLE • SALMA AI OS</span>
        <h1>GTA 6 Pro Creator Studio</h1>
        <p class="sub">Synchronise avec publish_plan.json et pro_creator_playbook.json — cliquez sur un clip pour le lire.</p>
        <div class="grid">
          <div class="card g-anim"><h3>Description FR</h3><textarea id="desc" rows="5" readonly></textarea><button id="copyBtn" onclick="copyDesc()">Copier la description FR</button></div>
          <div class="card g-anim"><h3>Fenetres de publication</h3><div id="wins" class="wins"></div><p id="activeLabel" style="color:#22d3ee;font-size:.85rem;margin-top:14px"></p><video id="player" controls preload="metadata"></video></div>
          <div class="card g-anim" style="grid-column:1/-1"><h3>Clips prets (videos\\ready_shorts)</h3><div id="clips"></div></div>
        </div></div>
        <script>
          if (window.Lenis) {
            const lenis = new Lenis({ duration: 1.1 });
            function raf(time){ lenis.raf(time); requestAnimationFrame(raf); }
            requestAnimationFrame(raf);
          }
          if (window.gsap) {
            gsap.from(".g-anim", { y: 20, opacity: 0, duration: 0.65, stagger: 0.1, ease: "power2.out", clearProps: "transform" });
          }
          function copyDesc(){
            const t=document.getElementById('desc'); t.select();
            navigator.clipboard?.writeText(t.value);
            const b=document.getElementById('copyBtn'); b.textContent='Description FR copiee !';
            setTimeout(()=>b.textContent='Copier la description FR', 2000);
          }
          function selectClip(url, name){
            const v=document.getElementById('player');
            v.src=url; v.play().catch(()=>{});
            document.getElementById('activeLabel').textContent='Lecture : '+name;
          }
          fetch('/api/studio-data').then(r=>r.json()).then(d=>{
            const item=(d.plan&&d.plan.items&&d.plan.items[0])||{};
            document.getElementById('desc').value=(d.playbook&&d.playbook.ready_fr_description)||(item.tiktok&&item.tiktok.description)||'';
            const wins=(d.playbook&&d.playbook.best_posting_windows)||['12:00 - 13:30','18:00 - 20:30','21:30 - 23:30'];
            document.getElementById('wins').innerHTML=wins.map(w=>'<span class="chip">'+w+'</span>').join('');
            const clips=d.clips||[];
            document.getElementById('clips').innerHTML=clips.length
              ? clips.map(c=>'<div class="clip" onclick="selectClip(\''+c.url+'\',\''+c.name.replace(/'/g,"\\'")+'\')"><span><b>'+c.name+'</b></span><span style="color:#ffbe2e">'+c.sizeMb+' MB</span></div>').join('')
              : '<div style="color:#9aa6c7">Aucun MP4 trouve.</div>';
            if(clips.length){ selectClip(clips[0].url, clips[0].name); }
          });
        </script></body></html>""".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html)
    def log_message(self, *args): pass

with ReusableServer(("127.0.0.1", PORT), Handler) as httpd:
    webbrowser.open(f"http://127.0.0.1:{PORT}")
    print(f"Serving at http://127.0.0.1:{PORT} (Ctrl+C to stop)")
    httpd.serve_forever()

