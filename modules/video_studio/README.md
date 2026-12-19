# Salma Video Studio

Run the local studio from the repository root:

```bash
python -m modules.video_studio ui
```

It opens `http://127.0.0.1:8765/` and saves the real project under the local
workspace. On Windows the default root is `E:\Salma_Workspace`; on other
platforms it is `~/.local/share/salma-video-studio`. Use `--project PATH`,
`--host HOST`, `--port PORT`, or `--no-browser` to customize startup. The
server and frontend use the Python standard library and local HTML/CSS/JS.
Set `SALMA_WORKSPACE_ENV` to a JSON config file containing `workspace_root`,
`project_dir`, `outputs_dir`, `ffmpeg_path`, `ollama_base_url`, and an optional
`free_space_guard_bytes`. `SALMA_GENERATED_VIDEO_DIR` can override `outputs_dir`.
Default generated media and render scratch files stay under the workspace.

The interface creates projects from Markdown (`# project`, `## scene`,
`### shot`) or JSON; manages versioned reference assets; edits, locks,
regenerates, extends, and compares shot variants; builds an individual scene
chapter; and stores audio cues and export settings after each operation.
Characters, locations, and style assets accept front, side, expression, and
outfit reference views; these stay in the local project asset directory and are
passed together when a shot uses references. Audio cues can be explicitly
linked to a shot or associated by timeline timing. Shot variants preserve and
restore the linked audio cues and reference set with the shot state.
The **Generate full film** control builds every unlocked shot, validates
renderable media and queues an asynchronous FFmpeg render. Job progress,
cancellation, retry, and resumed jobs are shown in the render panel. A chapter
export queues only that chapter and writes a separate output file.
The **One reference image** scenario mode creates an image-to-video storyboard
and keeps the uploaded reference as a versioned asset.
The provider panel supports **Per-shot routing**: a default provider plus
separate routes for text, frame, reference, video-to-video and extend shots.
Mock/dry-run remain the safe default. Locked shots are checked against newer
shots by the continuity guard, and previous shot states can be restored from
the variant tree. Chapter exports are available for safe partial FFmpeg renders.
Image references may be uploaded as PNG, JPEG, or WebP up to 5 MB. Audio
assets can reference local paths; their timing, offset, and gain are carried
into the ffmpeg plan.

Nine style presets, including Manga, can be customized with color grading, palette, lighting,
contrast, texture, motion speed, camera, transition, playback speed, brush,
grain, shake, depth-of-field, stroke width, cel shading, screentone, and a
separate motion/animation FPS control. These normalized style and shot
parameters are passed to the configured `VideoProvider`. The deterministic mock and dry-run providers produce stable `mock://`
identifiers, not videos.
Kling, Wan / One2.2, Veo / Flow, and local-model options are explicitly
unavailable templates until an adapter is installed. Their required
credential/model variables are named in the interface; secret values are
never entered into or stored in the project.
When a compatible HTTP video endpoint is available, set
`SALMA_LOCAL_VIDEO_ENDPOINT`, `SALMA_KLING_ENDPOINT`,
`SALMA_WAN_ENDPOINT`, or `SALMA_VEO_ENDPOINT`. Optional API keys remain in
the matching `SALMA_*_API_KEY` or `SALMA_LOCAL_VIDEO_API_KEY` environment variable and are sent only to the
configured endpoint; they are never persisted in project JSON.

### Kling / Kling 4.5-compatible HTTP adapter

Set `SALMA_KLING_ENDPOINT` to the exact user-approved Kling or proxy endpoint.
Set `SALMA_KLING_API_KEY` in the environment only; no key is written to project
JSON or the repository. Optionally set `SALMA_KLING_MODEL` to the model name
accepted by that endpoint, `SALMA_KLING_STATUS_ENDPOINT_TEMPLATE` as a URL
containing `{task_id}`, and `SALMA_KLING_HEALTH_ENDPOINT` for health probing.
Timeout, retry, polling, and media output variables are:
`SALMA_KLING_TIMEOUT`, `SALMA_KLING_RETRIES`, `SALMA_KLING_POLL_TIMEOUT`,
`SALMA_KLING_POLL_INTERVAL`, and `SALMA_KLING_OUTPUT_DIR`.

The adapter sends the normalized shot prompt, generation mode, duration,
references, start/end frames, source video, and generation parameters. It
accepts a direct `output_uri`/`video_uri`/`url` or a task response followed by
polling. Completed HTTP outputs are downloaded locally with a 100 MB safety
limit. The adapter does not claim Kling 4.5 availability or real video output
until the configured endpoint responds successfully. Missing or unreachable
configuration remains `dry_run_only` and falls back to safe plans instead of
pretending a video was generated.

Use the **Final export** dialog for a dry run, a JSON render plan, or a
downloadable ffmpeg shell script. Real rendering invokes ffmpeg when it is
installed and all media paths resolve. Dialogue/voiceover text is emitted as
an embedded SRT subtitle track, and audio cue start/offset/gain is applied by
the filter graph. Mock clips and missing audio media are reported as
placeholders rather than silently rendered. Set an output path to preview a
completed local MP4 in the interface. **Export storyboard / manga** downloads
a print-friendly HTML storyboard with chapter panels and the current style,
aspect ratio, and timeline FPS.
The `FFMPEG` badge means a local renderer is detected; it does not mean mock
shots have become videos. FFmpeg Ken Burns rendering creates real motion clips
only from user-provided stills; it is not AI video synthesis.

Health endpoints are available at `/health` and `/api/providers/status`.
The interface reports `MOCK`/dry-run separately from local Ollama, ComfyUI,
FFmpeg, and audio-service availability. Network errors include a local startup
hint instead of the browser's generic “Failed to fetch” message.

## Optional local AI services

The studio includes a local-services health panel and optional adapters:

- Ollama: defaults to `http://127.0.0.1:11434` and model `llama3`. Configure
  `SALMA_OLLAMA_URL` and `SALMA_OLLAMA_MODEL` to override. Choose **Develop
  idea with Ollama** in the project form to produce a validated scene/shot
  JSON storyboard. For image-conditioned screenplay writing, use a
  vision-capable Ollama model; Llama 3 text-only builds cannot understand
  uploaded image pixels.
- ComfyUI: defaults to `http://127.0.0.1:8188`. Set `SALMA_COMFYUI_WORKFLOW`
  to a ComfyUI **API-format prompt graph** exported from the installed
  workflow. `SALMA_COMFYUI_INPUT_MAP` is a JSON object mapping adapter fields
  to `node_id.input_name`, e.g.
  `{"prompt":"6.text","seed":"3.seed","start_image":"14.image","frames":"22.length"}`.
  Optional fields include `duration`, `fps`, `width`, `height`, `end_image`,
  and `source_video`. A typical setup uses an installed Wan or LTX workflow
  and maps its model-specific nodes. The adapter submits `/prompt`, polls
  `/history/{prompt_id}`, downloads `/view` media to the user data directory,
  and persists the prompt ID immediately for resume after interruption.
  Override poll settings with `SALMA_COMFYUI_POLL_TIMEOUT` and
  `SALMA_COMFYUI_POLL_INTERVAL`. Model node graphs vary by ComfyUI/custom-node
  release, so export and configure a matching API workflow rather than relying
  on a brittle bundled graph. No prebuilt Wan/LTX graph is claimed as executable:
  the model/custom-node versions and node IDs must match the user's ComfyUI
  installation.
- TTS/music: set `SALMA_TTS_ENDPOINT` and/or `SALMA_MUSIC_ENDPOINT` to local
  JSON HTTP endpoints. The adapter sends `{text, prompt, kind, cue_id}` and
  accepts raw audio bytes (`audio/wav`, `audio/mpeg`, etc.) or JSON containing
  `audio_base64` or `audio_url`. Use **Generate local audio** on a text cue.
- Generated videos and audio are stored under
  `~/.local/share/salma-video-studio/media` by default, not in the repository.
  Override this with `SALMA_VIDEO_MEDIA_DIR`.

## Optional 3D studio adapters

The provider panel and `/api/3d/capabilities` report Blender MCP, Poly Haven,
Hunyuan 3D, UniRig, and Map Anything using explicit `local_ready`,
`http_provider`, or `dry_run_only` states. `/health` includes a 3D service
health report. Without a configured local service, adapters return a planned
job or a clear unavailable result; they do not claim a model or scene was
generated.

- Blender MCP: set `SALMA_BLENDER_MCP_URL` to a local HTTP MCP JSON-RPC
  endpoint supporting `tools/call`. `POST /api/3d/blender/scene` and
  `/api/3d/blender/room` submit bounded JSON arguments and record every
  `job_id`/command in `<workspace>/state/blender_mcp_jobs.jsonl`.
- Poly Haven: `POST /api/3d/polyhaven/search` accepts `query` and `asset_type`
  (`textures`, `hdris`, or `models`). `POST /api/3d/polyhaven/download` accepts
  an `asset_id`, type, resolution, and format (for example `original` +
  `blend` for a model). The public API uses HTTPS; only
  explicitly selected downloads are cached under
  `E:\Salma_Workspace\assets\polyhaven_cache` on Windows (or
  `<workspace>/assets/polyhaven_cache` elsewhere). Downloads are size-capped
  and restricted to Poly Haven hosts. Set `SALMA_POLYHAVEN_CACHE_DIR` only to
  a directory inside the workspace to override the cache.
- Hunyuan 3D: set `SALMA_HUNYUAN3D_ENDPOINT` to the adapter HTTP service.
  `POST /api/3d/hunyuan3d/image-to-3d` takes a project `asset_id` and optional
  prompt. The endpoint contract uses `/image-to-3d/geometry`, followed by
  `/image-to-3d/texturing`; queued responses are polled at `/jobs/{job_id}`.
  Optional credentials use `SALMA_HUNYUAN3D_API_KEY`.
- UniRig: set `SALMA_UNIRIG_ENDPOINT`. `POST /api/3d/unirig/auto-rig` takes a
  character-library `asset_id`, a model path inside the workspace, and
  `rig_type` (`humanoid`, `creature`, or `quadruped`). Results are linked back
  to the character asset. Optional credentials use `SALMA_UNIRIG_API_KEY`.
- Map Anything: set `SALMA_MAP_ANYTHING_ENDPOINT`.
  `POST /api/3d/map-anything/reconstruct` takes at least two visual `asset_ids`
  and a measurement unit. Its validation report checks positive measured
  dimensions, unit consistency, and confidence bounds. Optional credentials
  use `SALMA_MAP_ANYTHING_API_KEY`.

The Hunyuan, UniRig, and Map Anything endpoints are configurable HTTP adapter
contracts, not bundled model servers; install and run compatible local services
to perform reconstruction or rigging. Upload sizes, timeouts, retries, and
responses are bounded, credentials are read from environment variables only,
and large generated geometry is not written into the repository.

Other useful commands:

```bash
python -m modules.video_studio build screenplay.md --project project.json
python -m modules.video_studio status project.json
python -m modules.video_studio validate project.json
python -m modules.video_studio patch-shot project.json shot_id --set '{"prompt":"New direction"}'
python -m modules.video_studio extend-shot project.json shot_id --seconds 2
python -m modules.video_studio render project.json --dry-run
```

Embedded local developer tools are available through `devtools`:

```bash
python -m modules.video_studio devtools capabilities
python -m modules.video_studio devtools check-python modules/video_studio
python -m modules.video_studio devtools check-workspace
python -m modules.video_studio devtools validate-project project.json
python -m modules.video_studio devtools motion-curve project.json shot_id
python -m modules.video_studio devtools media-check clip.mp4 --operation integrity
python -m modules.video_studio devtools smoke-test
python -m modules.video_studio devtools safe-sync --patch studio-changes.patch
```

The safe-sync and issue/PR draft tools only create local previews/artifacts:
they never switch branches, commit, push, merge, or create GitHub objects.
FFmpeg-dependent keyframe, loudness, media, and five-second smoke diagnostics
report a clear unavailable status when the executable is missing. Optional
Python libraries are reported as installed vs integrated; installing one does
not imply the studio has wired it into production.

Project JSON is autosaved after each mutation; scene-level builds skip locked
shots and retain per-shot provider errors and variants for resumption. No large
video assets or generated media are included in the repository.
