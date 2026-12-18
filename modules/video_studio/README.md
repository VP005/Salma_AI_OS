# Salma Video Studio core

The package provides a UI-neutral, dependency-free video project core. Generate a
project from Markdown (`# project`, `## scene`, `### shot`) or a JSON
`ProjectSpec`, then use the deterministic mock provider to exercise the workflow:

```bash
python -m modules.video_studio build screenplay.md --project project.json
python -m modules.video_studio status project.json
python -m modules.video_studio validate project.json
python -m modules.video_studio patch-shot project.json shot_id --set '{"prompt":"New direction"}'
python -m modules.video_studio extend-shot project.json shot_id --seconds 2
```

The mock provider returns stable `mock://` identifiers rather than creating
video files. `TimelineAssembler.export_plan()` describes dimensions, FPS,
audio cue timing/gain, and ffmpeg codec/filter settings; it deliberately does
not download or render large media. External providers can implement the
`VideoProvider.generate(GenerationRequest)` protocol.
