# Salma Video Studio

Run the local studio from the repository root:

```bash
python -m modules.video_studio ui
```

It opens `http://127.0.0.1:8765/` and saves the real project to
`salma_video_project.json` in the current directory. Use `--project PATH`,
`--host HOST`, `--port PORT`, or `--no-browser` to customize startup. The
server and frontend use the Python standard library and local HTML/CSS/JS.

The interface creates projects from Markdown (`# project`, `## scene`,
`### shot`) or JSON; manages versioned reference assets; edits, locks,
regenerates, extends, and compares shot variants; builds an individual scene
chapter; and stores audio cues and export settings after each operation.
Characters, locations, and style assets accept front, side, expression, and
outfit reference views; these stay in the local project asset directory and are
passed together when a shot uses references. Audio cues can be explicitly
linked to a shot or associated by timeline timing. Shot variants preserve and
restore the linked audio cues and reference set with the shot state.
The **Generate all** control builds every unlocked shot in the project.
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
parameters are passed to the configured `VideoProvider`. The deterministic
mock and dry-run providers produce stable `mock://` identifiers, not videos.
Kling, Wan / One2.2, Veo / Flow, and local-model options are explicitly
unavailable templates until an adapter is installed. Their required
credential/model variables are named in the interface; secret values are
never entered into or stored in the project.
When a compatible HTTP video endpoint is available, set
`SALMA_LOCAL_VIDEO_ENDPOINT`, `SALMA_KLING_ENDPOINT`,
`SALMA_WAN_ENDPOINT`, or `SALMA_VEO_ENDPOINT`. Optional API keys remain in
the matching `SALMA_*_API_KEY` or `SALMA_LOCAL_VIDEO_API_KEY` environment variable and are sent only to the
configured endpoint; they are never persisted in project JSON.

Use the **Final export** dialog for a dry run, a JSON render plan, or a
downloadable ffmpeg shell script. Real rendering invokes ffmpeg when it is
installed and all media paths resolve. Dialogue/voiceover text is emitted as
an embedded SRT subtitle track, and audio cue start/offset/gain is applied by
the filter graph. Mock clips and missing audio media are reported as
placeholders rather than silently rendered. Set an output path to preview a
completed local MP4 in the interface. **Export storyboard / manga** downloads
a print-friendly HTML storyboard with chapter panels and the current style,
aspect ratio, and timeline FPS.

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

Other useful commands:

```bash
python -m modules.video_studio build screenplay.md --project project.json
python -m modules.video_studio status project.json
python -m modules.video_studio validate project.json
python -m modules.video_studio patch-shot project.json shot_id --set '{"prompt":"New direction"}'
python -m modules.video_studio extend-shot project.json shot_id --seconds 2
python -m modules.video_studio render project.json --dry-run
```

Project JSON is autosaved after each mutation; scene-level builds skip locked
shots and retain per-shot provider errors and variants for resumption. No large
video assets or generated media are included in the repository.
