const $ = (selector, root = document) => root.querySelector(selector);
const sceneList = $("#scene-list");
let state;
let toastTimer;
let partialSceneId = null;
let renderPollTimer = null;
let renderModeStates = {};

const renderDimensions = {
  draft: 1080,
  final: 2160,
  draft_720p: 720,
  cinema_1080p: 1080,
  cinema_4k: 2160,
  master_8k: 4320,
  ai_provider: 1080,
  hybrid_fallback: 1080,
  offline_ken_burns: 1080,
};

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    });
  } catch {
    throw new Error("Cannot reach Salma Studio. Start it with `python -m modules.video_studio ui` and retry.");
  }
  let data;
  try {
    data = response.status === 204 ? {} : await response.json();
  } catch {
    throw new Error(`Studio returned an invalid response (${response.status}).`);
  }
  if (!response.ok) {
    throw new Error(data.error || data.detail || `Request failed (${response.status})`);
  }
  return data;
}

function notify(message, error = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.toggle("error", error);
  toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("visible"), 2800);
}

function setBusy(busy) {
  $("#busy-overlay").classList.toggle("hidden", !busy);
}

async function mutate(path, method = "POST", body) {
  $("#save-state").classList.add("saving");
  try {
    const result = await request(path, {
      method,
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    await refresh();
    $("#save-state").classList.remove("saving", "error");
    notify("Project saved");
    return result;
  } catch (error) {
    $("#save-state").classList.remove("saving");
    $("#save-state").classList.add("error");
    notify(error.message, true);
    throw error;
  }
}

async function refresh() {
  state = await request("/api/state");
  render();
  renderJob(state.render_jobs || []);
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function render() {
  const project = state.project;
  $("#project-title").textContent = project.title;
  $("#shot-count").textContent = state.summary.shot_count;
  $("#done-count").textContent = state.summary.completed;
  $("#empty-state").classList.toggle("hidden", state.summary.shot_count > 0);
  $("#scene-list").classList.toggle("hidden", state.summary.shot_count === 0);
  $("#aspect-ratio").value = project.timeline.aspect_ratio;
  $("#fps").value = String(project.timeline.fps);
  $("#export-aspect").value = project.timeline.aspect_ratio;
  $("#upscale").value = project.timeline.upscale || "";
  $("#resolution").value = String(project.export.resolution || renderDimensions[project.export.render_profile] || 1080);
  $("#output-path").value = project.export.output_path || "";
  $("#render-profile").value = project.export.render_profile || "draft";
  renderAssets();
  renderScenes();
  renderAudio();
  renderTimeline();
  renderStyle();
  renderProviders();
  renderThreeD();
  renderModeControls();
}

function renderServiceBadges(health) {
  const badge = (label, ready, detail = "", stateLabel = ready ? "READY" : "OFFLINE") =>
    `<span class="service-badge ${ready ? "ready" : "offline"}" title="${esc(detail)}">${esc(label)} · ${esc(stateLabel)}</span>`;
  const ollamaReady = health.ollama?.status === "online";
  const ffmpegReady = health.ffmpeg?.status === "ready";
  const comfyReady = health.comfyui?.status === "online";
  const ttsReady = health.tts?.status === "ready";
  const klingReady = health.kling?.status === "ready";
  $("#provider-badges").innerHTML = [
    badge("MOCK", true, "Deterministic placeholder provider; does not create video files.", "DRY-RUN"),
    badge("OLLAMA", ollamaReady, health.ollama?.model || health.ollama?.error || ""),
    badge("COMFYUI", comfyReady, health.comfyui?.error || ""),
    badge("KLING", klingReady, health.kling?.endpoint || "Set SALMA_KLING_ENDPOINT.", klingReady ? "HTTP" : health.kling?.status?.toUpperCase() || "DRY-RUN"),
    badge("FFMPEG", ffmpegReady, health.ffmpeg?.ffmpeg_path || "Install or configure FFmpeg."),
    badge("TTS", ttsReady, health.tts?.error || health.tts?.status || ""),
  ].join("");
}

function renderDevtoolsStatus(report) {
  const entries = Object.entries(report.tools || {});
  const available = entries.filter(([, item]) => item.available).length;
  const unavailable = entries.filter(([, item]) => !item.available).map(([name]) => name);
  $("#devtools-status").textContent =
    `Developer tools: ${available}/${entries.length} available` +
    (unavailable.length ? ` · requires local capability: ${unavailable.join(", ")}` : "");
}

async function refreshServiceStatus() {
  const [health, tools, renderModes] = await Promise.all([
    request("/health"),
    request("/api/devtools/status"),
    request("/api/render-modes"),
  ]);
  renderServiceBadges(health);
  renderDevtoolsStatus(tools);
  renderModeStates = renderModes.modes || {};
  const modeCount = Object.keys(renderModes.modes || {}).length;
  $("#render-modes-status").textContent =
    `${modeCount} render modes registered · guard: disk/VRAM checked before 4K/8K`;
  renderModeControls();
  return health;
}

function renderJob(jobs) {
  const job = jobs[0];
  const panel = $("#render-job-panel");
  if (!job) {
    panel.classList.add("hidden");
    return;
  }
  panel.classList.remove("hidden");
  $("#render-job-title").textContent = `Render ${job.payload?.profile || "job"} · ${job.status}`;
  $("#render-job-message").textContent = job.error || job.message || "Queued";
  $("#render-job-progress").value = Number(job.progress || 0);
  $("#render-job-percent").textContent = `${Math.round(Number(job.progress || 0))}%`;
  const active = ["queued", "running"].includes(job.status);
  $("#cancel-render-job").classList.toggle("hidden", !active);
  $("#retry-render-job").classList.toggle("hidden", !["failed", "cancelled"].includes(job.status));
  $("#cancel-render-job").onclick = async () => {
    try {
      await request(`/api/render-jobs/${encodeURIComponent(job.job_id)}/cancel`, { method: "POST", body: "{}" });
      notify("Cancellation requested");
      await pollRenderJob(job.job_id);
    } catch (error) { notify(error.message, true); }
  };
  $("#retry-render-job").onclick = async () => {
    try {
      await request(`/api/render-jobs/${encodeURIComponent(job.job_id)}/retry`, { method: "POST", body: "{}" });
      notify("Render retry queued");
      await pollRenderJob(job.job_id);
    } catch (error) { notify(error.message, true); }
  };
  if (active) {
    if (renderPollTimer) clearTimeout(renderPollTimer);
    renderPollTimer = setTimeout(() => pollRenderJob(job.job_id), 1200);
  } else if (renderPollTimer) {
    clearTimeout(renderPollTimer);
    renderPollTimer = null;
  }
}

async function pollRenderJob(jobId) {
  try {
    const job = await request(`/api/render-jobs/${encodeURIComponent(jobId)}`);
    renderJob([job]);
    if (["completed", "failed", "cancelled"].includes(job.status)) {
      await refresh();
      if (job.status === "completed") {
        notify(`Render complete · ${job.result?.output_path || "output saved"}`);
      } else if (job.status === "failed") {
        notify(job.error || "Render failed", true);
      }
    }
  } catch (error) {
    notify(error.message, true);
  }
}

function renderAssets() {
  const target = $("#asset-list");
  if (!state.assets.length) {
    target.innerHTML = '<div class="muted">No assets yet. Add a character, location or style reference.</div>';
    return;
  }
  target.innerHTML = state.assets.map((asset) => {
    const name = asset.metadata?.name || asset.asset_id;
    const icon = asset.kind === "character" ? "◉" : asset.kind === "location" ? "⌖" : "✳";
    const views = Object.entries(asset.views || {});
    const avatar = views.length
      ? `<div class="asset-view-list">${views.map(([view]) => `<img class="asset-image" src="/api/assets/${encodeURIComponent(asset.asset_id)}/view/${encodeURIComponent(view)}" alt="${esc(view)} reference" title="${esc(view)}" />`).join("")}</div>`
      : asset.metadata?.mime_type
      ? `<img class="asset-image" src="/api/assets/${encodeURIComponent(asset.asset_id)}/image" alt="" />`
      : `<div class="asset-avatar">${icon}</div>`;
    return `<article class="asset-card" data-role="${esc(asset.kind)}">
      ${avatar}
      <div><div class="asset-name" title="${esc(asset.metadata?.description || name)}">${esc(name)}</div>
        <div class="asset-kind">${esc(asset.kind)} · v${asset.version}${views.length ? ` · ${views.length} views` : ""}</div></div>
      <button class="asset-delete" data-delete-asset="${esc(asset.asset_id)}" aria-label="Delete ${esc(name)}">×</button>
    </article>`;
  }).join("");
}

function renderStyle() {
  const style = state.project.style;
  const preset = $("#style-preset");
  if (!preset.options.length) {
    preset.innerHTML = Object.keys(state.styles)
      .map((name) => `<option>${esc(name)}</option>`)
      .join("");
  }
  preset.value = style.name;
  $("#style-custom-name").value = state.styles[style.name] ? "" : style.name;
  $("#style-palette").value = style.palette.join(", ");
  $("#style-grading").value = style.color_grading;
  $("#style-lighting").value = style.lighting;
  $("#style-texture").value = style.texture;
  $("#contrast").value = style.contrast;
  $("#intensity").value = style.visual_intensity;
  $("#grain").value = style.grain;
  $("#brush").value = style.brush_strength;
  $("#motion-speed").value = style.motion_speed;
  $("#playback-speed").value = style.playback_speed;
  $("#camera-motion").value = style.camera_motion;
  $("#transition").value = style.transition;
  $("#shake").value = style.camera_shake;
  $("#dof").value = style.depth_of_field;
  $("#motion-fps").value = String(style.motion_fps || 24);
  $("#stroke-width").value = style.stroke_width || 0;
  $("#cel-shading").checked = Boolean(style.cel_shading);
  $("#screentone").value = style.screentone || 0;
  for (const id of ["contrast", "intensity", "grain", "brush", "motion-speed", "playback-speed", "shake", "dof", "screentone"]) {
    const element = $(`#${id}`);
    $(`#${id}-value`).value = element.value;
    $(`#${id}-value`).textContent = element.value;
  }
}

function renderProviders() {
  const providers = state.project.provider_settings || {};
  $("#video-provider").value = providers.video || "mock";
  $("#image-provider").value = providers.image || "mock";
  $("#audio-provider").value = providers.audio || "mock";
  const configured = [
    ["Video", providers.video || "mock"],
    ["Image", providers.image || "mock"],
    ["Audio", providers.audio || "mock"],
  ];
  const templateNotes = configured.map(([kind, key]) => {
      if (["mock", "dry_run"].includes(key)) {
        const label = key === "mock" ? "MOCK" : "DRY RUN";
        return `${kind}: ${label} · dry_run_only · no media generation`;
      }
      const info = state.provider_templates?.[key];
      return info
        ? `${kind}: ${info.label} · ${info.state || "dry_run_only"} · ${info.adapter_ready ? "adapter ready" : "workflow/endpoint not configured"}`
        : `${kind}: unsupported provider template`;
    });
  $("#provider-note").textContent = templateNotes.length
    ? `${templateNotes.join(" · ")}. API keys are read from environment variables only.`
    : "Mock/dry-run runs locally. External templates need an endpoint and optional API key environment variable.";
  const videoProvider = providers.video || "mock";
  $("#provider-badge-text").textContent =
    videoProvider === "mock" ? "MOCK ENGINE"
      : videoProvider === "dry_run" ? "DRY RUN"
      : `${String(videoProvider).toUpperCase()} PROVIDER`;
  const routing = providers.routing || {};
  $("#route-default").value = routing.default || videoProvider || "mock";
  $("#route-text").value = routing.text_to_video || routing.default || "mock";
  $("#route-frames").value = routing.frames_to_video || routing.default || "mock";
  $("#route-references").value = routing.references_to_video || routing.default || "mock";
  $("#route-video").value = routing.video_to_video || routing.default || "mock";
  $("#route-extend").value = routing.extend || routing.default || "mock";
  const activeProfile = state.capability_profiles?.[routing.default || videoProvider];
  const modeNames = ["text_to_video", "frames_to_video", "references_to_video", "video_to_video", "extend"];
  const providerCapabilities = activeProfile
    ? modeNames.map((mode) => {
      const capability = activeProfile.modes[mode];
      return `${capability.label}: ${capabilityState(capability.status)} — ${capability.note}`;
    }).join(" · ")
    : "Capability status unavailable.";
  const threeDCapabilities = Object.entries(state.three_d_integrations || {})
    .map(([key, capability]) => `${capability.label || key}: ${capability.state} — ${capability.note}`)
    .join(" · ");
  $("#capability-status").textContent = [
    providerCapabilities,
    threeDCapabilities ? `3D: ${threeDCapabilities}` : "",
  ].filter(Boolean).join(" · ");
}

function renderModeControls() {
  const profile = $("#render-profile").value;
  const modeState = renderModeStates[profile]?.execution_state || "dry_run_only";
  const button = $("#run-render");
  button.dataset.state = modeState;
  button.title = `Render capability: ${modeState}`;
  button.textContent = `Create export · ${modeState}`;
  const generate = $("#generate-all");
  if (generate) {
    const provider = state?.project?.provider_settings?.video || "mock";
    const providerState = state?.provider_templates?.[provider]?.state || "dry_run_only";
    generate.dataset.state = providerState;
    generate.title = `Generation capability: ${providerState}`;
    generate.textContent = `Generate full film · ${providerState}`;
  }
  const exportButton = $("#export-button");
  if (exportButton) {
    exportButton.dataset.state = modeState;
    exportButton.title = `Export capability: ${modeState}`;
    exportButton.textContent = `Final export · ${modeState}`;
  }
}

function capabilityState(status) {
  if (status === "supported_locally") return "local_ready";
  if (status === "via_http") return "http_provider";
  return "dry_run_only";
}

function renderThreeD() {
  const integrations = state.three_d_integrations || {};
  const entries = Object.entries(integrations);
  $("#three-d-status").textContent = entries.length
    ? entries.map(([key, item]) =>
      `${item.label || key}: ${item.state || "dry_run_only"}`
    ).join(" · ")
    : "No 3D integrations registered.";

  const visualAssets = state.assets || [];
  const characterAssets = visualAssets.filter((asset) => asset.kind === "character");
  const hunyuanOptions = '<option value="">Add a visual asset first</option>' +
    visualAssets
      .filter((asset) => ["character", "location", "style"].includes(asset.kind))
      .map((asset) => `<option value="${esc(asset.asset_id)}">${esc(asset.metadata?.name || asset.asset_id)}</option>`)
      .join("");
  $("#hunyuan-asset").innerHTML = hunyuanOptions;
  $("#unirig-asset").innerHTML = '<option value="">Add a character asset first</option>' +
    characterAssets
      .map((asset) => `<option value="${esc(asset.asset_id)}">${esc(asset.metadata?.name || asset.asset_id)}</option>`)
      .join("");

  const states = Object.fromEntries(entries.map(([key, item]) => [key, item.state || "dry_run_only"]));
  const buttonStates = {
    "blender-room-run": states.blender_mcp,
    "polyhaven-search": states.polyhaven,
    "hunyuan-run": states.hunyuan_3d,
    "unirig-run": states.unirig,
    "map-run": states.map_anything,
  };
  for (const [id, itemState] of Object.entries(buttonStates)) {
    const button = $(`#${id}`);
    if (!button) continue;
    const safeState = itemState || "dry_run_only";
    button.dataset.state = safeState;
    button.title = `3D capability: ${safeState}`;
    button.textContent = button.textContent.replace(/ · .*$/, "") + ` · ${safeState}`;
  }
}

function renderScenes() {
  const assets = state.assets;
  sceneList.innerHTML = state.project.scenes.map((scene, sceneIndex) => {
    const sceneStates = scene.shots.map(generationStateForShot);
    const sceneState = aggregateCapabilityStates(sceneStates);
    const exportState = renderModeStates[$("#render-profile").value]?.execution_state || "dry_run_only";
    return `
    <article class="scene-card">
      <div class="scene-heading"><span class="scene-index">SC ${String(sceneIndex + 1).padStart(2, "0")}</span>
        <strong>${esc(scene.title)}</strong><span class="scene-desc">${esc(scene.description)}</span>
        <button class="small-button scene-build" data-build-scene="${esc(scene.scene_id)}" data-state="${esc(sceneState)}" title="Generation capability: ${esc(sceneState)}">Generate chapter · ${esc(sceneState)}</button>
        <button class="small-button" data-export-scene="${esc(scene.scene_id)}" data-state="${esc(exportState)}" title="Export capability: ${esc(exportState)}">Export chapter · ${esc(exportState)}</button></div>
      ${scene.shots.map((shot, shotIndex) => shotMarkup(shot, shotIndex, assets)).join("")}
    </article>`;
  }).join("");
}

function aggregateCapabilityStates(states) {
  if (states.length && states.every((item) => item === "local_ready")) return "local_ready";
  if (states.length && states.every((item) => item === "http_provider")) return "http_provider";
  if (states.length && states.every((item) => ["local_ready", "http_provider"].includes(item))) {
    return "http_provider";
  }
  return "dry_run_only";
}

function generationStateForShot(shot) {
  const routing = state.project.provider_settings?.routing || {};
  const provider = routing[shot.mode]
    || routing.default
    || state.project.provider_settings?.video
    || "mock";
  const capability = state.capability_profiles?.[provider]?.modes?.[shot.mode];
  return capability
    ? capabilityState(capability.status)
    : state.provider_templates?.[provider]?.state || "dry_run_only";
}

function shotMarkup(shot, index, assets) {
  const choices = assets.map((asset) => {
    const name = asset.metadata?.name || asset.asset_id;
    const checked = shot.asset_refs.includes(asset.asset_id) ? " selected" : "";
    return `<option value="${esc(asset.asset_id)}"${checked}>${esc(name)}</option>`;
  }).join("");
  const modes = ["text_to_video", "frames_to_video", "references_to_video", "video_to_video", "extend"];
  const routeSettings = state.project.provider_settings?.routing || {};
  const shotState = generationStateForShot(shot);
  const extendCapability = state.capability_profiles?.[routeSettings.extend || routeSettings.default || selectedProvider]?.modes?.extend;
  const extendState = extendCapability
    ? capabilityState(extendCapability.status)
    : state.provider_templates?.[routeSettings.extend || selectedProvider]?.state || "dry_run_only";
  const modeOptions = modes.map((mode) => {
    const selectedProvider = routeSettings[mode] || routeSettings.default || state.project.provider_settings?.video || "mock";
    const capability = state.capability_profiles?.[selectedProvider]?.modes?.[mode];
    const stateLabel = capability?.status?.replaceAll("_", " ") || "status unknown";
    return `<option value="${mode}"${shot.mode === mode ? " selected" : ""}>${mode.replaceAll("_", " ")} · ${esc(stateLabel)}</option>`;
  }).join("");
  const preview = shot.output_uri && !shot.output_uri.startsWith("mock://")
    ? `<video class="shot-preview-video" controls preload="none" src="/api/shots/${encodeURIComponent(shot.shot_id)}/preview"></video>`
    : `<div class="shot-preview"><span>${esc(shot.prompt.slice(0, 90))}</span><span class="preview-tag">${shot.output_uri ? "MOCK URI" : "STORYBOARD"}</span></div>`;
  const continuity = state.continuity_warnings?.[shot.shot_id] || [];
  return `<section class="shot-card" data-shot-id="${esc(shot.shot_id)}">
    <span class="shot-marker"></span>
    <div class="shot-top"><span class="shot-name">Shot ${String(index + 1).padStart(2, "0")}</span>
      <span class="status status-${esc(shot.status)}">${esc(shot.status.replace("_", " "))}</span>
      <span class="shot-duration">${Number(shot.duration_sec).toFixed(1)}s</span></div>
    ${preview}
    <textarea class="shot-prompt" aria-label="Shot prompt">${esc(shot.prompt)}</textarea>
    <div class="shot-parameters">
      <label>Mode <select class="shot-mode">${modeOptions}</select></label>
      <label>Start frame <input class="shot-start-frame" value="${esc(shot.start_frame || "")}" placeholder="URL or local path" /></label>
      <label>End frame <input class="shot-end-frame" value="${esc(shot.end_frame || "")}" placeholder="Optional" /></label>
      <label>Source clip <input class="shot-source-video" value="${esc(shot.source_video || "")}" placeholder="Video URL or path" /></label>
    </div>
    <div class="shot-bottom">
      ${shot.asset_refs.map((id) => {
        const asset = assets.find((item) => item.asset_id === id);
        return asset ? `<span class="asset-chip">${esc(asset.metadata?.name || asset.asset_id)}</span>` : "";
      }).join("")}
      ${assets.length ? `<select class="asset-picker" multiple aria-label="Link assets to shot" title="Ctrl/Cmd-click to select assets">${choices}</select>` : ""}
      ${shot.output_uri ? `<span class="shot-uri" title="${esc(shot.output_uri)}">${esc(shot.output_uri)}</span>` : ""}
      <div class="shot-actions">
        <button class="small-button" data-action="edit" data-state="local_ready" title="local_ready: saves local project edits">Save edit · local_ready</button>
        <button class="small-button regen" data-action="regenerate" data-state="${esc(shotState)}" title="Generate capability: ${esc(shotState)}">↻ Regenerate · ${esc(shotState)}</button>
        <button class="small-button" data-action="variations" data-state="${esc(shotState)}"${shot.status === "locked" ? " disabled title=\"Unlock before generating variations\"" : ` title="Generation capability: ${esc(shotState)}"`}>Multi-seed ×3 · ${esc(shotState)}</button>
        <button class="small-button" data-action="extend" data-state="${esc(extendState)}" title="Extend capability: ${esc(extendState)}">＋ Extend · ${esc(extendState)}</button>
        <button class="small-button ${shot.status === "locked" ? "locked" : ""}" data-action="lock" data-state="local_ready" title="local_ready: updates the project lock state">${shot.status === "locked" ? "Unlock" : "Lock"} · local_ready</button>
      </div>
      ${shot.variants?.length ? `<details class="shot-variants"><summary>Compare ${shot.variants.length} previous variant${shot.variants.length === 1 ? "" : "s"}</summary>
        <div class="variant-row"><b>Current</b><span>${esc(shot.prompt)}</span></div>
        ${shot.variants.map((variant, variantIndex) => `<div class="variant-row"><b>v${variantIndex + 1}</b><span>${esc(variant.prompt)}<small>${esc(variant.status || "draft")} · ${esc(variant.mode || "text_to_video")} · ${variant.audio_cues?.length || 0} audio cues · ${variant.asset_refs?.length || 0} references · seed ${esc(variant.generation_params?.seed ?? "—")}</small>${variant.output_uri && !variant.output_uri.startsWith("mock://") ? `<video class="variant-preview" controls preload="none" src="/api/shots/${encodeURIComponent(shot.shot_id)}/variants/${variantIndex}/preview"></video>` : ""}</span><button data-restore-variant="${variantIndex}" data-state="local_ready" title="local_ready: restores saved shot state">Restore full state · local_ready</button></div>`).join("")}</details>` : ""}
    </div>
    ${continuity.length ? `<div class="continuity-warning" role="alert"><strong>Continuity guard</strong><span>${continuity.map(esc).join(" · ")}</span></div>` : ""}
    ${shot.warnings?.length ? `<div class="continuity-warning" role="status"><strong>Provider fallback</strong><span>${shot.warnings.map((warning) => esc(warning.message)).join(" · ")}</span></div>` : ""}
    ${shot.errors?.length ? `<div class="muted" role="alert">${shot.errors.map((e) => esc(e.message)).join(" · ")}</div>` : ""}
  </section>`;
}

function renderAudio() {
  const cues = state.project.timeline.audio_cues;
  const shots = state.project.scenes.flatMap((scene) => scene.shots);
  const audioState = state.provider_templates?.audio_local?.state || "dry_run_only";
  const shotChoices = '<option value="">Auto by timeline timing</option>' + shots
    .map((shot) => `<option value="${esc(shot.shot_id)}">${esc(shot.shot_id)} · ${esc(shot.prompt.slice(0, 35))}</option>`)
    .join("");
  $("#audio-shot").innerHTML = shotChoices;
  const source = $("#audio-source");
  const assetChoices = '<option value="">No attached media</option>' + state.assets
    .filter((asset) => ["dialogue", "voiceover", "sfx", "music"].includes(asset.kind))
    .map((asset) => `<option value="${esc(asset.asset_id)}">${esc(asset.metadata?.name || asset.asset_id)} · v${asset.version}</option>`)
    .join("");
  source.innerHTML = assetChoices;
  $("#audio-tracks").innerHTML = cues.map((cue) => `
    <div class="audio-track" data-audio-id="${esc(cue.cue_id)}">
      <select class="audio-edit-kind" aria-label="Audio cue type">${["dialogue", "voiceover", "sfx", "music"].map((kind) => `<option${cue.kind === kind ? " selected" : ""}>${kind}</option>`).join("")}</select>
      <input class="audio-edit-text" aria-label="Audio cue label" value="${esc(cue.text || "")}" placeholder="Cue label" />
      <select class="audio-edit-asset" aria-label="Audio source">${assetChoices.replace(`value="${esc(cue.asset_id || "")}"`, `value="${esc(cue.asset_id || "")}" selected`)}</select>
      <select class="audio-edit-shot" aria-label="Linked shot">${shotChoices.replace(`value="${esc(cue.shot_id || "")}"`, `value="${esc(cue.shot_id || "")}" selected`)}</select>
      <input class="audio-edit-start" aria-label="Start seconds" type="number" min="0" step="0.1" value="${Number(cue.start_sec)}" />
      <input class="audio-edit-offset" aria-label="Offset seconds" type="number" min="0" step="0.1" value="${Number(cue.offset_sec)}" />
      <input class="audio-edit-duration" aria-label="Duration seconds" type="number" min="0.1" step="0.1" value="${cue.duration_sec ?? ""}" placeholder="Auto" />
      <input class="audio-edit-gain" aria-label="Gain in dB" type="number" step="0.5" value="${Number(cue.gain_db)}" />
      ${["dialogue", "voiceover", "music"].includes(cue.kind) && cue.text && !cue.asset_id ? `<button class="small-button" data-generate-audio="${esc(cue.cue_id)}" data-state="${esc(audioState)}" title="Audio generation capability: ${esc(audioState)}">Generate local audio · ${esc(audioState)}</button>` : ""}
      <button class="small-button" data-save-audio data-state="local_ready" title="local_ready: saves cue timing and gain">Save · local_ready</button>
      <button class="audio-delete" data-delete-audio="${esc(cue.cue_id)}" data-state="local_ready" aria-label="Delete audio cue · local_ready" title="local_ready: removes the cue">×</button>
    </div>`).join("") || '<div class="muted">Dialogue, voiceover, effects and music cues will appear here.</div>';
}

function renderTimeline() {
  const shots = state.project.timeline.shot_order.map((id) => state.project.scenes.flatMap((scene) => scene.shots).find((shot) => shot.shot_id === id)).filter(Boolean);
  const row = (items, kind) => `<div class="timeline-row">${items.map((item) => {
    const title = kind === "video" ? item.prompt : item.text || item.kind;
    const width = Math.max(80, Math.min(230, Number(item.duration_sec || 4) * 28));
    const variant = kind === "video" ? "" : item.kind === "music" ? " music" : " audio";
    const start = kind === "video" ? 0 : Number(item.start_sec || 0) + Number(item.offset_sec || 0);
    const offset = Math.min(1200, Math.max(0, start * 28));
    return `<div class="timeline-clip${variant}" style="width:${width}px;margin-left:${offset}px" title="${esc(title)}">${esc(title.slice(0, 40))}</div>`;
  }).join("")}</div>`;
  const cues = state.project.timeline.audio_cues;
  $("#timeline-ruler").innerHTML = [
    row(shots, "video"),
    row(cues.filter((cue) => cue.kind === "dialogue"), "dialogue"),
    row(cues.filter((cue) => cue.kind === "voiceover"), "voiceover"),
    row(cues.filter((cue) => cue.kind === "sfx"), "sfx"),
    row(cues.filter((cue) => cue.kind === "music"), "music"),
  ].join("");
  const videoDuration = shots.reduce((total, shot) => total + Number(shot.duration_sec), 0);
  const audioDuration = cues.reduce(
    (total, cue) => Math.max(total, Number(cue.start_sec) + Number(cue.offset_sec) + Number(cue.duration_sec || 0)),
    0,
  );
  const seconds = Math.max(videoDuration, audioDuration);
  $("#timeline-duration").textContent = `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

$("#scenario-toggle").addEventListener("click", () => $("#scenario-editor").classList.toggle("hidden"));
$("#empty-create").addEventListener("click", () => {
  $("#scenario-editor").classList.remove("hidden");
  $("#scenario-text").focus();
});
$("#scenario-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  setBusy(true);
  try {
    const sourceType = $("#scenario-format").value;
    const body = {
      scenario: $("#scenario-text").value,
      source_type: sourceType,
      title: $("#scenario-title").value || null,
    };
    if (sourceType === "image" || sourceType === "ollama") {
      const image = $("#scenario-image").files[0];
      if (sourceType === "image" && !image) throw new Error("Choose a reference image.");
      if (image) {
        if (image.size > 5_000_000) throw new Error("Reference image must be 5 MB or smaller.");
        body.mime_type = image.type;
        body.data_base64 = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
          reader.onerror = () => reject(new Error("Could not read the selected image."));
          reader.readAsDataURL(image);
        });
      }
      if (sourceType === "image") {
        body.scenario = $("#scenario-text").value || "Extend this reference image into a cinematic sequence.";
      }
    }
    const endpoint = sourceType === "ollama" ? "/api/director/generate" : "/api/project";
    const result = await mutate(endpoint, "POST", body);
    $("#scenario-editor").classList.add("hidden");
    notify(`Scenario created · ${result.build.generated.length} shots generated`);
  } catch (error) { notify(error.message, true); }
  finally { setBusy(false); }
});

$("#scenario-format").addEventListener("change", () => {
  const imageMode = $("#scenario-format").value === "image";
  const ollamaMode = $("#scenario-format").value === "ollama";
  $("#scenario-image-wrap").classList.toggle("hidden", !imageMode && !ollamaMode);
  $("#scenario-text").classList.toggle("hidden", imageMode);
  $("#scenario-image-wrap").firstChild.textContent = ollamaMode ? "Optional vision reference" : "Reference image";
  $("#scenario-submit").textContent = imageMode ? "Create from image" : ollamaMode ? "Write with Ollama" : "Create & generate";
});

$("#add-asset-toggle").addEventListener("click", () => {
  $("#asset-form-wrap").classList.toggle("hidden");
  $("#asset-form").elements.name.focus();
});
$("#asset-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(event.currentTarget);
  const form = Object.fromEntries(formData);
  try {
    const views = {};
    const mimeTypes = {};
    for (const name of ["front", "side", "expressions", "outfits"]) {
      const image = formData.get(`image_${name}`);
      delete form[`image_${name}`];
      if (!image?.size) continue;
      if (image.size > 5_000_000) throw new Error("Each reference image must be 5 MB or smaller.");
      views[name] = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(",", 2)[1]);
        reader.onerror = () => reject(new Error(`Could not read the ${name} reference image.`));
        reader.readAsDataURL(image);
      });
      mimeTypes[name] = image.type;
    }
    if (Object.keys(views).length) {
      form.views_base64 = views;
      form.view_mime_types = mimeTypes;
    }
    await mutate("/api/assets", "POST", form);
    event.currentTarget.reset();
    $("#asset-form-wrap").classList.add("hidden");
  } catch (error) { notify(error.message, true); }
});

sceneList.addEventListener("click", async (event) => {
  const exportChapter = event.target.closest("[data-export-scene]");
  if (exportChapter) {
    partialSceneId = exportChapter.dataset.exportScene;
    $("#render-plan").textContent = JSON.stringify(state.render_plan, null, 2);
    $("#render-status").textContent = "Chapter export selected";
    $("#export-dialog").showModal();
    return;
  }
  const chapterButton = event.target.closest("[data-build-scene]");
  if (chapterButton) {
    setBusy(true);
    try {
      const result = await mutate(`/api/scenes/${encodeURIComponent(chapterButton.dataset.buildScene)}/build`, "POST", {});
      notify(`Chapter complete · ${result.build.generated.length} generated`);
    } catch (error) { notify(error.message, true); }
    finally { setBusy(false); }
    return;
  }
  const restore = event.target.closest("[data-restore-variant]");
  if (restore) {
    const card = restore.closest("[data-shot-id]");
    try {
      await mutate(
        `/api/shots/${encodeURIComponent(card.dataset.shotId)}/restore/${encodeURIComponent(restore.dataset.restoreVariant)}`,
        "POST",
        {},
      );
    } catch (error) { notify(error.message, true); }
    return;
  }
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const card = button.closest("[data-shot-id]");
  const shotId = card.dataset.shotId;
  const action = button.dataset.action;
  try {
    if (action === "edit") {
      const selected = [...card.querySelector(".asset-picker")?.selectedOptions || []].map((option) => option.value);
      await mutate(`/api/shots/${encodeURIComponent(shotId)}/patch`, "POST", {
        prompt: card.querySelector(".shot-prompt").value,
        mode: card.querySelector(".shot-mode").value,
        start_frame: card.querySelector(".shot-start-frame").value || null,
        end_frame: card.querySelector(".shot-end-frame").value || null,
        source_video: card.querySelector(".shot-source-video").value || null,
        ...(state.assets.length ? { asset_refs: selected } : {}),
      });
    } else if (action === "regenerate") {
      setBusy(true);
      await mutate(`/api/shots/${encodeURIComponent(shotId)}/regenerate`, "POST", {});
    } else if (action === "variations") {
      const count = Number(prompt("Generate how many seeded variations? (1–8)", "3"));
      if (!Number.isInteger(count) || count < 1 || count > 8) return;
      setBusy(true);
      const result = await mutate(`/api/shots/${encodeURIComponent(shotId)}/variations`, "POST", { count });
      notify(`${result.variations.filter((item) => item.ok).length}/${result.variations.length} variations generated`);
    } else if (action === "extend") {
      const seconds = Number(prompt("Extend this shot by how many seconds?", "2"));
      if (!Number.isFinite(seconds) || seconds <= 0) return;
      setBusy(true);
      await mutate(`/api/shots/${encodeURIComponent(shotId)}/extend`, "POST", { seconds });
    } else if (action === "lock") {
      const current = state.project.scenes.flatMap((scene) => scene.shots).find((shot) => shot.shot_id === shotId);
      await mutate(`/api/shots/${encodeURIComponent(shotId)}/lock`, "POST", { locked: current.status !== "locked" });
    }
  } catch (error) { notify(error.message, true); }
  finally { setBusy(false); }
});

$("#asset-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-delete-asset]");
  if (!button || !confirm("Remove this asset from the project?")) return;
  try { await mutate(`/api/assets/${encodeURIComponent(button.dataset.deleteAsset)}`, "DELETE"); }
  catch (error) { notify(error.message, true); }
});
$("#add-audio-toggle").addEventListener("click", () => $("#audio-form").classList.toggle("hidden"));
$("#audio-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.currentTarget));
  if (!data.asset_id) data.asset_id = null;
  if (!data.shot_id) data.shot_id = null;
  for (const key of ["start_sec", "offset_sec", "duration_sec", "gain_db"]) {
    data[key] = data[key] === "" ? null : Number(data[key]);
  }
  try {
    await mutate("/api/audio", "POST", data);
    event.currentTarget.reset();
    event.currentTarget.elements.start_sec.value = "0";
    event.currentTarget.elements.offset_sec.value = "0";
    event.currentTarget.elements.gain_db.value = "0";
    $("#audio-form").classList.add("hidden");
  } catch (error) { notify(error.message, true); }
});
$("#audio-tracks").addEventListener("click", async (event) => {
  const generate = event.target.closest("[data-generate-audio]");
  if (generate) {
    setBusy(true);
    try {
      await mutate(`/api/audio/${encodeURIComponent(generate.dataset.generateAudio)}/generate`, "POST", {});
    } catch (error) { notify(error.message, true); }
    finally { setBusy(false); }
    return;
  }
  const save = event.target.closest("[data-save-audio]");
  if (save) {
    const row = save.closest("[data-audio-id]");
    const number = (selector) => {
      const value = row.querySelector(selector).value;
      return value === "" ? null : Number(value);
    };
    try {
      await mutate(`/api/audio/${encodeURIComponent(row.dataset.audioId)}/patch`, "POST", {
        kind: row.querySelector(".audio-edit-kind").value,
        text: row.querySelector(".audio-edit-text").value,
        asset_id: row.querySelector(".audio-edit-asset").value || null,
        shot_id: row.querySelector(".audio-edit-shot").value || null,
        start_sec: number(".audio-edit-start"),
        offset_sec: number(".audio-edit-offset"),
        duration_sec: number(".audio-edit-duration"),
        gain_db: number(".audio-edit-gain"),
      });
    } catch (error) { notify(error.message, true); }
    return;
  }
  const button = event.target.closest("[data-delete-audio]");
  if (button) try { await mutate(`/api/audio/${encodeURIComponent(button.dataset.deleteAudio)}`, "DELETE"); } catch (error) { notify(error.message, true); }
});

let exportSave;
function queueExportSave() {
  clearTimeout(exportSave);
  exportSave = setTimeout(async () => {
    try {
      await mutate("/api/export", "POST", {
        aspect_ratio: $("#export-aspect").value,
        fps: Number($("#fps").value),
        upscale: $("#upscale").value,
        resolution: Number($("#resolution").value),
        render_profile: $("#render-profile").value,
        output_path: $("#output-path").value,
      });
      $("#render-plan").textContent = JSON.stringify(state.render_plan, null, 2);
      $("#aspect-ratio").value = $("#export-aspect").value;
    } catch (error) { notify(error.message, true); }
  }, 200);
}
$("#aspect-ratio").addEventListener("change", () => {
  $("#export-aspect").value = $("#aspect-ratio").value;
  queueExportSave();
});
$("#fps").addEventListener("change", queueExportSave);
$("#export-aspect").addEventListener("change", () => {
  $("#aspect-ratio").value = $("#export-aspect").value;
  queueExportSave();
});
$("#upscale").addEventListener("change", queueExportSave);
$("#resolution").addEventListener("change", () => {
  const resolutionMode = {
    720: "draft_720p",
    1080: "cinema_1080p",
    2160: "cinema_4k",
    4320: "master_8k",
  };
  $("#render-profile").value = resolutionMode[Number($("#resolution").value)] || "cinema_1080p";
  renderModeControls();
  queueExportSave();
});
$("#render-profile").addEventListener("change", () => {
  $("#resolution").value = String(renderDimensions[$("#render-profile").value] || 1080);
  renderModeControls();
  queueExportSave();
});
$("#export-button").addEventListener("click", () => {
  partialSceneId = null;
  $("#render-plan").textContent = JSON.stringify(state.render_plan, null, 2);
  $("#export-dialog").showModal();
});
$("#close-export").addEventListener("click", () => $("#export-dialog").close());
$("#export-dialog").addEventListener("close", () => {
  $("#download-plan").href = "/api/render-plan/download";
  $("#download-command").href = "/api/render-plan/script";
});
$("#validate-button").addEventListener("click", async () => {
  try {
    const result = await request("/api/validate");
    notify(result.valid ? "Project structure looks good" : result.errors.join("; "), !result.valid);
  } catch (error) {
    notify(error.message, true);
  }
});

$("#generate-all").addEventListener("click", async () => {
  setBusy(true);
  try {
    const build = await request("/api/project/build", { method: "POST", body: "{}" });
    await refresh();
    if (build.build.failed.length) {
      throw new Error(`${build.build.failed.length} shot(s) failed generation. Review shot errors before rendering.`);
    }
    const profile = $("#render-profile").value || state.project.export.render_profile || "draft_720p";
    const fps = Number($("#fps").value);
    await request("/api/export", {
      method: "POST",
      body: JSON.stringify({
        render_profile: profile,
        resolution: renderDimensions[profile] || 720,
        fps,
        aspect_ratio: $("#export-aspect").value,
        output_path: $("#output-path").value || state.project.export.output_path,
      }),
    });
    const validation = await request("/api/render/validate", {
      method: "POST",
      body: JSON.stringify({ profile }),
    });
    if (!validation.valid) {
      throw new Error(`Generation finished, but rendering is not ready: ${validation.errors.join(" · ")}`);
    }
    const job = await request("/api/render-jobs", {
      method: "POST",
      body: JSON.stringify({
        profile,
        render_mode: profile,
        fps,
        output_path: state.project.export.output_path || undefined,
      }),
    });
    renderJob([job]);
    notify(`${build.build.generated.length} shots prepared · render queued`);
  } catch (error) {
    notify(error.message, true);
  }
  finally { setBusy(false); }
});

$("#style-preset").addEventListener("change", () => {
  $("#style-custom-name").value = "";
  const preset = state.styles[$("#style-preset").value];
  if (!preset) return;
  $("#style-palette").value = preset.palette.join(", ");
  $("#style-grading").value = preset.color_grading;
  $("#style-lighting").value = preset.lighting;
  $("#style-texture").value = preset.texture;
  $("#contrast").value = preset.contrast;
  $("#intensity").value = preset.visual_intensity;
  $("#grain").value = preset.grain || 0;
  $("#brush").value = preset.brush_strength || 0;
  $("#motion-fps").value = String(preset.motion_fps || 24);
  $("#stroke-width").value = preset.stroke_width || 0;
  $("#cel-shading").checked = Boolean(preset.cel_shading);
  $("#screentone").value = preset.screentone || 0;
  $("#camera-motion").value = preset.camera_motion;
  $("#transition").value = preset.transition;
  for (const id of ["contrast", "intensity", "grain", "brush", "screentone"]) {
    $(`#${id}-value`).textContent = $(`#${id}`).value;
  }
});
for (const id of ["contrast", "intensity", "grain", "brush", "motion-speed", "playback-speed", "shake", "dof", "screentone"]) {
  $(`#${id}`).addEventListener("input", (event) => {
    $(`#${id}-value`).textContent = event.target.value;
  });
}
$("#style-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.currentTarget));
  data.name = $("#style-custom-name").value.trim() || data.name;
  data.palette = data.palette.split(",").map((color) => color.trim()).filter(Boolean);
  data.motion_fps = Number(data.motion_fps);
  data.stroke_width = Number(data.stroke_width);
  data.cel_shading = $("#cel-shading").checked;
  for (const key of ["contrast", "visual_intensity", "grain", "brush_strength", "motion_speed", "playback_speed", "camera_shake", "depth_of_field", "screentone"]) {
    data[key] = Number(data[key]);
  }
  try { await mutate("/api/style", "POST", data); }
  catch (error) { notify(error.message, true); }
});
$("#provider-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.currentTarget));
  data.routing = {
    default: $("#route-default").value,
    text_to_video: $("#route-text").value,
    frames_to_video: $("#route-frames").value,
    references_to_video: $("#route-references").value,
    video_to_video: $("#route-video").value,
    extend: $("#route-extend").value,
  };
  try { await mutate("/api/providers", "POST", data); }
  catch (error) { notify(error.message, true); }
});

$("#blender-room-run").addEventListener("click", async () => {
  try {
    const result = await mutate("/api/3d/blender/room", "POST", {
      room: {
        name: $("#blender-room-name").value.trim() || "Untitled room",
        dimensions: [8, 5, 6],
        wall_thickness: 0.2,
        units: "meters",
      },
    });
    notify(`${result.status} · ${result.state} · job ${result.job_id}`);
  } catch (error) { notify(error.message, true); }
});

$("#polyhaven-search").addEventListener("click", async () => {
  try {
    const result = await mutate("/api/3d/polyhaven/search", "POST", {
      query: $("#polyhaven-query").value,
      asset_type: $("#polyhaven-type").value,
    });
    const assets = result.assets || [];
    $("#polyhaven-results").innerHTML = assets.length
      ? assets.slice(0, 20).map((asset) =>
        `<button class="small-button polyhaven-download" data-polyhaven-id="${esc(asset.asset_id)}" data-polyhaven-type="${esc($("#polyhaven-type").value)}" data-state="${esc(result.state)}">${esc(asset.asset_id)} · ${esc(result.state)}</button>`
      ).join("")
      : `No assets found · ${result.state || "dry_run_only"}${result.error ? ` · ${esc(result.error)}` : ""}`;
  } catch (error) { notify(error.message, true); }
});

$("#polyhaven-results").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-polyhaven-id]");
  if (!button) return;
  try {
    const result = await mutate("/api/3d/polyhaven/download", "POST", {
      asset_id: button.dataset.polyhavenId,
      asset_type: button.dataset.polyhavenType,
      resolution: button.dataset.polyhavenType === "models" ? "original" : "1k",
      format: button.dataset.polyhavenType === "models" ? "blend" : "jpg",
    });
    notify(result.ok
      ? `Cached ${result.asset_id} · ${result.bytes} bytes · ${result.state}`
      : `${result.error} · ${result.state}`,
      !result.ok);
  } catch (error) { notify(error.message, true); }
});

$("#hunyuan-run").addEventListener("click", async () => {
  try {
    if (!$("#hunyuan-asset").value) throw new Error("Select a local character, location or style asset.");
    const result = await mutate("/api/3d/hunyuan3d/image-to-3d", "POST", {
      asset_id: $("#hunyuan-asset").value,
      prompt: $("#hunyuan-prompt").value,
    });
    notify(`${result.result.status} · ${result.result.state} · job ${result.result.job_id}`, !result.result.ok);
  } catch (error) { notify(error.message, true); }
});

$("#unirig-run").addEventListener("click", async () => {
  try {
    if (!$("#unirig-asset").value) throw new Error("Select a character asset.");
    if (!$("#unirig-model").value.trim()) throw new Error("Enter a workspace-local 3D model path.");
    const result = await mutate("/api/3d/unirig/auto-rig", "POST", {
      asset_id: $("#unirig-asset").value,
      model_path: $("#unirig-model").value.trim(),
      rig_type: $("#unirig-type").value,
    });
    notify(`${result.result.status} · ${result.result.state} · job ${result.result.job_id}`, !result.result.ok);
  } catch (error) { notify(error.message, true); }
});

$("#map-run").addEventListener("click", async () => {
  try {
    const assetIds = $("#map-assets").value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    if (assetIds.length < 2) throw new Error("Enter at least two visual asset IDs.");
    const result = await mutate("/api/3d/map-anything/reconstruct", "POST", {
      asset_ids: assetIds,
      unit: $("#map-unit").value,
    });
    notify(`${result.status} · ${result.state} · valid ${result.validation_report.valid}`, !result.ok);
  } catch (error) { notify(error.message, true); }
});

$("#health-check").addEventListener("click", async () => {
  const target = $("#health-status");
  target.textContent = "Checking local services…";
  try {
    const health = await refreshServiceStatus();
    renderServiceBadges(health);
    if (health.three_d_integrations && state) {
      state.three_d_integrations = Object.fromEntries(
        Object.entries(health.three_d_integrations).map(([key, item]) => [
          key,
          {
            label: item.label,
            state: item.state || "dry_run_only",
            note: item.error || item.status || "",
          },
        ]),
      );
      renderThreeD();
    }
    const labels = {
      ollama: health.ollama.status === "online"
        ? `Ollama online · ${health.ollama.model}${health.ollama.model_available ? "" : " (model missing)"}`
        : "Ollama offline",
      comfyui: health.comfyui.status === "online"
        ? `ComfyUI online${health.comfyui.workflow_configured ? "" : " · workflow not set"}${health.comfyui.input_mapping_configured ? "" : " · input mapping not set"}`
        : "ComfyUI offline",
      kling: health.kling?.status === "ready"
        ? "Kling HTTP ready"
        : health.kling?.status === "configured_unreachable"
          ? "Kling configured but unreachable"
          : "Kling dry-run only",
      ffmpeg: health.ffmpeg.status === "ready" ? "FFmpeg installed" : "FFmpeg missing",
      tts: health.tts.status === "ready" ? "TTS ready" : `TTS ${health.tts.status}`,
      music: health.music.status === "ready" ? "Music service ready" : `Music ${health.music.status}`,
    };
    const threeDLabels = Object.entries(health.three_d_integrations || {}).map(
      ([key, service]) => {
        const label = service.label || key;
        const state = service.state || "dry_run_only";
        const status = service.status || "not checked";
        return `${label} ${status} · ${state}`;
      },
    );
    target.textContent = [...Object.values(labels), ...threeDLabels].join(" · ");
    target.classList.toggle(
      "health-warning",
      [...Object.values(labels), ...threeDLabels].some((item) =>
        /offline|missing|not set|not_configured|unreachable|dry_run_only/.test(item),
      ),
    );
  } catch (error) {
    target.textContent = error.message;
    target.classList.add("health-warning");
  }
});

$("#run-render").addEventListener("click", async () => {
  const dryRun = $("#render-mode").value === "true";
  const profile = $("#render-profile").value;
  const fps = Number($("#fps").value);
  const resolution = renderDimensions[profile] || Number($("#resolution").value);
  $("#render-status").textContent = dryRun ? "Preparing a dry-run render plan…" : "Checking render inputs…";
  try {
    await request("/api/export", {
      method: "POST",
      body: JSON.stringify({
        aspect_ratio: $("#export-aspect").value,
        fps,
        resolution,
        upscale: $("#upscale").value,
        output_path: $("#output-path").value,
        render_profile: profile,
      }),
    });
    if (!dryRun) {
      const validation = await request("/api/render/validate", {
        method: "POST",
        body: JSON.stringify({ profile }),
      });
      if (!validation.valid) {
        throw new Error(validation.errors.join(" · "));
      }
      const job = await request("/api/render-jobs", {
        method: "POST",
        body: JSON.stringify({
          profile,
          render_mode: profile,
          fps,
          output_path: partialSceneId ? undefined : $("#output-path").value || undefined,
          scene_id: partialSceneId,
        }),
      });
      $("#render-status").textContent = `Queued render job ${job.job_id}`;
      $("#export-dialog").close();
      renderJob([job]);
      notify(partialSceneId ? "Chapter render queued" : "Full film render queued");
      partialSceneId = null;
      return;
    }
    setBusy(true);
    const result = await request("/api/export/render", {
      method: "POST",
      body: JSON.stringify({
        dry_run: true,
        output_path: $("#output-path").value,
        aspect_ratio: $("#export-aspect").value,
        fps,
        resolution,
        upscale: $("#upscale").value,
        scene_id: partialSceneId,
      }),
    });
    await refresh();
    $("#render-plan").textContent = JSON.stringify(result.plan || state.render_plan, null, 2);
    $("#render-status").textContent = result.ok
      ? (result.dry_run ? `Dry run ready · ffmpeg ${result.ffmpeg_found ? "available" : "not installed"}` : `Export finished · ${result.output_path}`)
      : `${result.reason} · downloadable plan is ready`;
    $("#render-message").textContent = result.ok
      ? (result.dry_run ? "No media was rendered in dry-run mode." : result.stderr_tail || "Render completed.")
      : `${result.fallback || "Resolve the listed media inputs first."}${result.missing_inputs?.length ? ` Missing: ${result.missing_inputs.join(", ")}` : ""}`;
    if (result.ok && !result.dry_run) {
      $("#render-preview").src = `/api/rendered-video?${Date.now()}`;
      $("#render-preview").classList.remove("hidden");
    } else {
      $("#render-preview").classList.add("hidden");
    }
    notify(result.ok ? "Export operation completed" : "Render fell back to the downloadable plan", !result.ok && !result.dry_run);
  } catch (error) {
    $("#render-status").textContent = error.message;
    notify(error.message, true);
  } finally {
    setBusy(false);
    partialSceneId = null;
  }
});

refresh().catch((error) => {
  $("#project-title").textContent = "Studio unavailable";
  notify(error.message, true);
});
refreshServiceStatus().catch((error) => {
  $("#health-status").textContent = error.message;
  $("#health-status").classList.add("health-warning");
});
