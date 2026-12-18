# SALMA STUDIO — One-Click Completion Spec (feat/salma-video-studio-core)

Target branch: `feat/salma-video-studio-core` (Draft PR #3 -> do NOT merge directly to `main`).
Workspace constraints:
- Root: `E:\Salma_Workspace`
- Outputs: `E:\Salma_Workspace\outputs\generated_videos`
- Keep `workspace_env.json` and `config/studio_capabilities.json` (UTF-8 without BOM).
- Never store secrets, API keys, or large binaries in git.

## Close All Remaining Gaps in This Update
1. **One-Click Local Bridge (`modules/video_studio/one_click_bridge.py`)**
   - Connect UI "Generate All / Export" directly to `Clean_Core/video_pipeline.py` (`build_film`) when `ffmpeg.exe` is present.
   - Support `ai_clip_generator` hook (ComfyUI / HTTP provider) with explicit `fallback_ken_burns` and clear `ValidationReport` diagnostics.
2. **4K / 8K & Chunked Export**
   - Add presets: `draft_720p`, `cinema_1080p`, `cinema_4k` (3840x2160), `master_8k` (7680x4320).
   - Add disk-space guard for `E:\Salma_Workspace` and chapter/chunk resume manifests.
3. **Arabic Audio & SRT Burn-in**
   - Wire optional audio tracks + UTF-8 `.srt` subtitle burn-in into the FFmpeg export path with graceful fallback when fonts/FFmpeg filters are absent.
4. **Capability Truthfulness & Tests**
   - Ensure every UI control reports real status (`local_ready`, `http_provider`, `dry_run_only`).
   - Add `pytest` tests covering `one_click_bridge`, 4K/8K preset validation, and `fallback_ken_burns`.