import os
import json
import datetime


def prepare_and_stage_for_platforms(app, platform="youtube"):
    os.makedirs("publish_queue", exist_ok=True)
    plan_path = os.path.join(os.getcwd(), "vp0_project_plan.json")
    if not os.path.exists(plan_path) and hasattr(app, "autonomous_research_and_plan_engine"):
        app.autonomous_research_and_plan_engine()

    plan_data = {}
    if os.path.exists(plan_path):
        try:
            with open(plan_path, "r", encoding="utf-8") as f:
                plan_data = json.load(f)
        except Exception:
            plan_data = {}

    schedule = plan_data.get("publish_schedule", [])
    latest_item = schedule[0] if schedule else {}
    video_path = latest_item.get("video_path", "")
    asset_path = latest_item.get("thumbnail_or_asset", "")
    base_text = latest_item.get("what_to_write", "")

    targets = list(getattr(app, "settings", {}).keys()) or [
        "youtube", "tiktok", "facebook", "instagram", "kick", "twitch"
    ]
    staged_files = []
    now_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    for acc in targets:
        out_file = os.path.join("publish_queue", f"{acc}_staged_{now_str}.json")
        payload = {
            "triggered_from": platform,
            "target_account": acc,
            "created_at": datetime.datetime.now().isoformat(),
            "video_path": video_path,
            "asset_path": asset_path,
            "prepared_text": base_text,
            "status": "STAGED_READY",
        }
        with open(out_file, "w", encoding="utf-8") as pf:
            json.dump(payload, pf, ensure_ascii=False, indent=4)
        staged_files.append(out_file)

    try:
        clip_msg = f"[{platform.upper()}]\nVideo: {video_path}\n\n{base_text}"
        app.clipboard_clear()
        app.clipboard_append(clip_msg)
    except Exception:
        pass

    if hasattr(app, "log"):
        app.log(f"✅ [Worker Patch]: تم تجهيز وحفظ {len(staged_files)} ملف نشر للحسابات عند فتح {platform}.")
    return staged_files
