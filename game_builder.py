import hashlib, os, py_compile, re, time

GAMES_DIR = r"E:\Salma_AI_OS\generated_games"
os.makedirs(GAMES_DIR, exist_ok=True)

def build_or_evolve_game(prompt_text):
    clean = re.sub(r"[^a-zA-Z0-9_\u0600-\u06FF]+", "_", (prompt_text or "").strip().lower()).strip("_")
    h = hashlib.sha1((prompt_text or "").encode("utf-8", errors="ignore")).hexdigest()[:6]
    fname = f"game_{(clean[:20] or 'arena')}_{h}.py"
    fpath = os.path.join(GAMES_DIR, fname)

    level_boost = 1
    if os.path.isfile(fpath):
        try:
            prev = open(fpath, encoding="utf-8", errors="ignore").read()
            m = re.search(r"SPEED_BOOST\s*=\s*(\d+)", prev)
            if m:
                level_boost = int(m.group(1)) + 1
        except Exception:
            pass

    title_safe = (prompt_text or "Salma Game").replace('"', "'")[:60]
    code = f'''import random, tkinter as tk

SPEED_BOOST = {level_boost}

class AutoGame:
    def __init__(self, root):
        self.root = root
        self.root.title("{title_safe} - Level " + str(SPEED_BOOST))
        self.canvas = tk.Canvas(root, width=520, height=360, bg="#12161f")
        self.canvas.pack()
        self.score = 0
        self.player = self.canvas.create_rectangle(240, 310, 280, 340, fill="#38bdf8")
        self.orb = self.canvas.create_oval(250, 40, 270, 60, fill="#facc15")
        self.hazard = self.canvas.create_rectangle(120, 20, 155, 45, fill="#ef4444")
        self.score_txt = self.canvas.create_text(65, 20, text="Score: 0", fill="white", font=("Arial", 12, "bold"))
        self.root.bind("<Left>", lambda _e: self.canvas.move(self.player, -22, 0))
        self.root.bind("<Right>", lambda _e: self.canvas.move(self.player, 22, 0))
        self.tick()

    def _reset_top(self, item, w):
        x = random.randint(20, 500 - w)
        self.canvas.coords(item, x, 10, x + w, 10 + (20 if w == 20 else 25))

    def tick(self):
        spd = 4 + SPEED_BOOST * 2
        self.canvas.move(self.orb, 0, spd)
        self.canvas.move(self.hazard, 0, spd + 1)
        p = self.canvas.bbox(self.player)
        o = self.canvas.bbox(self.orb)
        hz = self.canvas.bbox(self.hazard)
        if o and o[3] >= 360:
            self._reset_top(self.orb, 20)
        if hz and hz[3] >= 360:
            self._reset_top(self.hazard, 35)
        if p and o and not (o[2] < p[0] or o[0] > p[2] or o[3] < p[1] or o[1] > p[3]):
            self.score += 10 * SPEED_BOOST
            self.canvas.itemconfig(self.score_txt, text=f"Score: {{self.score}}")
            self._reset_top(self.orb, 20)
        if p and hz and not (hz[2] < p[0] or hz[0] > p[2] or hz[3] < p[1] or hz[1] > p[3]):
            self.score = max(0, self.score - 5)
            self.canvas.itemconfig(self.score_txt, text=f"Score: {{self.score}}")
            self._reset_top(self.hazard, 35)
        self.root.after(30, self.tick)

if __name__ == "__main__":
    root = tk.Tk()
    AutoGame(root)
    root.mainloop()
'''
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(code)
    py_compile.compile(fpath, doraise=True)
    return {"game_file": fpath, "level": level_boost}
