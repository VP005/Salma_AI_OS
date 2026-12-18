import argparse
import hashlib
import json
import os
import pathlib
import re
from datetime import datetime, timezone

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
CLIPS_DIR = ROOT / "game_project_workspace" / "assets" / "kling_clips"
MANIFEST_PATH = ROOT / "game_project_workspace" / "assets_manifest.json"

BLOCKED_IP_PATTERNS = [
    r"\bone\s*piece\b",
    r"\bluffy\b",
    r"\bnaruto\b",
    r"\bgoku\b",
    r"\bdragon\s*ball\b",
    r"\bmarvel\b",
    r"\bspider-?man\b",
    r"\bdisney\b",
]


def check_original_ip(prompt: str) -> dict:
    lowered = prompt.lower()
    hits = [pat for pat in BLOCKED_IP_PATTERNS if re.search(pat, lowered)]
    return {
        "allowed": len(hits) == 0,
        "blocked_patterns": hits,
        "uses_known_copyrighted_ip": len(hits) > 0,
    }


def compute_file_dedup_hash(file_path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def load_manifest(path: pathlib.Path) -> dict:
    if path.exists():
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
        if isinstance(data, dict):
            return data
    return {}


def register_mp4_in_manifest(mp4_path: pathlib.Path, prompt: str, duration: int, request_hash: str) -> dict:
    mp4_path = mp4_path.resolve()
    if not mp4_path.exists() or mp4_path.suffix.lower() != ".mp4":
        raise FileNotFoundError(f"Valid MP4 not found: {mp4_path}")

    dedup_hash = compute_file_dedup_hash(mp4_path)
    manifest = load_manifest(MANIFEST_PATH)

    sources = manifest.setdefault("sources", {})
    if not isinstance(sources, dict):
        sources = {}
        manifest["sources"] = sources

    kling_source = sources.setdefault("kling_4_5", {})
    if not isinstance(kling_source, dict):
        kling_source = {}
        sources["kling_4_5"] = kling_source

    kling_source["clips_dir"] = str(CLIPS_DIR.relative_to(ROOT)).replace("\\", "/")
    clips = kling_source.setdefault("clips", [])
    if not isinstance(clips, list):
        clips = []
        kling_source["clips"] = clips

    # Remove any sample entries if flagged, and avoid duplicate dedup_hash
    clips[:] = [c for c in clips if not (isinstance(c, dict) and c.get("is_sample") is True)]
    existing_hashes = {c.get("dedup_hash") for c in clips if isinstance(c, dict)}

    rel_path = str(mp4_path.relative_to(ROOT)).replace("\\", "/") if mp4_path.is_relative_to(ROOT) else str(mp4_path)
    entry = {
        "file": rel_path,
        "size_bytes": mp4_path.stat().st_size,
        "duration_seconds": max(1, min(int(duration), 45)),
        "prompt": prompt.strip(),
        "request_hash": request_hash,
        "dedup_hash": dedup_hash,
        "manual_qa_required": True,
        "registered_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    already_present = dedup_hash in existing_hashes
    if not already_present:
        clips.append(entry)

    guards = manifest.setdefault("guards", {})
    if isinstance(guards, dict):
        guards["agents_19_untouched"] = True
        guards["external_publish_requires_manual_confirmation"] = True
        guards.setdefault("execution_mode", "local_only")

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = MANIFEST_PATH.with_suffix(".json.tmp")
    serialized = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    tmp_path.write_bytes(serialized.encode("utf-8"))
    os.replace(tmp_path, MANIFEST_PATH)

    return {
        "manifest_path": str(MANIFEST_PATH),
        "dedup_hash": dedup_hash,
        "added": not already_present,
        "clips_count": len(clips),
        "entry": entry,
    }


def build_payload(prompt: str, duration: int, reference_image: str | None) -> dict:
    endpoint = os.environ.get("KLING_4_5_ENDPOINT", "").strip()
    has_api_key = bool(os.environ.get("KLING_4_5_API_KEY", "").strip())
    payload = {
        "model": "kling-4.5",
        "prompt": prompt.strip(),
        "duration_seconds": max(1, min(int(duration), 45)),
        "reference_image": reference_image,
        "endpoint_configured": bool(endpoint),
        "api_key_present": has_api_key,
        "guards": {
            "agents_19_untouched": True,
            "external_publish_policy": "manual_confirmation_required",
            "execution_mode": "local_bridge_only",
        },
    }
    payload["request_hash"] = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Kling 4.5 bridge with manifest registration")
    parser.add_argument("--prompt", required=True, help="Original anime shot prompt")
    parser.add_argument("--duration", type=int, default=15, help="Target seconds (max 45)")
    parser.add_argument("--ref-image", default=None, help="Optional local reference image path")
    parser.add_argument("--register-mp4", default=None, help="Path to generated/imported MP4 to register")
    parser.add_argument("--execute", action="store_true", help="Require endpoint + API key; still no publish")
    args = parser.parse_args()

    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    ip_check = check_original_ip(args.prompt)
    payload = build_payload(args.prompt, args.duration, args.ref_image)

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "ip_guard": ip_check,
        "payload": payload,
        "clips_dir": str(CLIPS_DIR),
        "manifest_exists": MANIFEST_PATH.exists(),
    }

    if not ip_check["allowed"]:
        report["status"] = "blocked_copyrighted_ip"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        raise SystemExit(2)

    if args.register_mp4:
        reg = register_mp4_in_manifest(
            pathlib.Path(args.register_mp4),
            prompt=args.prompt,
            duration=args.duration,
            request_hash=payload["request_hash"],
        )
        report["status"] = "registered_in_manifest"
        report["manifest_registration"] = reg
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    if not args.execute or not payload["endpoint_configured"] or not payload["api_key_present"]:
        report["status"] = "dry_run_ready"
        report["next_action"] = "Set KLING_4_5_ENDPOINT and KLING_4_5_API_KEY, or pass --register-mp4."
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    report["status"] = "awaiting_provider_adapter_wiring"
    report["note"] = "Credentials detected; call register_mp4_in_manifest() once MP4 bytes are saved."
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()