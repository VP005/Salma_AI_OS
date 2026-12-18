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

Eight style presets can be customized with color grading, palette, lighting,
contrast, texture, motion speed, camera, transition, playback speed, brush,
grain, shake, and depth-of-field controls. These normalized style and shot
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
completed local MP4 in the interface.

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
