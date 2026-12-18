import hashlib, json, pathlib, random, time, uuid
from salma_guard_2027 import verify_agents_lock

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
OUT_ROOT = ROOT / "exports_2027" / "anime_battles"
ROUTER_CFG = ROOT / "exports_2027" / "cloud_router_config.json"

ROSTER = {
    "Saitama": {
        "palette": {"primary": "#facc15", "secondary": "#ffffff", "aura": "#fef08a"},
        "style": "one-punch deadpan shockwave",
        "signature": "Serious Series: Consecutive Normal Punches",
    },
    "Goku": {
        "palette": {"primary": "#fb923c", "secondary": "#1d4ed8", "aura": "#38bdf8"},
        "style": "ultra-instinct afterimage rush",
        "signature": "Instant Transmission Kamehameha",
    },
    "Sasuke": {
        "palette": {"primary": "#6366f1", "secondary": "#0f172a", "aura": "#c084fc"},
        "style": "chidori lightning blink",
        "signature": "Amenotejikara + Chidori Stream",
    },
    "Luffy": {
        "palette": {"primary": "#ef4444", "secondary": "#fef3c7", "aura": "#f8fafc"},
        "style": "gear-5 elastic camera whip",
        "signature": "Bajrang Impact Drum",
    },
    "Zoro": {
        "palette": {"primary": "#22c55e", "secondary": "#064e3b", "aura": "#86efac"},
        "style": "three-sword flying slash",
        "signature": "Santoryu Ogi: Ichidai Sanzen Daisen Sekai",
    },
}

FIGHT_STYLES = [
    "high-speed aerial clash",
    "sakuga impact frames + camera shake",
    "ground crater shockwave + slow-mo finisher",
    "afterimage feint + counter-slash",
]

PROVIDERS = [
    {"id": "local_svg_preview", "tier": "free_local", "max_clip_sec": 30},
    {"id": "custom_cloud_router", "tier": "byo_endpoint", "max_clip_sec": 30},
    {"id": "kling_ready_pack", "tier": "external_manual", "max_clip_sec": 15},
    {"id": "veo_ready_pack", "tier": "external_manual", "max_clip_sec": 15},
]

def ensure_router_config() -> dict:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    if ROUTER_CFG.exists():
        try:
            return json.loads(ROUTER_CFG.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    cfg = {
        "mode": "auto",  # "auto" | "manual" | "local_only"
        "default_provider": "local_svg_preview",
        "custom_endpoint_url": "",
        "api_key_env": "SALMA_CLOUD_KEY",
        "publish_policy": "manual_confirmation_required",
        "allow_git_push": False,
        "duration_range_sec": [15, 30],
    }
    ROUTER_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg

def _resolve_fighter(name: str | None, custom_color: str | None, rng: random.Random) -> dict:
    key = name if name in ROSTER else rng.choice(list(ROSTER.keys()))
    base = json.loads(json.dumps(ROSTER[key]))
    if custom_color:
        base["palette"]["primary"] = custom_color
        base["palette"]["aura"] = custom_color
    base["name"] = key
    return base

def build_anime_battle(
    fighter_a: str | None = None,
    fighter_b: str | None = None,
    color_a: str | None = None,
    color_b: str | None = None,
    fight_style: str | None = None,
    duration_sec: int = 24,
    auto_mode: bool = True,
    provider_id: str | None = None,
) -> dict:
    lock = verify_agents_lock()
    if not lock.get("ok"):
        raise RuntimeError(f"Agents lock check failed: {lock}")

    cfg = ensure_router_config()
    duration_sec = max(15, min(30, int(duration_sec)))
    seed_src = f"{fighter_a}|{fighter_b}|{color_a}|{color_b}|{fight_style}|{duration_sec}|{time.time()}"
    seed_int = int(hashlib.sha256(seed_src.encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed_int if auto_mode else 42)

    a = _resolve_fighter(fighter_a, color_a, rng)
    b = _resolve_fighter(fighter_b, color_b, rng)
    if a["name"] == b["name"] and auto_mode:
        others = [k for k in ROSTER if k != a["name"]]
        b = _resolve_fighter(rng.choice(others), color_b, rng)

    style = fight_style if fight_style in FIGHT_STYLES else rng.choice(FIGHT_STYLES)
    shots_count = 5 if duration_sec >= 22 else 4
    base_len = duration_sec // shots_count
    rem = duration_sec % shots_count

    shots = []
    t_cursor = 0
    for i in range(shots_count):
        seg = base_len + (1 if i < rem else 0)
        attacker = a["name"] if i % 2 == 0 else b["name"]
        defender = b["name"] if i % 2 == 0 else a["name"]
        phase = "opening_dash" if i == 0 else ("climax_impact" if i == shots_count - 1 else "sakuga_exchange")
        prompt = (
            f"Anime sakuga battle, {phase}, {attacker} vs {defender}, "
            f"style: {style}, palette A={a['palette']['primary']} aura={a['palette']['aura']}, "
            f"palette B={b['palette']['primary']} aura={b['palette']['aura']}, "
            f"sharp ink lineart, dramatic rim light, 24fps motion blur, no watermark"
        )
        shots.append({
            "shot": i + 1,
            "start_sec": t_cursor,
            "duration_sec": seg,
            "phase": phase,
            "attacker": attacker,
            "defender": defender,
            "prompt": prompt,
        })
        t_cursor += seg

    chosen_provider = provider_id or (cfg.get("default_provider") if not auto_mode else "local_svg_preview")
    battle_id = f"battle_{a['name'].lower()}_vs_{b['name'].lower()}_{uuid.uuid4().hex[:6]}"
    battle_dir = OUT_ROOT / battle_id
    battle_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "battle_id": battle_id,
        "duration_sec": duration_sec,
        "shots_count": shots_count,
        "auto_mode": auto_mode,
        "provider_id": chosen_provider,
        "publish_policy": "manual_confirmation_required",
        "agents_lock_sha256": lock.get("sha256"),
        "fighter_a": a,
        "fighter_b": b,
        "fight_style": style,
        "shots": shots,
    }
    (battle_dir / "battle_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (battle_dir / "prompts.txt").write_text(
        "\n\n".join(f"[{s['start_sec']}s +{s['duration_sec']}s | {s['phase']}] {s['prompt']}" for s in shots),
        encoding="utf-8",
    )

    html = f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8"/>
<title>{a['name']} vs {b['name']} — Salma Anime Fight Preview</title>
<style>
  body {{ margin:0; background:#070b14; color:#e2e8f0; font-family:system-ui,sans-serif; display:flex; flex-direction:column; align-items:center; padding:20px; }}
  .stage {{ width:960px; max-width:95vw; aspect-ratio:16/9; border-radius:14px; overflow:hidden; border:1px solid #1e293b; background:radial-gradient(circle at center, #172554, #050811 72%); position:relative; }}
  svg {{ width:100%; height:100%; }}
  .hud {{ margin-top:14px; width:960px; max-width:95vw; background:#0f172a; border:1px solid #1e293b; border-radius:12px; padding:14px; font-size:14px; }}
  .shots {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:8px; margin-top:10px; }}
  .card {{ background:#111827; border:1px solid #1f2937; border-radius:8px; padding:8px; font-size:12px; }}
</style>
</head>
<body>
  <h2>{a['name']} VS {b['name']} ({duration_sec}s • {style})</h2>
  <div class="stage">
    <svg viewBox="0 0 960 540">
      <circle cx="480" cy="270" r="110" fill="none" stroke="#38bdf8" stroke-opacity="0.25" stroke-width="3">
        <animate attributeName="r" values="40;210;40" dur="2.2s" repeatCount="indefinite"/>
        <animate attributeName="stroke-opacity" values="0.8;0;0.8" dur="2.2s" repeatCount="indefinite"/>
      </circle>
      <g>
        <circle cx="260" cy="270" r="46" fill="{a['palette']['primary']}" fill-opacity="0.35" stroke="{a['palette']['aura']}" stroke-width="4"/>
        <text x="260" y="276" text-anchor="middle" fill="#fff" font-size="22" font-weight="bold">{a['name']}</text>
        <animateTransform attributeName="transform" type="translate" values="0,0; 170,-24; -30,10; 195,0; 0,0" dur="2.2s" repeatCount="indefinite"/>
      </g>
      <g>
        <circle cx="700" cy="270" r="46" fill="{b['palette']['primary']}" fill-opacity="0.35" stroke="{b['palette']['aura']}" stroke-width="4"/>
        <text x="700" y="276" text-anchor="middle" fill="#fff" font-size="22" font-weight="bold">{b['name']}</text>
        <animateTransform attributeName="transform" type="translate" values="0,0; -170,24; 30,-10; -195,0; 0,0" dur="2.2s" repeatCount="indefinite"/>
      </g>
    </svg>
  </div>
  <div class="hud">
    <div><strong>المزوّد:</strong> {chosen_provider} | <strong>السياسة:</strong> manual_confirmation_required (No Push)</div>
    <div class="shots">
      {"".join(f"<div class='card'><b>#{s['shot']} ({s['start_sec']}s–{s['start_sec']+s['duration_sec']}s)</b><br/>{s['attacker']} → {s['defender']}<br/>{s['phase']}</div>" for s in shots)}
    </div>
  </div>
</body>
</html>
"""
    preview_path = battle_dir / "battle_preview.html"
    preview_path.write_text(html, encoding="utf-8")
    return {
        "ok": True,
        "battle_id": battle_id,
        "battle_dir": str(battle_dir),
        "preview_html": str(preview_path),
        "duration_sec": duration_sec,
        "fighter_a": a["name"],
        "fighter_b": b["name"],
        "provider_id": chosen_provider,
    }
