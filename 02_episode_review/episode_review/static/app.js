(() => {
  "use strict";

  // This file keeps navigation/playback state and unsaved drafts in the browser.
  // Durable records belong to the pipeline: saves send expected_revision and
  // replace local saved state only after the server returns the new revision.
  // loadGeneration guards late episode/request responses; audioGeneration
  // separately invalidates recorder callbacks after cancel or navigation.
  // See docs/code-walkthrough.md for the save, playback, and evidence call paths.

  // Named browser entry; also useful for automated/hosted UI smoke checks.
  let started = false;
  window.createApp = function createApp() {
    if (started) return;
    started = true;
    // The recording selector remains available above the footage on small
    // screens; keep the full index accessible without pushing the video away.
    if (window.innerWidth <= 760) $("recording-index").open = false;
    bindEvents();
    updateAudioUi();
    loadEpisodes();
  };

  const $ = (id) => document.getElementById(id);

  const state = {
    episodes: [],
    episodeKey: null,
    bundle: null,
    records: [],
    cameras: [],
    cameraIndex: 0,
    episodeTime: 0,
    duration: null,
    playing: false,
    validation: null,
    findings: [],
    selectedFinding: null,
    findingDirty: false,
    instruction: null,
    label: null,
    audioGeneration: 0,
    audio: {
      recorder: null,
      stream: null,
      chunks: [],
      blob: null,
      mime: null,
      mediaId: null,
      contentType: null,
      url: null,
      duration: null,
      dirty: false,
      discardOnStop: false,
      previous: null,
    },
    errorDirty: false,
    errorRecordId: null,
    conflict: null,
    pendingNav: null,
    loadGeneration: 0,
    lastExport: null,
    lastHarness: null,
    faultResult: null,
    reopenedExport: null,
    exportIds: [],
  };

  const PHASE_ORDER = ["approach", "grasp", "lift", "transport", "place", "release", "retreat", "recover", "other"];
  // Keep the plots on the same documented design tokens as the HTML.
  const theme = getComputedStyle(document.documentElement);
  const themeValue = (name) => theme.getPropertyValue(name).trim();
  const TRACE_COLORS = [1, 2, 3, 4].map((index) => themeValue(`--trace-${index}`));
  const CHART_THEME = {
    paper: themeValue("--paper"),
    ink: themeValue("--ink"),
    muted: themeValue("--muted"),
    line: themeValue("--line"),
    accent: themeValue("--accent"),
    font: `${themeValue("--text-xs")} ${themeValue("--font-sans")}`,
    mono: `${themeValue("--text-xs")} ${themeValue("--font-mono")}`,
  };

  // ---------------------------------------------------------------- helpers
  function esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function safeId(value) {
    return String(value ?? "unknown").replace(/[^A-Za-z0-9._-]+/g, "-").slice(0, 80) || "unknown";
  }

  function num(value) {
    if (value === null || value === undefined || value === "") return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }

  function fmt(value, digits = 2) {
    const parsed = num(value);
    return parsed === null ? "unknown" : parsed.toFixed(digits);
  }

  function deepCopy(value) {
    return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
  }

  function nowId(prefix) {
    return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
  }

  function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
  }

  function reviewClass(reviewState) {
    return ["approved", "unreviewed", "rejected"].includes(reviewState) ? reviewState : "unreviewed";
  }

  function statusClass(value) {
    const text = String(value ?? "").toLowerCase();
    if (["pass", "evaluated", "valid", "eligible", "success"].includes(text)) return "state-pass";
    if (["warn", "warning", "needs_review", "undecided", "inconclusive"].includes(text)) return "state-warn";
    if (["fail", "rejected", "blocked", "error"].includes(text)) return "state-fail";
    return "state-skipped";
  }

  function setMessage(text, kind = "good", timeout = 7000) {
    const box = $("global-message");
    box.textContent = text;
    box.className = `message ${kind}`;
    if (timeout) {
      window.clearTimeout(setMessage.timer);
      setMessage.timer = window.setTimeout(() => box.classList.add("hidden"), timeout);
    }
  }

  function setConnection(text, kind = "neutral") {
    const badge = $("connection-status");
    badge.textContent = text;
    badge.className = `badge badge-${kind}`;
  }

  function apiErrorFrom(status, payload) {
    const error = payload && payload.error ? payload.error : null;
    const err = new Error(error?.message || `HTTP ${status}`);
    err.status = status;
    err.code = error?.code || "http_error";
    err.details = error?.details || {};
    return err;
  }

  async function requestJson(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    const init = { method: options.method || "GET", headers };
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }
    const response = await fetch(path, init);
    const contentType = response.headers.get("content-type") || "";
    let payload = null;
    if (contentType.includes("application/json")) {
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
    } else {
      payload = await response.text();
    }
    if (!response.ok) throw apiErrorFrom(response.status, payload);
    return payload;
  }

  const API = {
    get: (path) => requestJson(path),
    put: (path, body) => requestJson(path, { method: "PUT", body }),
    post: (path, body) => requestJson(path, { method: "POST", body }),
    async uploadAudio(episodeKey, blob, mime) {
      const form = new FormData();
      const extension = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : mime.includes("wav") ? "wav" : "webm";
      form.append("file", blob, `clip.${extension}`);
      const response = await fetch(`/api/episodes/${encodeURIComponent(episodeKey)}/audio`, {
        method: "POST",
        body: form,
      });
      let payload = null;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      if (!response.ok) throw apiErrorFrom(response.status, payload);
      return payload;
    },
  };

  function episodePathFor(key, suffix = "") {
    return `/api/episodes/${encodeURIComponent(key || "")}${suffix}`;
  }

  function episodePath(suffix = "") {
    return episodePathFor(state.episodeKey, suffix);
  }

  function requireEpisode(statusId) {
    if (state.episodeKey && state.bundle) return true;
    if (statusId) $(statusId).textContent = "Open an episode first.";
    return false;
  }

  // ---------------------------------------------------------------- loading
  async function loadEpisodes() {
    setConnection("loading", "neutral");
    try {
      state.episodes = await API.get("/api/episodes");
      renderEpisodeList();
      populateEpisodeSelect();
      setConnection("local", "good");
      if (!state.episodeKey && state.episodes.length) {
        await loadEpisode(state.episodes[0].episode_key);
      }
    } catch (error) {
      setConnection("offline", "bad");
      setMessage(`Could not load episodes: ${error.message}`, "error", 0);
    }
  }

  async function loadEpisode(key) {
    stopCaptureOnLeave();
    const generation = ++state.loadGeneration;
    $("episode-video").pause();
    state.playing = false;
    updateTransport();
    setConnection("loading", "neutral");
    try {
      const [bundle, records] = await Promise.all([
        API.get(`/api/episodes/${encodeURIComponent(key)}`),
        API.get(`/api/episodes/${encodeURIComponent(key)}/records`),
      ]);
      if (generation !== state.loadGeneration) return;
      state.episodeKey = key;
      state.bundle = bundle;
      state.records = records;
      state.cameras = Array.isArray(bundle.cameras) ? bundle.cameras : [];
      state.cameraIndex = 0;
      state.episodeTime = 0;
      state.duration = num(bundle.duration_s);
      state.validation = latestValidation(records);
      state.selectedFinding = null;
      state.findingDirty = false;
      state.findings = [];
      state.lastExport = null;
      state.lastHarness = null;
      state.faultResult = null;
      state.reopenedExport = null;
      $("export-id-input").value = "";
      state.errorDirty = false;
      state.instruction = buildInstructionDraft(bundle, records);
      state.label = emptyLabelDraft();
      resetAudio();
      newLabel();
      resetErrorForm();
      clearConflict();
      renderEpisodeList();
      populateEpisodeSelect();
      renderAll();
      loadCamera(0, false);
      setConnection("local", "good");
    } catch (error) {
      if (generation !== state.loadGeneration) return;
      populateEpisodeSelect();
      setConnection("error", "bad");
      setMessage(`Could not open episode: ${error.message}. The previously loaded episode remains selected.`, "error", 0);
    }
  }

  function latestValidation(records) {
    const reports = records.filter((record) => record.kind === "validation_report");
    return reports.length ? reports[reports.length - 1].payload : null;
  }

  function buildInstructionDraft(bundle, records) {
    const task = bundle.task || {};
    const record = records.find(
      (item) => item.kind === "annotation" && item.payload?.annotation_kind === "instruction",
    );
    const text = record ? record.payload.text : task.text || "";
    const taskId =
      record?.payload?.task_id ||
      task.task_id ||
      `project-task-${safeId(bundle.episode_key)}`;
    const instructionId =
      record?.payload?.instruction_id ||
      task.instruction_id ||
      `${taskId}-instruction`;
    const instructionRevision =
      record?.payload?.instruction_revision ??
      task.instruction_revision ??
      1;
    return {
      recordId: record ? record.record_id : `ann-instruction-${safeId(task.instruction_id || bundle.episode_key)}`,
      revision: record ? record.revision : 0,
      savedText: text,
      draftText: text,
      savedPayload: record ? deepCopy(record.payload) : null,
      author: record?.payload?.author || "local-reviewer",
      reviewer: record?.payload?.reviewer || null,
      taskId,
      instructionId,
      instructionRevision,
      dirty: false,
    };
  }

  function projectTaskIdValue() {
    return ($("project-task-id")?.value || "").trim() || null;
  }

  function projectInstructionIdValue() {
    return ($("project-instruction-id")?.value || "").trim() || null;
  }

  function emptyLabelDraft() {
    return { recordId: null, revision: 0, saved: null, dirty: false, author: "local-reviewer" };
  }

  function currentLabelContent() {
    const kind = $("label-kind").value;
    const start = num($("label-start").value);
    const end = num($("label-end").value);
    const task = state.bundle?.task || {};
    const saved = state.label?.saved || {};
    return {
      annotation_kind: kind,
      interval: start !== null && end !== null ? { start_s: start, end_s: end } : null,
      text: $("label-text").value.trim(),
      phase: kind === "action_segment" ? $("label-phase").value || null : null,
      meaning: $("label-meaning").value || null,
      outcome: $("label-outcome").value || "unknown",
      task_id: projectTaskIdValue() ?? saved.task_id ?? task.task_id ?? null,
      instruction_id:
        projectInstructionIdValue() ?? saved.instruction_id ?? task.instruction_id ?? null,
      instruction_revision:
        state.instruction?.instructionRevision ??
        saved.instruction_revision ??
        task.instruction_revision ??
        null,
      audio_ref: state.audio.mediaId || null,
      capture_context: saved.capture_context || "post_hoc",
      plan_step_ref: saved.plan_step_ref ?? null,
    };
  }

  function hasLabelChanges() {
    const label = state.label;
    if (!label) return false;
    if (!label.saved) return Boolean(label.dirty || state.audio.blob);
    if (state.audio.blob) return true;
    const current = currentLabelContent();
    const saved = label.saved;
    const same = (left, right) => (left ?? null) === (right ?? null);
    if (current.annotation_kind !== saved.annotation_kind) return true;
    if (current.text !== String(saved.text || "").trim()) return true;
    const currentInterval = current.interval;
    const savedInterval = saved.interval || null;
    if ((currentInterval === null) !== (savedInterval === null)) return true;
    if (
      currentInterval &&
      savedInterval &&
      (!same(currentInterval.start_s, savedInterval.start_s) ||
        !same(currentInterval.end_s, savedInterval.end_s))
    ) {
      return true;
    }
    for (const field of (
      "phase meaning outcome task_id instruction_id instruction_revision audio_ref capture_context plan_step_ref".split(" ")
    )) {
      if (!same(current[field], saved[field])) return true;
    }
    return false;
  }

  function labelHasUnsaved() {
    return Boolean(state.label && hasLabelChanges());
  }

  // ---------------------------------------------------------------- rendering
  function renderAll() {
    renderMeta();
    renderContract();
    renderSimulationMeta();
    renderCameras();
    renderInstruction();
    renderIdentity();
    renderLabels();
    renderLabelState();
    renderErrors();
    renderValidation();
    renderFaultResult(state.faultResult);
    renderExportResult(state.lastExport, Boolean(state.lastExport?.export_id));
    renderReopenedExport(state.reopenedExport);
    renderHarnessOptions();
    renderHarnessResult(state.lastHarness);
    $("export-status").textContent = "No export preview or export in this session.";
    $("reopen-status").textContent = "No archived export reopened in this session.";
    $("harness-status").textContent = "No mock harness run in this session.";
    renderDirtyUi();
    drawTraces();
    updateTransport();
  }

  function renderSimulationMeta() {
    const container = $("simulation-meta");
    const bundle = state.bundle;
    if (!bundle) {
      container.innerHTML = "";
      return;
    }
    const source = bundle.source || {};
    const simulation = bundle.simulation;
    const rows = [["population", source.population ?? "unknown"]];
    if (simulation && typeof simulation === "object") {
      rows.push(
        ["simulation_id", simulation.simulation_id],
        ["revision", simulation.revision],
        ["execution_kind", simulation.execution_kind],
        ["seed", simulation.seed],
      );
      const engine = simulation.engine;
      if (engine && typeof engine === "object") {
        rows.push(["engine", [engine.name, engine.version].filter(Boolean).join(" ")]);
      }
      const model = simulation.model;
      if (model && typeof model === "object") {
        rows.push(["model", model.robot_type]);
      }
      const control = simulation.control;
      if (control && typeof control === "object") {
        rows.push(["control", control.method]);
      }
      const clock = simulation.clock;
      if (clock && typeof clock === "object") {
        rows.push(["clock", clock.id]);
      }
    } else {
      rows.push(["provenance", "no simulation metadata supplied"]);
    }
    container.innerHTML = rows
      .map(([key, value]) => `<dt>${esc(key)}</dt><dd>${esc(value ?? "unknown")}</dd>`)
      .join("");
  }

  function renderIdentity() {
    const draft = state.instruction;
    if (!draft) return;
    const taskInput = $("project-task-id");
    const instructionInput = $("project-instruction-id");
    if (document.activeElement !== taskInput) taskInput.value = draft.taskId || "";
    if (document.activeElement !== instructionInput) instructionInput.value = draft.instructionId || "";
    const publisherTask = state.bundle?.task?.task_id;
    const note = publisherTask
      ? `Publisher task_id: ${publisherTask}. Project identity is used for harness binding and annotation semantics.`
      : "Publisher task_id is null. Confirm the project task/instruction identity used by records and mock-harness binding.";
    $("identity-note").textContent = note;
    $("harness-identity-note").textContent = draft.taskId
      ? `Harness request task_id: ${draft.taskId}; instruction_id: ${draft.instructionId || "not set"}.`
      : "A project task ID is required before submitting a mock harness request.";
  }

  function renderMeta() {
    const bundle = state.bundle;
    if (!bundle) return;
    const source = bundle.source || {};
    $("source-meta").innerHTML = [
      ["source_id", source.source_id],
      ["revision", source.revision],
      ["kind", source.kind],
      ["population", source.population],
      ["permissions", source.permissions],
    ]
      .map(([key, value]) => `<dt>${esc(key)}</dt><dd>${esc(value ?? "unknown")}</dd>`)
      .join("");

    const task = bundle.task || {};
    $("recording-task").textContent = task.text || "No publisher instruction supplied.";
    $("episode-meta").innerHTML = [
      ["episode_key", bundle.episode_key],
      ["episode_index", bundle.episode_index],
      ["duration_s", bundle.duration_s],
      ["fps", bundle.fps],
      ["outcome", bundle.outcome],
      ["task_id", task.task_id],
      ["instruction_id", task.instruction_id],
      ["instruction_revision", task.instruction_revision],
      ["quality_events", Array.isArray(bundle.quality_events) ? bundle.quality_events.length : 0],
    ]
      .map(([key, value]) => `<dt>${esc(key)}</dt><dd>${esc(value ?? "unknown")}</dd>`)
      .join("");

    const capabilities = bundle.capabilities || {};
    const capabilityRows = Object.keys(capabilities).length
      ? Object.entries(capabilities)
          .map(([key, value]) => {
            const text =
              value !== null && typeof value === "object" ? JSON.stringify(value) : value;
            return `<dt>${esc(key)}</dt><dd>${esc(text)}</dd>`;
          })
          .join("")
      : "<dt>capabilities</dt><dd>unknown</dd>";
    const qualityEvents = Array.isArray(bundle.quality_events) ? bundle.quality_events : [];
    const qualityRows = qualityEvents.length
      ? qualityEvents
          .map(
            (event, index) =>
              `<dt>quality[${index}]</dt><dd class="mono">${esc(JSON.stringify(event))}</dd>`,
          )
          .join("")
      : "<dt>quality_events</dt><dd>none declared</dd>";
    $("capabilities-meta").innerHTML = capabilityRows + qualityRows;
  }

  function renderEpisodeList() {
    const container = $("episode-list");
    $("episode-count").textContent = String(state.episodes.length).padStart(2, "0");
    if (!state.episodes.length) {
      container.innerHTML = '<div class="hint">No episodes registered.</div>';
      return;
    }
    container.innerHTML = state.episodes
      .map(
        (episode, index) => `
        <button type="button" class="episode-item ${episode.episode_key === state.episodeKey ? "active" : ""}" data-episode-key="${esc(episode.episode_key)}" aria-current="${episode.episode_key === state.episodeKey ? "true" : "false"}" aria-label="Recording ${String(index + 1).padStart(2, "0")}, ${fmt(episode.duration_s)} seconds, outcome ${esc(episode.outcome || "unknown")}" title="${esc(episode.episode_key)}">
          <span class="episode-index">${String(index + 1).padStart(2, "0")}</span>
          <span>
            <span class="episode-name">Recording</span>
            <span class="small">${fmt(episode.duration_s)} s</span>
          </span>
        </button>`,
      )
      .join("");
  }

  function renderContract() {
    const bundle = state.bundle;
    if (!bundle) return;
    const source = bundle.source || {};
    const streamRows = Object.entries(bundle.streams || {}).map(([name, stream]) => {
      const samples = Array.isArray(stream.samples) ? stream.samples : [];
      const times = samples.map((sample) => traceNumber(sample?.t_s)).filter((t) => t !== null);
      const first = times.length ? times[0] : null;
      const last = times.length ? times[times.length - 1] : null;
      const channels = (stream.names || []).map((channel, i) =>
        `${channel} [${stream.units?.[i] ?? "unit not declared"}]`).join(", ");
      return `<tr><th scope="row">${esc(name)}<br><span class="muted">${esc(!stream.semantics || stream.semantics === "unknown" ? "meaning not verified" : stream.semantics)}</span></th><td>${samples.length}</td>
        <td>${esc(channels)}</td><td>${esc(stream.clock_id ?? "not declared")}<br>${esc(fmt(stream.nominal_rate_hz))} Hz</td>
        <td>${esc(fmt(first, 3))} → ${esc(fmt(last, 3))} s<br><span class="muted">original sample order</span></td></tr>`;
    }).join("");
    const recordings = state.episodes.map((episode, index) => `
      <tr class="${episode.episode_key === state.episodeKey ? "current-recording" : ""}">
        <td>${String(index + 1).padStart(2, "0")}${episode.episode_key === state.episodeKey ? " · selected" : ""}</td>
        <td class="mono">${esc(episode.episode_key)}</td><td>${esc(episode.source_id ?? "not declared")}</td>
        <td>${esc(fmt(episode.duration_s))} s</td><td>${esc(episode.outcome || "unknown")}</td></tr>`).join("");
    $("contract-summary").innerHTML = `
      <p class="contract-flow"><strong>${esc(source.kind || "source")} source</strong> → adapter → <strong>${esc(bundle.schema_version)}</strong> episode bundle → recording checks + review records → export manifest</p>
      <p>Selected episode <span class="mono">${esc(bundle.episode_key)}</span><br>
        Source <strong>${esc(source.source_id)}</strong> · population ${esc(source.population)} · permissions ${esc(source.permissions)}<br>
        Revision <span class="mono">${esc(source.revision)}</span></p>
      <h3>Streams in this recording</h3>
      <table><thead><tr><th>Stream</th><th>Samples</th><th>Ordered channels &amp; units</th><th>Clock &amp; declared rate</th><th>First → last time</th></tr></thead>
        <tbody>${streamRows || '<tr><td colspan="5">No robot streams declared. Video-only review remains available.</td></tr>'}</tbody></table>
      <p>${Array.isArray(bundle.cameras) ? bundle.cameras.length : 0} camera descriptors ·
        ${Array.isArray(bundle.quality_events) ? bundle.quality_events.length : 0} source quality events.
        Unknown semantics remain unverified metadata, not missing sample values.</p>
      <h3>Registered recordings</h3>
      <p class="hint">Select a recording from the index to inspect its own bundle. Summary rows do not imply that every episode has been reviewed.</p>
      <table class="contract-recordings"><thead><tr><th>Recording</th><th>Episode key</th><th>Source</th><th>Duration</th><th>Outcome</th></tr></thead><tbody>${recordings}</tbody></table>
      <p class="hint">The adapter registry also supports collector CSV, simulation exports, video-only descriptors, and explicit synthetic fixtures.
        Support for a format is not proof of verified real-world compatibility or cross-arm transfer.</p>`;
  }

  function populateEpisodeSelect() {
    const select = $("episode-select");
    select.innerHTML = state.episodes
      .map(
        (episode, index) =>
          `<option value="${esc(episode.episode_key)}">Recording ${String(index + 1).padStart(2, "0")} · ${fmt(episode.duration_s)} s</option>`,
      )
      .join("");
    if (state.episodeKey) select.value = state.episodeKey;
  }

  function currentCamera() {
    return state.cameras[state.cameraIndex] || null;
  }

  function cameraSegment(camera) {
    const start = num(camera?.segment_start_s);
    const end = num(camera?.segment_end_s);
    if (start === null || end === null || start < 0 || end <= start) return null;
    return { start, end };
  }

  function transportDuration() {
    const segment = cameraSegment(currentCamera());
    if (!segment) return state.duration;
    const segmentDuration = segment.end - segment.start;
    return state.duration === null ? segmentDuration : Math.min(state.duration, segmentDuration);
  }

  function renderCameras() {
    const tabs = $("camera-tabs");
    if (!state.cameras.length) {
      tabs.innerHTML = '<span class="hint">No camera descriptors in this episode.</span>';
      return;
    }
    tabs.innerHTML = state.cameras
      .map(
        (camera, index) => `
        <button type="button" class="tab ${index === state.cameraIndex ? "active" : ""}" data-camera-index="${index}" aria-pressed="${index === state.cameraIndex}">
          ${esc(camera.camera_id)}${camera.availability === "available" ? "" : ` <span class="muted">(${esc(camera.availability || "unknown")})</span>`}
        </button>`,
      )
      .join("");
  }

  function mappingLabel(mapping) {
    if (mapping === "verified") return ["verified timing", "good"];
    if (mapping === "metadata_only") return ["metadata-only timing", "warn"];
    return ["timing unknown", "bad"];
  }

  function updateMappingBadge() {
    const camera = currentCamera();
    const badge = $("mapping-badge");
    if (!camera) {
      badge.textContent = "no media";
      badge.className = "badge badge-neutral";
      return;
    }
    const [label, kind] = mappingLabel(camera.mapping);
    badge.textContent = `${label} · ${camera.availability || "unknown"}`;
    badge.className = `badge badge-${kind}`;
  }

  function mappingSupportsTime(camera) {
    return Boolean(camera?.mapping !== "unknown" && cameraSegment(camera));
  }

  function loadCamera(index, preserveTime) {
    const cameras = state.cameras;
    if (!cameras.length) {
      const video = $("episode-video");
      video.pause();
      video.removeAttribute("src");
      video.load();
      state.playing = false;
      $("play-pause").disabled = true;
      $("video-error").classList.add("hidden");
      $("segment-note").textContent = "No camera media. Annotation-only mode remains available.";
      updateTransport();
      drawTraces();
      return;
    }
    const previous = cameras[state.cameraIndex] || null;
    const next = cameras[index];
    const canPreserve = Boolean(preserveTime && previous && next && mappingSupportsTime(previous) && mappingSupportsTime(next));
    if (!canPreserve) state.episodeTime = 0;
    state.cameraIndex = index;
    const cameraDuration = transportDuration();
    if (cameraDuration !== null) state.episodeTime = clamp(state.episodeTime, 0, cameraDuration);
    renderCameras();
    updateMappingBadge();

    const video = $("episode-video");
    const errorBox = $("video-error");
    video.pause();
    state.playing = false;
    errorBox.classList.add("hidden");
    errorBox.textContent = "";

    const segment = cameraSegment(next);
    if (!next || next.availability === "missing" || !next.media_id) {
      video.removeAttribute("src");
      video.load();
      $("play-pause").disabled = true;
      errorBox.textContent = "Media is missing or unavailable. Annotations and traces remain usable.";
      errorBox.classList.remove("hidden");
    } else {
      video.src = `/api/media/${encodeURIComponent(next.media_id)}`;
      video.load();
      $("play-pause").disabled = !segment;
      if (!segment) {
        errorBox.textContent = "Segment bounds are unknown or invalid; playback is disabled to avoid leaving the declared segment.";
        errorBox.classList.remove("hidden");
      }
    }

    const start = num(next?.segment_start_s);
    const end = num(next?.segment_end_s);
    const mapping = next?.mapping || "unknown";
    const notes = [];
    if (start !== null && end !== null) {
      notes.push(`Media time = segment_start_s + episode time; segment [${start.toFixed(3)}, ${end.toFixed(3)}) s is exclusive at the end.`);
    }
    if (mapping === "unknown") {
      notes.push("Unknown mapping: no synchronized cursor or precise cross-stream claim is shown.");
    } else if (mapping === "metadata_only") {
      notes.push("Metadata-only mapping: labeled playback is usable, but this is not proof of sensor synchronization.");
    } else if (mapping === "verified") {
      notes.push("Verified mapping for this declared segment.");
    }
    if (!canPreserve && preserveTime) notes.push("Episode time was reset because the destination camera does not support a shared mapping.");
    $("segment-note").textContent = notes.join(" ");

    updateTransport();
    drawTraces();
  }

  function renderInstruction() {
    const draft = state.instruction;
    if (!draft) return;
    const area = $("instruction-text");
    if (area.value !== draft.draftText) area.value = draft.draftText;
    const reviewerInput = $("instruction-reviewer");
    if (document.activeElement !== reviewerInput) reviewerInput.value = draft.reviewer || "";
    const saved = draft.savedPayload;
    const parts = [];
    if (draft.revision === 0) {
      parts.push("New instruction draft (revision 0). Saving creates an unreviewed record.");
    } else {
      parts.push(`Saved revision ${draft.revision} · ${saved?.review_state || "unreviewed"}${saved?.reviewer ? ` by ${saved.reviewer}` : ""}.`);
      parts.push(`Semantic instruction_revision ${draft.instructionRevision ?? "unknown"}; the pipeline owns wording increments.`);
    }
    if (draft.dirty) {
      parts.push("Draft differs from the saved content. Saving creates a new revision and invalidates approval; approve only after an unchanged save.");
    }
    $("instruction-state").textContent = parts.join(" ");
    renderIdentity();
    renderDirtyUi();
  }

  function renderLabels() {
    const container = $("label-list");
    const labels = state.records
      .filter((record) => record.kind === "annotation" && record.payload?.annotation_kind !== "instruction")
      .sort((a, b) => {
        const aStart = num(a.payload?.interval?.start_s) ?? 0;
        const bStart = num(b.payload?.interval?.start_s) ?? 0;
        return aStart - bStart || String(a.record_id).localeCompare(String(b.record_id));
      });
    if (!labels.length) {
      container.innerHTML = '<div class="hint">No timed labels saved. Text-only annotation works without audio.</div>';
      return;
    }
    container.innerHTML = labels
      .map((record) => {
        const payload = record.payload || {};
        const interval = payload.interval;
        const range = interval ? `${fmt(interval.start_s, 3)}–${fmt(interval.end_s, 3)} s` : "whole episode";
        return `
          <div class="list-item ${reviewClass(payload.review_state)}">
            <div class="top">
              <span class="title">${esc(payload.phase || payload.annotation_kind)} · ${esc(range)}</span>
              <button type="button" class="secondary" data-edit-label="${esc(record.record_id)}">Edit</button>
            </div>
            <div>${esc(payload.text || "")}</div>
            <div class="sub">${esc(payload.annotation_kind)} · ${esc(payload.meaning || "meaning unknown")} · ${esc(payload.outcome || "unknown")} · revision ${record.revision} · ${esc(payload.review_state)}${payload.audio_ref ? ` · audio ${esc(payload.audio_ref)}` : ""}</div>
          </div>`;
      })
      .join("");
  }

  function renderLabelValidity() {
    const box = $("label-validity");
    if (!box) return;
    const label = state.label;
    const bundle = state.bundle;
    if (!bundle) {
      box.innerHTML = '<div class="hint">Open an episode to inspect label validity.</div>';
      return;
    }
    const saved = label?.saved || null;
    const draftStart = num($("label-start").value);
    const draftEnd = num($("label-end").value);
    const duration = state.duration;
    const intervalBounded =
      draftStart !== null &&
      draftEnd !== null &&
      duration !== null &&
      draftStart >= 0 &&
      draftStart < draftEnd &&
      draftEnd <= duration;
    const intervalText = saved?.interval
      ? `saved ${fmt(saved.interval.start_s, 3)}-${fmt(saved.interval.end_s, 3)} s`
      : draftStart !== null || draftEnd !== null
        ? `draft ${fmt(draftStart, 3)}-${fmt(draftEnd, 3)} s`
        : "no interval";
    const intervalClass = saved
      ? "approved"
      : intervalBounded
        ? "approved"
        : draftStart !== null || draftEnd !== null
          ? "rejected"
          : "unreviewed";
    const intervalDetail = saved
      ? `Stored by the pipeline within 0-${fmt(duration, 3)} s.`
      : duration === null
        ? "Unknown duration blocks timed approval until the interval can be bounded."
        : intervalBounded
          ? "Draft interval is bounded; the pipeline enforces it on save."
          : `A save will be rejected unless 0 <= start < end <= ${fmt(duration, 3)} s.`;

    const rows = [
      {
        name: "Interval bounds",
        state: intervalText,
        cls: intervalClass,
        detail: intervalDetail,
      },
      {
        name: "Revision / approval",
        state: saved ? `revision ${label.revision} · ${saved.review_state}` : "not saved (revision 0)",
        cls: saved ? reviewClass(saved.review_state) : "unreviewed",
        detail: saved
          ? saved.reviewer
            ? `Approved/reviewed by ${saved.reviewer}; semantic edits require a new unreviewed revision and separate reapproval.`
            : "Unreviewed content; approval is a separate unchanged save with a reviewer."
          : "Saving creates an unreviewed record; approval is a separate unchanged save.",
      },
      {
        name: "Linked audio",
        state: state.audio.mediaId
          ? `media ${state.audio.mediaId}`
          : state.audio.blob
            ? "recorded clip pending upload"
            : "not linked",
        cls: state.audio.mediaId || state.audio.blob ? "approved" : "unreviewed",
        detail: "Audio is post-hoc contextual media; it is not transcribed or treated as ground truth.",
      },
    ];

    const exportResult = state.lastExport;
    let exportState = "no export preview";
    let exportClass = "unreviewed";
    let exportDetail = "Run Preview/Export to see pipeline eligibility for the saved revision.";
    if (exportResult) {
      if (!saved) {
        exportState = "unsaved label";
        exportDetail = "Save and approve the label before it can appear in an annotation export.";
      } else {
        const included = (exportResult.included_records || []).some(
          (item) =>
            item.kind === "annotation" &&
            item.record_id === label.recordId &&
            item.revision === saved.revision,
        );
        const excluded = (exportResult.excluded_records || []).find(
          (item) =>
            item.kind === "annotation" &&
            item.record_id === label.recordId &&
            item.revision === saved.revision,
        );
        if (included) {
          exportState = "included in latest preview";
          exportClass = "approved";
          exportDetail = "Exact saved revision is selected by the pipeline for this purpose.";
        } else if (excluded) {
          exportState = "excluded by pipeline";
          exportClass = "rejected";
          exportDetail = (excluded.reasons || [])
            .map((reason) => `${reason.code}: ${reason.message}`)
            .join("; ");
        } else {
          exportState = "not referenced by latest preview";
          exportDetail = "The latest preview was for another purpose or revision.";
        }
      }
    }
    rows.push({
      name: "Export eligibility",
      state: exportState,
      cls: exportClass,
      detail: exportDetail,
    });

    box.innerHTML = rows
      .map(
        (row) => `
        <div class="list-item ${esc(row.cls)}">
          <div class="top"><span class="title">${esc(row.name)}</span><span class="sub">${esc(row.state)}</span></div>
          <div class="sub">${esc(row.detail)}</div>
        </div>`,
      )
      .join("");
  }

  function renderLabelState() {
    const label = state.label;
    if (!label) return;
    const parts = [];
    if (!label.saved) {
      parts.push("New timed label draft (revision 0). Save creates an unreviewed record.");
    } else {
      const payload = label.saved;
      parts.push(
        `Saved revision ${label.revision} · ${payload.review_state}${payload.reviewer ? ` by ${payload.reviewer}` : ""} · ${payload.annotation_kind} · ${payload.meaning || "meaning unknown"} · ${payload.outcome || "unknown"}.`,
      );
    }
    if (hasLabelChanges()) parts.push("Draft differs; the next save invalidates approval. Approve only after an unchanged save.");
    if (state.audio.dirty) parts.push("A new voice clip will be uploaded before the label record is saved.");
    $("label-state").textContent = parts.join(" ");
    renderLabelValidity();
    renderDirtyUi();
  }

  function renderErrors() {
    const container = $("error-list");
    const errors = state.records.filter((record) => record.kind === "error_event");
    if (!errors.length) {
      container.innerHTML = '<div class="hint">No human error events saved.</div>';
      return;
    }
    container.innerHTML = errors
      .map((record) => {
        const payload = record.payload || {};
        const range = payload.interval
          ? `${fmt(payload.interval.start_s, 3)}–${fmt(payload.interval.end_s, 3)} s`
          : payload.point_s !== null && payload.point_s !== undefined
            ? `point ${fmt(payload.point_s, 3)} s`
            : "interval unknown";
        const evidence = Array.isArray(payload.evidence_refs) ? payload.evidence_refs.join(", ") : "";
        return `
          <div class="list-item ${payload.confirmation === "confirmed" ? "approved" : payload.confirmation === "rejected" ? "rejected" : "unreviewed"}">
            <div class="top"><span class="title">${esc(payload.code)} · ${esc(payload.confirmation)}</span><span class="sub">${esc(range)}</span></div>
            <div>${esc(payload.description || "")}</div>
            <div class="sub">evidence: ${esc(evidence || "none")} · suspected cause: ${esc(payload.suspected_cause || "not stated")} · recovery: ${esc(payload.recovery_ref || "none")} · revision ${record.revision}</div>
          </div>`;
      })
      .join("");
  }

  function findingReviews() {
    return state.records.filter((record) => record.kind === "finding_review");
  }

  function findingReviewFor(ref) {
    return findingReviews().find(
      (record) =>
        record.payload?.report_run_id === ref.runId &&
        record.payload?.check_id === ref.checkId &&
        record.payload?.finding_index === ref.index,
    );
  }

  function renderValidation() {
    const status = $("validation-status");
    const summary = $("validation-summary");
    const findingsBox = $("finding-list");
    const report = state.validation;
    if (!report) {
      status.textContent = "No validation report loaded. Run the injected checker or open an episode with a saved report.";
      summary.innerHTML = "";
      findingsBox.innerHTML = "";
      state.findings = [];
      state.selectedFinding = null;
      state.findingDirty = false;
      $("finding-review-form").classList.add("hidden");
      return;
    }
    status.innerHTML = `Report <span class="mono">${esc(report.run_id)}</span> · integrity <span class="${statusClass(report.integrity_status)}">${esc(report.integrity_status)}</span> · outcome ${esc(report.outcome)} · training ${esc(report.training_eligibility)}`;
    const checks = Array.isArray(report.checks) ? report.checks : [];
    summary.innerHTML = `
      <table>
        <thead><tr><th>Check</th><th>Required</th><th>State</th><th>Severity</th><th>Reason</th><th>Metrics</th></tr></thead>
        <tbody>
          ${checks
            .map(
              (check) => `
              <tr>
                <td>${esc(check.check_id)}</td>
                <td>${check.required ? "yes" : "no"}</td>
                <td class="${statusClass(check.state)}">${esc(check.state)}</td>
                <td class="${statusClass(check.severity)}">${esc(check.severity ?? "not evaluated")}</td>
                <td>${esc(check.reason || "")}</td>
                <td><details class="check-metrics"><summary>Inspect measurements</summary><pre class="mono">${esc(JSON.stringify(check.metrics || {}, null, 2))}</pre></details></td>
              </tr>`,
            )
            .join("")}
        </tbody>
      </table>`;

    state.findings = [];
    checks.forEach((check) => {
      (check.findings || []).forEach((finding, index) => {
        state.findings.push({
          runId: report.run_id,
          checkId: check.check_id,
          index,
          finding,
          check,
        });
      });
    });

    if (!state.findings.length) {
      findingsBox.innerHTML = '<div class="hint">No findings in the loaded report. Coverage is still shown above.</div>';
    } else {
      findingsBox.innerHTML = state.findings
        .map((ref, index) => {
          const review = findingReviewFor(ref);
          const finding = ref.finding;
          const interval = finding.interval
            ? `${fmt(finding.interval.start_s, 3)}–${fmt(finding.interval.end_s, 3)} s`
            : "no interval";
          const measurement =
            finding.measured !== null && finding.measured !== undefined
              ? `measured ${fmt(finding.measured, 4)}${finding.unit ? ` ${finding.unit}` : ""}`
              : "";
          return `
            <div class="list-item ${review?.payload?.decision === "accepted" ? "approved" : review?.payload?.decision === "rejected" ? "rejected" : "unreviewed"}">
              <div class="top">
                <span class="title">${esc(ref.checkId)} / ${esc(finding.code)}</span>
                <span class="row wrap finding-buttons"><button type="button" class="secondary" data-finding-index="${index}">Review</button>
                ${finding.interval && traceNumber(finding.interval.start_s) !== null
                  && finding.interval.start_s >= 0 && finding.interval.start_s < traceDuration(state.bundle)
                  ? `<button type="button" class="secondary" data-locate-finding="${index}">Locate in recording</button>` : ""}</span>
              </div>
              <div>${esc(finding.message || "")}</div>
              <div class="sub">stream ${esc(finding.stream ?? "null")} · ${esc(interval)} · ${esc(measurement)} · disposition ${esc(review?.payload?.decision || "not reviewed")}</div>
            </div>`;
        })
        .join("");
    }
    if (
      state.selectedFinding &&
      !state.findings.some(
        (ref) =>
          ref.runId === state.selectedFinding.runId &&
          ref.checkId === state.selectedFinding.checkId &&
          ref.index === state.selectedFinding.index,
      )
    ) {
      state.selectedFinding = null;
      state.findingDirty = false;
    }
    if (state.selectedFinding) {
      const ref = state.selectedFinding;
      $("selected-finding").textContent = `${ref.checkId} / ${ref.finding.code}: ${ref.finding.message || ""}`;
      $("finding-review-form").classList.remove("hidden");
    } else {
      $("finding-review-form").classList.add("hidden");
    }
  }

  function renderHarnessOptions() {
    const select = $("harness-instruction");
    const previous = select.value;
    const approved = state.records.filter(
      (record) =>
        record.kind === "annotation" &&
        record.payload?.annotation_kind === "instruction" &&
        record.payload?.review_state === "approved" &&
        typeof record.payload?.instruction_id === "string" &&
        record.payload.instruction_id.length > 0 &&
        Number.isInteger(record.payload?.instruction_revision) &&
        record.payload.instruction_revision >= 1,
    );
    select.innerHTML =
      '<option value="">Standalone mock (no instruction_ref)</option>' +
      approved
        .map(
          (record) =>
            `<option value="${esc(record.record_id)}">${esc(record.record_id)} @ revision ${record.revision} — ${esc((record.payload.text || "").slice(0, 70))}</option>`,
        )
        .join("");
    if (approved.some((record) => record.record_id === previous)) select.value = previous;
    $("run-harness").disabled = false;
  }

  function renderDirtyUi() {
    const dirty = hasUnsaved();
    $("dirty-badge").classList.toggle("hidden", !dirty);
    const recording = Boolean(state.audio.recorder && state.audio.recorder.state === "recording");
    const instruction = state.instruction;
    if (instruction) {
      const currentText = $("instruction-text").value.trim();
      const savedPayload = instruction.savedPayload || {};
      const identityChanged =
        (projectTaskIdValue() ?? null) !== (savedPayload.task_id ?? null) ||
        (projectInstructionIdValue() ?? null) !== (savedPayload.instruction_id ?? null);
      const instructionChanged = currentText !== instruction.savedText || identityChanged;
      const approvedUnchanged =
        instruction.savedPayload?.review_state === "approved" && !instructionChanged;
      $("save-instruction").disabled = instruction.revision > 0 && !instructionChanged;
      $("approve-instruction").disabled =
        instruction.revision === 0 || instructionChanged || approvedUnchanged;
    }
    const label = state.label;
    if (label) {
      const labelChanged = hasLabelChanges();
      const approvedUnchanged = label.saved?.review_state === "approved" && !labelChanged;
      $("save-label").disabled = recording || (Boolean(label.saved) && !labelChanged);
      $("approve-label").disabled = recording || !label.saved || labelChanged || approvedUnchanged;
    }
  }

  function hasUnsaved() {
    return Boolean(
      state.instruction?.dirty ||
        labelHasUnsaved() ||
        state.audio.dirty ||
        state.errorDirty ||
        state.findingDirty ||
        state.audio.blob ||
        (state.audio.recorder && state.audio.recorder.state === "recording"),
    );
  }

  // ---------------------------------------------------------------- video
  function syncVideoToEpisode() {
    const camera = currentCamera();
    const video = $("episode-video");
    if (!camera || !video.getAttribute("src")) return;
    const segment = cameraSegment(camera);
    if (!segment) return;
    const playbackEnd = segment.start + (transportDuration() ?? segment.end - segment.start);
    let target = Math.min(segment.start + state.episodeTime, Math.max(segment.start, playbackEnd - 0.001));
    if (Number.isFinite(video.duration)) {
      target = Math.min(target, Math.max(segment.start, video.duration - 0.001));
    }
    video.currentTime = target;
  }

  function onVideoMetadata() {
    const camera = currentCamera();
    const video = $("episode-video");
    const segment = cameraSegment(camera);
    if (!segment) {
      $("play-pause").disabled = true;
      return;
    }
    if (Number.isFinite(video.duration) && segment.start >= video.duration) {
      video.pause();
      state.playing = false;
      $("play-pause").disabled = true;
      $("video-error").textContent = "The declared segment starts beyond the available media duration; playback is disabled.";
      $("video-error").classList.remove("hidden");
      updateTransport();
      return;
    }
    syncVideoToEpisode();
    $("play-pause").disabled = false;
    updateTransport();
  }

  function onVideoTimeUpdate() {
    const camera = currentCamera();
    const video = $("episode-video");
    if (!camera || !video.getAttribute("src")) return;
    const segment = cameraSegment(camera);
    if (!segment) return;
    const mediaTime = video.currentTime;
    const playbackDuration = transportDuration() ?? segment.end - segment.start;
    const playbackEnd = segment.start + playbackDuration;
    if (mediaTime < segment.start - 0.002) {
      video.currentTime = segment.start;
      return;
    }
    if (mediaTime >= playbackEnd - 0.002) {
      video.pause();
      state.playing = false;
      state.episodeTime = playbackDuration;
      updateTransport();
      drawTraces();
      return;
    }
    state.episodeTime = clamp(mediaTime - segment.start, 0, playbackDuration);
    updateTransport();
    drawTraces();
  }

  function onVideoError() {
    const errorBox = $("video-error");
    errorBox.textContent = "Unreadable or unsupported video. Annotations and traces are preserved; media decoding is not claimed.";
    errorBox.classList.remove("hidden");
    $("episode-video").pause();
    state.playing = false;
    $("play-pause").disabled = true;
    updateTransport();
  }

  function togglePlayback() {
    const camera = currentCamera();
    const video = $("episode-video");
    const segment = cameraSegment(camera);
    if (!camera || !segment || !video.getAttribute("src")) return;
    const { start } = segment;
    const playbackEnd = start + (transportDuration() ?? segment.end - start);
    if (state.playing) {
      video.pause();
      state.playing = false;
      updateTransport();
      return;
    }
    if (video.currentTime < start || video.currentTime >= playbackEnd - 0.01) {
      video.currentTime = start;
      state.episodeTime = 0;
    }
    video.play().then(
      () => {
        state.playing = true;
        updateTransport();
      },
      (error) => setMessage(`Playback failed: ${error.message}`, "error"),
    );
  }

  function seekEpisode(value) {
    const camera = currentCamera();
    const video = $("episode-video");
    const duration = transportDuration();
    const raw = Number(value) || 0;
    const time = clamp(raw, 0, duration ?? raw);
    state.episodeTime = time;
    const segment = cameraSegment(camera);
    if (segment && video.getAttribute("src")) {
      const playbackEnd = segment.start + (duration ?? segment.end - segment.start);
      const target = segment.start + time;
      video.currentTime = Math.min(target, Math.max(segment.start, playbackEnd - 0.001));
    }
    updateTransport();
    drawTraces();
  }

  function updateTransport() {
    const playbackLimit = transportDuration();
    const slider = $("playhead");
    slider.max = String(playbackLimit ?? 1);
    slider.disabled = playbackLimit === null;
    slider.value = String(clamp(state.episodeTime, 0, playbackLimit ?? 1));
    const episodeEnd = state.duration === null ? "unknown" : fmt(state.duration);
    const segmentNote =
      playbackLimit !== null && (state.duration === null || playbackLimit < state.duration)
        ? ` (camera segment playback 0–${fmt(playbackLimit)} s)`
        : "";
    $("time-display").textContent = `${fmt(state.episodeTime)} / ${episodeEnd} s${segmentNote}`;
    $("play-pause").textContent = state.playing ? "Pause" : "Play";
  }

  // ------------------------------------------------------------ trace data
  // These helpers preserve source order and never repair or interpolate values.
  function traceNumber(value) {
    return typeof value === "number" && Number.isFinite(value) ? value : null;
  }

  function traceGroups(bundle) {
    const groups = new Map();
    Object.entries(bundle?.streams || {}).forEach(([streamName, stream]) => {
      const names = Array.isArray(stream?.names) ? stream.names : [];
      names.forEach((name, index) => {
        const unit = stream.units?.[index] ?? null;
        const clock = stream.clock_id ?? null;
        // Sharing a plot is meaningful only for the same named channel, unit,
        // and declared clock. This is a visual comparison, not tracking validation.
        const comparable = Boolean(unit && unit !== "unknown" && clock && clock !== "unknown");
        const key = JSON.stringify([name, unit, comparable ? clock : [streamName, clock]]);
        if (!groups.has(key)) groups.set(key, { key, name, unit, clock, series: [] });
        groups.get(key).series.push({
          streamName, index, semantics: stream.semantics ?? "unknown",
          rate: traceNumber(stream.nominal_rate_hz),
          samples: Array.isArray(stream.samples) ? stream.samples : [],
        });
      });
    });
    return [...groups.values()];
  }

  function tracePoints(series, duration) {
    const points = [];
    let previous = null;
    series.samples.forEach((sample) => {
      const t = traceNumber(sample?.t_s);
      const value = traceNumber(sample?.values?.[series.index]);
      if (t === null || value === null || t < 0 || t > duration) {
        previous = null;
        return;
      }
      const frame = traceNumber(sample.frame_index);
      const dt = previous ? t - previous.t : null;
      const rateGap = previous && series.rate > 0 && dt > 1.5 / series.rate + 1e-9;
      const indexGap = previous && Number.isInteger(frame) && Number.isInteger(previous.frame)
        && frame !== previous.frame + 1;
      const point = {
        t, value, frame, sampleId: sample.sample_id ?? null,
        breakBefore: !previous || dt <= 0 || Boolean(rateGap || indexGap),
      };
      points.push(point);
      previous = point;
    });
    return points;
  }

  function traceSampleNear(series, time, duration) {
    let nearest = null;
    tracePoints(series, duration).forEach((point) => {
      // Prefer the first source sample at a midpoint; decimal roundoff should
      // not choose a later sample merely because 0.1 differs in the last bit.
      if (!nearest || Math.abs(point.t - time) < Math.abs(nearest.t - time) - 1e-12) nearest = point;
    });
    if (!nearest) return null;
    const offset = nearest.t - time;
    // Do not display a stale value as current across a known-rate recording gap.
    if (series.rate > 0 && Math.abs(offset) > 0.75 / series.rate + 1e-9) return null;
    return { ...nearest, offset };
  }

  function traceDuration(bundle) {
    const declared = traceNumber(bundle?.duration_s);
    if (declared !== null && declared > 0) return declared;
    let end = 0;
    Object.values(bundle?.streams || {}).forEach((stream) => {
      (Array.isArray(stream?.samples) ? stream.samples : []).forEach((sample) => {
        const t = traceNumber(sample?.t_s);
        if (t !== null && t > end) end = t;
      });
    });
    return end > 0 ? end : 1;
  }

  // --------------------------------------------------------- trace drawing
  function drawTraces() {
    const canvas = $("trace-canvas");
    const legend = $("trace-legend");
    const bundle = state.bundle;
    const allGroups = traceGroups(bundle);
    const selector = $("trace-channel");
    const previousSelection = selector.value;
    const optionHtml = '<option value="">All channels</option>' + allGroups.map((group) =>
      `<option value="${esc(group.key)}">${esc(group.name)} [${esc(group.unit ?? "unit not declared")}] · ${esc(group.clock ?? "clock not declared")}</option>`).join("");
    // Avoid replacing a focused dropdown on every video timeupdate.
    const optionKey = allGroups.map((group) => group.key).join("\n");
    if (selector.dataset.optionKey !== optionKey) {
      selector.innerHTML = optionHtml;
      selector.dataset.optionKey = optionKey;
      selector.value = allGroups.some((group) => group.key === previousSelection) ? previousSelection : "";
    }
    const groups = allGroups.filter((group) => !selector.value || group.key === selector.value);
    const streamNames = [...new Set(groups.flatMap((group) => group.series.map((series) => series.streamName)))];
    const colorFor = (name) => TRACE_COLORS[
      name === "state" ? 0 : name === "action" ? 1 : name === "leader" ? 2 : 3];
    const unverified = [...new Set(allGroups.flatMap((group) =>
      group.series.filter((series) => series.semantics === "unknown").map((series) => series.streamName)))];
    $("trace-semantics").textContent = !allGroups.length
      ? "No numeric robot channels are declared. Annotation-only review remains available."
      : unverified.length
      ? `Signal meaning is not verified for ${unverified.join(", ")}. Samples are present, but the source does not establish measured position versus commanded target. Curves alone do not prove tracking or synchronization.`
      : "Signal meanings are declared by the source; this is not an independent calibration check.";
    legend.innerHTML = streamNames.length ? streamNames.map((name) =>
      `<span><span class="swatch ${name === "action" ? "dashed" : ""}" style="color:${colorFor(name)};background:${colorFor(name)}"></span>${esc(name === "state" ? "Recorded observation (state)" : name === "action" ? "Recorded action (action)" : name)}</span>`).join("")
      : '<span class="hint">No named robot streams. Annotation-only mode is available.</span>';

    const duration = traceDuration(bundle);
    const start = num($("label-start").value);
    const end = num($("label-end").value);
    const interval = start !== null && end !== null && start >= 0 && start < end && end <= duration
      ? { start, end } : null;
    $("trace-interval").textContent = interval
      ? `Shaded editor interval: ${fmt(start, 3)}–${fmt(end, 3)} s. Shading is a selection, not approval. Each channel has its own vertical scale; paired curves share that channel's units and clock.`
      : "Each channel has its own vertical scale. Curves share a plot only when channel name, source units, and declared clock agree.";
    $("trace-values").innerHTML = groups.length ? `<table><thead><tr><th>Channel / unit</th><th>Stream</th><th>Nearest recorded value</th></tr></thead><tbody>${
      groups.flatMap((group) => group.series.map((series) => {
        const point = traceSampleNear(series, state.episodeTime, duration);
        const value = point
          ? `${esc(fmt(point.value, 2))}<span class="sample-time">sample ${esc(point.sampleId ?? "ID not declared")} · t=${esc(fmt(point.t, 3))} s · Δt=${esc(fmt(Math.abs(point.offset) < 0.0005 ? 0 : point.offset, 3))} s${series.rate > 0 ? "" : " · nominal rate not declared"}</span>`
          : '<span class="muted">No nearby valid sample (missing value or recording gap).</span>';
        return `<tr><th scope="row">${esc(group.name)}<br><span class="muted">${esc(group.unit ?? "unit not declared")}</span></th><td>${esc(series.streamName)}</td><td>${value}</td></tr>`;
      })).join("")
    }</tbody></table>` : '<p class="hint">No numeric samples to display.</p>';

    const rect = canvas.getBoundingClientRect();
    // Hidden disclosures have no layout yet; draw at the real size on toggle.
    if (rect.width === 0) return;
    const width = Math.round(rect.width);
    const rowHeight = 142;
    const height = Math.max(150, groups.length * rowHeight + 76);
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.height = `${height}px`;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = CHART_THEME.paper;
    ctx.fillRect(0, 0, width, height);

    if (!groups.length) {
      ctx.fillStyle = CHART_THEME.muted;
      ctx.font = CHART_THEME.font;
      ctx.fillText("No robot streams — annotation-only mode remains usable.", 18, 32);
      return;
    }

    const pad = { left: 62, right: 18, top: 40, bottom: 36 };
    const plotWidth = width - pad.left - pad.right;
    if (plotWidth <= 0) return;
    canvas.dataset.plotLeft = String(pad.left);
    canvas.dataset.plotRight = String(width - pad.right);
    ctx.font = CHART_THEME.font;
    groups.forEach((group, row) => {
      const top = pad.top + row * rowHeight;
      const bottom = top + rowHeight - 12;
      const plotTop = top + 34;
      const seriesPoints = group.series.map((series) => ({ series, points: tracePoints(series, duration) }));
      let min = Infinity;
      let max = -Infinity;
      seriesPoints.forEach(({ points }) => points.forEach((point) => {
        min = Math.min(min, point.value);
        max = Math.max(max, point.value);
      }));
      const hasValues = min !== Infinity;
      if (!hasValues) { min = 0; max = 1; }
      if (min === max) {
        min -= 0.5;
        max += 0.5;
      }
      const xFor = (t) => pad.left + t / duration * plotWidth;
      const yFor = (value) => bottom - (value - min) / (max - min) * (bottom - plotTop);
      if (interval) {
        ctx.fillStyle = themeValue("--warn-bg");
        ctx.fillRect(xFor(start), plotTop, xFor(end) - xFor(start), bottom - plotTop);
      }
      ctx.fillStyle = CHART_THEME.ink;
      ctx.font = CHART_THEME.font;
      ctx.fillText(`${group.name} [${group.unit ?? "unit not declared"}]`, pad.left, top + 16);
      ctx.setLineDash([]);
      for (let tick = 0; tick <= 2; tick++) {
        const value = min + (max - min) * tick / 2;
        const y = yFor(value);
        ctx.strokeStyle = CHART_THEME.line;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(pad.left, y);
        ctx.lineTo(width - pad.right, y);
        ctx.stroke();
        ctx.fillStyle = CHART_THEME.muted;
        ctx.font = CHART_THEME.mono;
        ctx.textAlign = "right";
        ctx.fillText(hasValues ? fmt(value, 1) : "—", pad.left - 8, y + 4);
      }
      ctx.textAlign = "left";
      for (let tick = 0; tick <= 4; tick++) {
        const x = xFor(duration * tick / 4);
        ctx.strokeStyle = CHART_THEME.line;
        ctx.beginPath();
        ctx.moveTo(x, plotTop);
        ctx.lineTo(x, bottom);
        ctx.stroke();
      }
      seriesPoints.forEach(({ series, points }) => {
        ctx.strokeStyle = colorFor(series.streamName);
        ctx.fillStyle = colorFor(series.streamName);
        ctx.lineWidth = 1.8;
        ctx.setLineDash(series.streamName === "action" ? [6, 4] : []);
        ctx.beginPath();
        points.forEach((point) => {
          if (point.breakBefore) ctx.moveTo(xFor(point.t), yFor(point.value));
          else ctx.lineTo(xFor(point.t), yFor(point.value));
        });
        ctx.stroke();
        ctx.setLineDash([]);
        // A marker is an actual nearby sample, never an interpolated estimate.
        const point = traceSampleNear(series, state.episodeTime, duration);
        if (point) ctx.fillRect(xFor(point.t) - 2.5, yFor(point.value) - 2.5, 5, 5);
        if (points.length === 1) {
          ctx.fillRect(xFor(points[0].t) - 2, yFor(points[0].value) - 2, 4, 4);
        }
      });
      if (!hasValues) {
        ctx.fillStyle = CHART_THEME.muted;
        ctx.fillText("No finite samples in this episode range.", pad.left + 8, plotTop + 20);
      }
    });

    const playheadX = pad.left + (clamp(state.episodeTime, 0, duration) / duration) * plotWidth;
    ctx.strokeStyle = CHART_THEME.accent;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(playheadX, pad.top);
    ctx.lineTo(playheadX, height - pad.bottom + 6);
    ctx.stroke();
    ctx.fillStyle = CHART_THEME.accent;
    ctx.font = CHART_THEME.mono;
    ctx.fillText(`${fmt(state.episodeTime, 3)} s`, clamp(playheadX + 4, pad.left, width - 96), 16);
    ctx.fillStyle = CHART_THEME.muted;
    for (let tick = 0; tick <= 4; tick++) {
      ctx.textAlign = tick === 0 ? "left" : tick === 4 ? "right" : "center";
      ctx.fillText(fmt(duration * tick / 4, 2), pad.left + plotWidth * tick / 4, height - 26);
    }
    ctx.textAlign = "center";
    ctx.fillText(plotWidth < 220 ? "Time (s)" : "Episode time (s)", pad.left + plotWidth / 2, height - 8);
    ctx.textAlign = "left";
  }

  // ---------------------------------------------------------------- audio
  function updateAudioUi() {
    const audio = state.audio;
    const recording = audio.recorder && audio.recorder.state === "recording";
    $("record-audio").disabled = recording;
    $("stop-audio").disabled = !recording;
    $("listen-audio").disabled = !audio.url;
    $("discard-audio").disabled = !audio.url && !audio.blob && !audio.mediaId && !recording;
    const player = $("audio-player");
    player.classList.toggle("hidden", !audio.url);
    if (audio.url) {
      if (player.getAttribute("src") !== audio.url) player.src = audio.url;
    } else if (player.hasAttribute("src")) {
      player.removeAttribute("src");
    }

    const parts = [];
    if (recording) {
      parts.push("Recording… speak briefly; stop to collect the final clip.");
    } else if (audio.blob) {
      parts.push(`Recorded clip ready (${audio.mime || "unknown MIME"}, ${audio.blob.size} bytes). Manual text remains the label; audio is post-hoc context.`);
    } else if (audio.mediaId) {
      parts.push(`Linked audio ${audio.mediaId}${audio.contentType ? ` (${audio.contentType})` : ""}.`);
    } else {
      parts.push("No clip attached. Manual text remains the label; audio is contextual media.");
    }
    if (audio.duration !== null) parts.push(`Recorder-declared duration ${fmt(audio.duration, 2)} s.`);
    parts.push("No transcription or word-level alignment is performed.");
    $("audio-status").textContent = parts.join(" ");
    renderDirtyUi();
  }

  function releaseStream(stream = state.audio.stream) {
    if (!stream) return;
    stream.getTracks().forEach((track) => track.stop());
    if (state.audio.stream === stream) state.audio.stream = null;
  }

  function snapshotAudioClip() {
    const audio = state.audio;
    if (!audio.url && !audio.blob && !audio.mediaId) return null;
    return {
      blob: audio.blob,
      mime: audio.mime,
      mediaId: audio.mediaId,
      contentType: audio.contentType,
      url: audio.url,
      duration: audio.duration,
      dirty: audio.dirty,
    };
  }

  function clearAudioClipFields() {
    const audio = state.audio;
    audio.blob = null;
    audio.mime = null;
    audio.mediaId = null;
    audio.contentType = null;
    audio.url = null;
    audio.duration = null;
    audio.dirty = false;
  }

  function revokeBlobUrl(url) {
    if (url && url.startsWith("blob:")) URL.revokeObjectURL(url);
  }

  function dropPreviousAudioClip() {
    const previous = state.audio.previous;
    if (!previous) return;
    revokeBlobUrl(previous.url);
    state.audio.previous = null;
  }

  function restorePreviousAudioClip() {
    const previous = state.audio.previous;
    if (!previous) return false;
    revokeBlobUrl(state.audio.url);
    state.audio.previous = null;
    Object.assign(state.audio, previous);
    updateAudioUi();
    if (state.label) renderLabelState();
    return true;
  }

  async function startRecording() {
    if (!requireEpisode("audio-status")) return;
    if (state.audio.recorder && state.audio.recorder.state === "recording") return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      $("audio-status").textContent = "MediaRecorder or microphone access is unavailable in this browser. Text-only labeling remains operational.";
      return;
    }
    const previousClip = snapshotAudioClip();
    const generation = ++state.audioGeneration;
    const episodeKey = state.episodeKey;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      if (generation !== state.audioGeneration || episodeKey !== state.episodeKey) return;
      $("audio-status").textContent = `Microphone permission denied or unavailable (${error.name || "error"}). Text-only labeling remains operational.`;
      return;
    }
    if (generation !== state.audioGeneration || episodeKey !== state.episodeKey) {
      releaseStream(stream);
      return;
    }
    const candidates = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/ogg;codecs=opus",
      "audio/ogg",
      "audio/mp4",
      "audio/wav",
    ];
    const supported = candidates.find((candidate) => MediaRecorder.isTypeSupported(candidate)) || "";
    let recorder;
    try {
      recorder = supported ? new MediaRecorder(stream, { mimeType: supported }) : new MediaRecorder(stream);
    } catch (error) {
      releaseStream(stream);
      $("audio-status").textContent = `Could not start MediaRecorder: ${error.message}. Text-only labeling remains operational.`;
      return;
    }

    state.audio.stream = stream;
    state.audio.chunks = [];
    state.audio.discardOnStop = false;
    state.audio.recorder = recorder;

    recorder.ondataavailable = (event) => {
      if (
        generation === state.audioGeneration &&
        state.audio.recorder === recorder &&
        event.data &&
        event.data.size > 0
      ) {
        state.audio.chunks.push(event.data);
      }
    };
    recorder.onstop = () => {
      if (generation !== state.audioGeneration || state.audio.recorder !== recorder) {
        releaseStream(stream);
        return;
      }
      finalizeRecording();
    };
    recorder.onerror = (event) => {
      releaseStream(stream);
      if (generation !== state.audioGeneration || state.audio.recorder !== recorder) return;
      state.audio.discardOnStop = true;
      if (recorder.state !== "inactive") {
        try {
          recorder.stop();
        } catch {
          // The recorder may already be shutting down after its error event.
        }
      }
      restorePreviousAudioClip();
      $("audio-status").textContent = `Recording failed: ${event.error?.message || "unknown error"}. Text/draft retained.`;
      updateAudioUi();
    };
    try {
      recorder.start();
    } catch (error) {
      releaseStream(stream);
      state.audio.recorder = null;
      $("audio-status").textContent = `Could not start recording: ${error.message}.`;
      updateAudioUi();
      return;
    }
    state.audio.previous = previousClip;
    clearAudioClipFields();
    state.audio.mime = recorder.mimeType || supported || "audio/webm";
    updateAudioUi();
  }

  function stopRecording() {
    const recorder = state.audio.recorder;
    if (recorder && recorder.state !== "inactive") {
      state.audio.discardOnStop = false;
      recorder.stop();
    }
    releaseStream();
    updateAudioUi();
  }

  function finalizeRecording() {
    releaseStream();
    if (state.audio.discardOnStop) {
      state.audio.discardOnStop = false;
      state.audio.chunks = [];
      restorePreviousAudioClip();
      updateAudioUi();
      return;
    }
    const chunks = state.audio.chunks;
    state.audio.chunks = [];
    if (!chunks.length) {
      restorePreviousAudioClip();
      $("audio-status").textContent = "No audio data was captured. Text/draft retained.";
      updateAudioUi();
      return;
    }
    dropPreviousAudioClip();
    const mime = state.audio.mime || "audio/webm";
    const blob = new Blob(chunks, { type: mime });
    state.audio.blob = blob;
    state.audio.mime = blob.type || mime;
    state.audio.mediaId = null;
    state.audio.contentType = null;
    state.audio.dirty = true;
    if (state.audio.url) URL.revokeObjectURL(state.audio.url);
    state.audio.url = URL.createObjectURL(blob);
    const probe = new Audio(state.audio.url);
    const probeGeneration = state.audioGeneration;
    probe.addEventListener("loadedmetadata", () => {
      if (probeGeneration !== state.audioGeneration) return;
      if (Number.isFinite(probe.duration)) state.audio.duration = probe.duration;
      updateAudioUi();
    });
    state.label.dirty = true;
    updateAudioUi();
    renderLabelState();
    renderDirtyUi();
  }

  function listenAudio() {
    const player = $("audio-player");
    if (!state.audio.url) return;
    player.play().catch((error) => setMessage(`Could not play audio: ${error.message}`, "error"));
  }

  function discardAudio() {
    state.audioGeneration += 1;
    const recorder = state.audio.recorder;
    if (recorder && recorder.state !== "inactive") {
      state.audio.discardOnStop = true;
      try {
        recorder.stop();
      } catch {
        // Ignore recorder shutdown races.
      }
    }
    releaseStream();
    state.audio.recorder = null;
    const restored = restorePreviousAudioClip();
    if (!restored) {
      revokeBlobUrl(state.audio.url);
      clearAudioClipFields();
      state.audio.chunks = [];
      $("audio-player").removeAttribute("src");
      $("audio-player").classList.add("hidden");
      updateAudioUi();
      if (state.label) {
        state.label.dirty = true;
        renderLabelState();
      }
    }
  }

  function resetAudio() {
    state.audioGeneration += 1;
    if (state.audio.recorder && state.audio.recorder.state !== "inactive") {
      state.audio.discardOnStop = true;
      try {
        state.audio.recorder.stop();
      } catch {
        // Ignore.
      }
    }
    releaseStream();
    revokeBlobUrl(state.audio.url);
    if (state.audio.previous) revokeBlobUrl(state.audio.previous.url);
    state.audio = {
      recorder: null,
      stream: null,
      chunks: [],
      blob: null,
      mime: null,
      mediaId: null,
      contentType: null,
      url: null,
      duration: null,
      dirty: false,
      discardOnStop: false,
      previous: null,
    };
    $("audio-player").removeAttribute("src");
    $("audio-player").classList.add("hidden");
    updateAudioUi();
  }

  function stopCaptureForPageHide() {
    state.audioGeneration += 1;
    const recorder = state.audio.recorder;
    if (recorder && recorder.state !== "inactive") {
      state.audio.discardOnStop = true;
      try {
        recorder.stop();
      } catch {
        // Ignore recorder shutdown races during page hide.
      }
    }
    releaseStream();
    if (state.audio.previous) {
      state.audio.recorder = null;
      restorePreviousAudioClip();
    }
  }

  function stopCaptureOnLeave() {
    state.audioGeneration += 1;
    const recorder = state.audio.recorder;
    if (recorder && recorder.state !== "inactive") {
      state.audio.discardOnStop = true;
      try {
        recorder.stop();
      } catch {
        // Ignore.
      }
    }
    releaseStream();
    revokeBlobUrl(state.audio.url);
    if (state.audio.previous) revokeBlobUrl(state.audio.previous.url);
    state.audio.url = null;
    state.audio.blob = null;
    state.audio.mime = null;
    state.audio.mediaId = null;
    state.audio.contentType = null;
    state.audio.duration = null;
    state.audio.chunks = [];
    state.audio.dirty = false;
    state.audio.recorder = null;
    state.audio.previous = null;
    $("audio-player").removeAttribute("src");
    $("audio-player").classList.add("hidden");
    updateAudioUi();
  }

  // ---------------------------------------------------------------- records
  async function saveRecord(kind, recordId, payload, expectedRevision, episodeKey = state.episodeKey) {
    return API.put(
      episodePathFor(episodeKey, `/records/${encodeURIComponent(kind)}/${encodeURIComponent(recordId)}`),
      { payload, expected_revision: expectedRevision },
    );
  }

  function replaceRecord(record) {
    const index = state.records.findIndex((item) => item.record_id === record.record_id && item.kind === record.kind);
    if (index >= 0) state.records[index] = record;
    else state.records.push(record);
  }

  function clearConflict() {
    state.conflict = null;
    $("conflict-banner").classList.add("hidden");
    $("conflict-latest").textContent = "";
  }

  function handleSaveError(error, target, recordId) {
    if (error.status === 409) {
      state.conflict = { target, recordId, latest: null };
      $("conflict-banner").classList.remove("hidden");
      $("conflict-latest").textContent = `The server rejected the save as stale (${error.code}). Your draft is retained; no saved approval was claimed.`;
      setMessage("Revision conflict: draft retained. Reload the latest revision or review it before saving again.", "warn", 0);
      return;
    }
    if (error.status === 503) {
      setMessage(`Unavailable (503): ${error.message}`, "warn", 0);
      return;
    }
    if (error.status === 403) {
      setMessage(`Request rejected by the local origin/host guard: ${error.message}`, "error", 0);
      return;
    }
    setMessage(`Save failed (${error.status || "network"}): ${error.message}. Draft retained.`, "error", 0);
  }

  async function saveInstruction(approve) {
    const draft = state.instruction;
    if (!draft) return false;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    const text = $("instruction-text").value.trim();
    const reviewer = $("instruction-reviewer").value.trim();
    if (!text) {
      setMessage("Instruction text cannot be empty.", "error");
      return false;
    }
    const task = state.bundle.task || {};
    const taskId = projectTaskIdValue() || draft.taskId || task.task_id || null;
    const instructionId = projectInstructionIdValue() || draft.instructionId || task.instruction_id || null;
    if (!taskId || !instructionId) {
      setMessage("Confirm a nonempty project task ID and project instruction ID before saving the instruction.", "error");
      return false;
    }
    const instructionRevision =
      Number.isInteger(draft.instructionRevision) && draft.instructionRevision >= 1
        ? draft.instructionRevision
        : Number.isInteger(task.instruction_revision) && task.instruction_revision >= 1
          ? task.instruction_revision
          : 1;
    const saved = draft.savedPayload || {};
    const identityChanged =
      (taskId ?? null) !== (saved.task_id ?? null) ||
      (instructionId ?? null) !== (saved.instruction_id ?? null);
    if (approve && !reviewer) {
      setMessage("A nonempty reviewer is required to approve.", "error");
      return false;
    }
    if (!approve && draft.revision > 0 && text === draft.savedText && !identityChanged) {
      setMessage("No instruction changes to save.", "warn");
      return false;
    }
    if (approve && draft.revision === 0) {
      setMessage("Save the instruction draft first; approval is a separate save.", "warn");
      return false;
    }
    if (approve && (draft.dirty || identityChanged)) {
      setMessage("Save the changed content first, then approve the unchanged revision in a separate save.", "warn");
      return false;
    }
    const payload = {
      annotation_kind: "instruction",
      interval: null,
      text,
      phase: null,
      meaning: "intended",
      outcome: "unknown",
      task_id: taskId,
      instruction_id: instructionId,
      instruction_revision: instructionRevision,
      audio_ref: null,
      capture_context: "post_hoc",
      review_state: approve ? "approved" : "unreviewed",
      author: draft.author || "local-reviewer",
      reviewer: approve ? reviewer : null,
      plan_step_ref: null,
    };
    try {
      const record = await saveRecord("annotation", draft.recordId, payload, draft.revision, key);
      if (generation !== state.loadGeneration || key !== state.episodeKey) return true;
      draft.revision = record.revision;
      draft.savedText = text;
      draft.draftText = text;
      draft.savedPayload = deepCopy(record.payload);
      draft.author = record.payload.author;
      draft.reviewer = record.payload.reviewer;
      draft.taskId = record.payload.task_id || taskId;
      draft.instructionId = record.payload.instruction_id || instructionId;
      draft.instructionRevision = record.payload.instruction_revision ?? instructionRevision;
      draft.dirty = false;
      replaceRecord(record);
      clearConflict();
      renderInstruction();
      renderIdentity();
      renderHarnessOptions();
      setMessage(`Instruction saved at revision ${record.revision} (${record.payload.review_state}).`, "good");
      return true;
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return false;
      handleSaveError(error, "instruction", draft.recordId);
      return false;
    }
  }

  function newLabel() {
    const recording = Boolean(state.audio.recorder && state.audio.recorder.state === "recording");
    if (
      (labelHasUnsaved() || recording) &&
      !window.confirm(recording ? "Discard the active recording and current draft?" : "Discard the current timed-label draft?")
    ) {
      return;
    }
    state.label = emptyLabelDraft();
    $("label-kind").value = "action_segment";
    $("label-phase").value = "";
    $("label-meaning").value = "";
    $("label-outcome").value = "unknown";
    $("label-text").value = "";
    let start = state.episodeTime;
    if (state.duration !== null && start >= state.duration) {
      start = Math.max(0, state.duration - 0.05);
    }
    const end =
      state.duration === null
        ? ""
        : Math.min(state.duration, start + Math.max(0.001, Math.min(0.5, state.duration - start)));
    $("label-start").value = start.toFixed(3);
    $("label-end").value = end === "" ? "" : end.toFixed(3);
    $("label-reviewer").value = "";
    resetAudio();
    renderLabelState();
    renderDirtyUi();
  }

  function loadLabel(recordId, force = false) {
    const recording = Boolean(state.audio.recorder && state.audio.recorder.state === "recording");
    if (
      !force &&
      (labelHasUnsaved() || recording) &&
      !window.confirm(recording ? "Discard the active recording and current draft?" : "Discard the current timed-label draft?")
    ) {
      return;
    }
    const record = state.records.find((item) => item.record_id === recordId && item.kind === "annotation");
    if (!record) return;
    const payload = record.payload || {};
    $("label-kind").value = payload.annotation_kind || "action_segment";
    $("label-phase").value = payload.phase || "";
    $("label-meaning").value = payload.meaning || "";
    $("label-outcome").value = payload.outcome || "unknown";
    $("label-start").value = payload.interval?.start_s ?? "";
    $("label-end").value = payload.interval?.end_s ?? "";
    $("label-text").value = payload.text || "";
    $("label-reviewer").value = payload.reviewer || "";
    state.label = {
      recordId: record.record_id,
      revision: record.revision,
      saved: deepCopy(payload),
      dirty: false,
      author: payload.author || "local-reviewer",
    };
    resetAudio();
    if (payload.audio_ref) {
      state.audio.mediaId = payload.audio_ref;
      state.audio.url = `/api/media/${encodeURIComponent(payload.audio_ref)}`;
      state.audio.dirty = false;
    }
    updateAudioUi();
    renderLabelState();
    renderDirtyUi();
  }

  function markLabelDirty() {
    if (!state.label) state.label = emptyLabelDraft();
    state.label.dirty = true;
    renderLabelState();
    renderDirtyUi();
  }

  function markIdentityDirty() {
    if (!state.instruction) return;
    state.instruction.taskId = projectTaskIdValue() || "";
    state.instruction.instructionId = projectInstructionIdValue() || "";
    const saved = state.instruction.savedPayload || {};
    const identityChanged =
      (state.instruction.taskId || null) !== (saved.task_id ?? null) ||
      (state.instruction.instructionId || null) !== (saved.instruction_id ?? null);
    const textChanged = $("instruction-text").value.trim() !== state.instruction.savedText;
    state.instruction.dirty = identityChanged || textChanged;
    if (state.label) state.label.dirty = hasLabelChanges();
    renderInstruction();
    renderLabelState();
    renderDirtyUi();
  }

  function validateInterval(start, end) {
    if (state.duration === null) {
      setMessage("Unknown episode duration blocks timed annotation. The interval cannot be bounded.", "warn", 0);
      return false;
    }
    if (start === null || end === null || !Number.isFinite(start) || !Number.isFinite(end)) {
      setMessage("Start and end must be finite episode seconds.", "error");
      return false;
    }
    if (!(0 <= start && start < end && end <= state.duration)) {
      setMessage(`Interval must satisfy 0 <= start < end <= ${fmt(state.duration, 3)} s.`, "error");
      return false;
    }
    return true;
  }

  async function saveLabel(approve) {
    const label = state.label;
    if (!label) return false;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    if (state.audio.recorder && state.audio.recorder.state === "recording") {
      setMessage("Stop or discard the active recording before saving the label.", "warn");
      return false;
    }
    if (!approve && label.saved && !hasLabelChanges()) {
      setMessage("No label changes to save.", "warn");
      return false;
    }
    const kind = $("label-kind").value;
    const text = $("label-text").value.trim();
    const start = num($("label-start").value);
    const end = num($("label-end").value);
    const reviewer = $("label-reviewer").value.trim();
    if (!text) {
      setMessage("Label text cannot be empty. Manual text is the label.", "error");
      return false;
    }
    if (!validateInterval(start, end)) return false;
    if (approve && !reviewer) {
      setMessage("A nonempty reviewer is required to approve.", "error");
      return false;
    }
    if (approve && hasLabelChanges()) {
      setMessage("Save the changed label first, then approve the unchanged revision in a separate save.", "warn");
      return false;
    }
    if (approve && !label.saved) {
      setMessage("Save the timed-label draft first; approval is a separate save.", "warn");
      return false;
    }

    let audioRef = state.audio.mediaId || null;
    if (state.audio.blob && !state.audio.mediaId) {
      $("audio-status").textContent = "Uploading audio before linking the annotation…";
      try {
        const stored = await API.uploadAudio(key, state.audio.blob, state.audio.mime || "audio/webm");
        if (generation !== state.loadGeneration || key !== state.episodeKey) return true;
        state.audio.mediaId = stored.media_id;
        state.audio.contentType = stored.content_type;
        state.audio.blob = null;
        audioRef = stored.media_id;
        updateAudioUi();
      } catch (error) {
        $("audio-status").textContent = `Audio upload failed (${error.status || "network"}): ${error.message}. Text/draft retained; no saved approval was claimed.`;
        setMessage("Audio upload failed. The text draft is retained; discard the clip or retry before saving.", "error", 0);
        return false;
      }
    }

    const content = currentLabelContent();
    const payload = {
      annotation_kind: content.annotation_kind,
      interval: content.interval,
      text: content.text,
      phase: content.phase,
      meaning: content.meaning,
      outcome: content.outcome,
      task_id: content.task_id,
      instruction_id: content.instruction_id,
      instruction_revision: content.instruction_revision,
      audio_ref: audioRef,
      capture_context: content.capture_context,
      review_state: approve ? "approved" : "unreviewed",
      author: label.author || "local-reviewer",
      reviewer: approve ? reviewer : null,
      plan_step_ref: content.plan_step_ref,
    };
    if (!label.recordId) label.recordId = nowId(`ann-${kind}`);
    const recordId = label.recordId;
    try {
      const record = await saveRecord("annotation", recordId, payload, label.revision, key);
      if (generation !== state.loadGeneration || key !== state.episodeKey) return true;
      state.label = {
        recordId: record.record_id,
        revision: record.revision,
        saved: deepCopy(record.payload),
        dirty: false,
        author: record.payload.author,
      };
      state.audio.blob = null;
      state.audio.dirty = false;
      replaceRecord(record);
      clearConflict();
      renderLabels();
      renderLabelState();
      renderHarnessOptions();
      updateAudioUi();
      setMessage(`Timed label saved at revision ${record.revision} (${record.payload.review_state}).`, "good");
      return true;
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return false;
      handleSaveError(error, "label", recordId);
      return false;
    }
  }

  async function saveErrorEvent(event) {
    if (event) event.preventDefault();
    if (!requireEpisode("error-status")) return false;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    const description = $("error-description").value.trim();
    if (!description) {
      $("error-status").textContent = "Description is required.";
      return false;
    }
    const start = num($("error-start").value);
    const end = num($("error-end").value);
    let interval = null;
    let point = null;
    if (start !== null && end !== null) {
      if (!validateInterval(start, end)) return false;
      interval = { start_s: start, end_s: end };
    } else if (start !== null) {
      if (state.duration !== null && (start < 0 || start > state.duration)) {
        $("error-status").textContent = `Point must be within 0–${fmt(state.duration, 3)} s.`;
        return false;
      }
      point = start;
    } else if (end !== null) {
      $("error-status").textContent = "Provide a start time for the point or interval.";
      return false;
    }
    const evidence = $("error-evidence")
      .value.split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    const payload = {
      category: "task",
      code: $("error-code").value,
      interval,
      point_s: point,
      evidence_refs: evidence,
      description,
      suspected_cause: $("error-cause").value.trim() || null,
      confirmation: $("error-confirmation").value,
      author: "local-reviewer",
      recovery_ref: $("error-recovery").value.trim() || null,
    };
    if (!state.errorRecordId) state.errorRecordId = nowId("error");
    try {
      const record = await saveRecord("error_event", state.errorRecordId, payload, 0, key);
      if (generation !== state.loadGeneration || key !== state.episodeKey) return true;
      replaceRecord(record);
      state.errorDirty = false;
      state.errorRecordId = null;
      resetErrorForm();
      renderErrors();
      renderDirtyUi();
      $("error-status").textContent = "Error event saved.";
      setMessage("Human task-error event saved separately from automated findings.", "good");
      return true;
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return false;
      handleSaveError(error, "error", state.errorRecordId);
      $("error-status").textContent = `Save failed: ${error.message}`;
      return false;
    }
  }

  function resetErrorForm() {
    $("error-form").reset();
    $("error-code").value = "missed_grasp";
    $("error-confirmation").value = "proposed";
    $("error-status").textContent = "";
    state.errorDirty = false;
    state.errorRecordId = null;
  }

  async function saveFindingReview(event) {
    if (event) event.preventDefault();
    const ref = state.selectedFinding;
    if (!ref) return false;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    const recordId = `fr-${safeId(ref.runId)}-${safeId(ref.checkId)}-${ref.index}`;
    const existing = state.records.find((record) => record.record_id === recordId && record.kind === "finding_review");
    const payload = {
      report_run_id: ref.runId,
      check_id: ref.checkId,
      finding_index: ref.index,
      finding_ref: { run_id: ref.runId, check_id: ref.checkId, finding_index: ref.index },
      finding: deepCopy(ref.finding),
      decision: $("finding-decision").value,
      author: $("finding-author").value.trim() || "local-reviewer",
      note: $("finding-note").value.trim(),
    };
    try {
      const record = await saveRecord(
        "finding_review",
        recordId,
        payload,
        existing ? existing.revision : 0,
        key,
      );
      if (generation !== state.loadGeneration || key !== state.episodeKey) return true;
      replaceRecord(record);
      state.findingDirty = false;
      $("finding-status").textContent = `Disposition saved at revision ${record.revision}.`;
      renderValidation();
      renderDirtyUi();
      setMessage("Finding disposition saved separately from human task-error records.", "good");
      return true;
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return false;
      $("finding-status").textContent = `Save failed: ${error.message}`;
      handleSaveError(error, "finding", recordId);
      return false;
    }
  }

  // ---------------------------------------------------------------- conflict
  async function reloadConflict() {
    if (!state.conflict) return;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    try {
      const records = await API.get(episodePathFor(key, "/records"));
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      state.records = records;
      const latest = state.records.find((record) => record.record_id === state.conflict.recordId);
      if (!latest) {
        $("conflict-latest").textContent = "Latest record was not found. The draft is retained; save again only after deciding how to proceed.";
        return;
      }
      if (state.conflict.target === "instruction") {
        state.instruction.revision = latest.revision;
        state.instruction.savedPayload = deepCopy(latest.payload);
        state.instruction.savedText = latest.payload.text || "";
        state.instruction.instructionRevision = latest.payload.instruction_revision;
        state.instruction.dirty = $("instruction-text").value.trim() !== state.instruction.savedText;
        renderInstruction();
      } else if (state.conflict.target === "label") {
        state.label.revision = latest.revision;
        state.label.saved = deepCopy(latest.payload);
        state.label.dirty = true;
        renderLabelState();
      }
      $("conflict-latest").textContent = `Rebased onto saved revision ${latest.revision}; your draft is retained. Saving will create revision ${latest.revision + 1}.`;
      setMessage(`Rebased onto revision ${latest.revision}. Review the retained draft before saving.`, "warn", 0);
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      setMessage(`Could not reload latest records: ${error.message}`, "error", 0);
    }
  }

  function reviewConflictLatest() {
    if (!state.conflict) return;
    const latest = state.records.find((record) => record.record_id === state.conflict.recordId);
    if (!latest) {
      $("conflict-latest").textContent = "Latest record was not found in the loaded records. Reload records first.";
      return;
    }
    const box = $("conflict-latest");
    box.textContent = JSON.stringify({ record_id: latest.record_id, revision: latest.revision, payload: latest.payload }, null, 2);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary";
    button.textContent = "Use latest in editor (discard draft)";
    button.addEventListener("click", () => {
      if (state.conflict.target === "instruction") {
        state.instruction.revision = latest.revision;
        state.instruction.savedPayload = deepCopy(latest.payload);
        state.instruction.savedText = latest.payload.text || "";
        state.instruction.draftText = latest.payload.text || "";
        state.instruction.instructionRevision = latest.payload.instruction_revision;
        state.instruction.dirty = false;
        renderInstruction();
      } else if (state.conflict.target === "label") {
        loadLabel(latest.record_id, true);
      }
      clearConflict();
    });
    box.appendChild(document.createElement("br"));
    box.appendChild(button);
  }

  // ---------------------------------------------------------------- validation
  async function runValidation() {
    if (!requireEpisode("validation-status")) return;
    const raw = $("validation-config").value.trim();
    let config = null;
    if (raw) {
      try {
        config = JSON.parse(raw);
      } catch (error) {
        $("validation-status").textContent = `Config JSON is invalid: ${error.message}`;
        return;
      }
      if (config === null || typeof config !== "object" || Array.isArray(config)) {
        $("validation-status").textContent = "Config must be a JSON object.";
        return;
      }
    }
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    $("validation-status").textContent = "Running injected validation checker…";
    let report;
    try {
      report = await API.post(episodePathFor(key, "/validate"), { config });
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      if (error.status === 503) {
        $("validation-status").textContent = "Validation is unavailable (503): no checker was composed. Review remains usable.";
      } else {
        $("validation-status").textContent = `Validation failed (${error.status || "network"}): ${error.message}`;
      }
      return;
    }
    if (generation !== state.loadGeneration || key !== state.episodeKey) return;
    state.validation = report;
    state.selectedFinding = null;
    state.findingDirty = false;
    renderValidation();
    setMessage(`Validation report ${state.validation.run_id} saved as immutable evidence.`, "good");
    try {
      const records = await API.get(episodePathFor(key, "/records"));
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      state.records = records;
      renderValidation();
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      setMessage(
        `Validation report ${report.run_id} was saved, but refreshing the record list failed: ${error.message}.`,
        "warn",
        0,
      );
    }
  }

  // ---------------------------------------------------------------- faults
  function renderFaultResult(result) {
    const summary = $("fault-summary");
    const casesBox = $("fault-cases");
    const badge = $("fault-injected-badge");
    const download = $("download-faults");
    if (!result) {
      summary.innerHTML = "";
      casesBox.innerHTML = "";
      badge.classList.add("hidden");
      download.disabled = true;
      return;
    }
    badge.classList.remove("hidden");
    download.disabled = false;
    const counts = result.summary || {};
    summary.innerHTML = `
      <p><strong>Controlled faults on injected deep copies.</strong> The source recording is unchanged; a detection does not mean public footage is corrupt.</p>
      <table>
        <thead><tr><th>Eligible</th><th>Detected</th><th>Missed</th><th>Skipped</th><th>Errors</th></tr></thead>
        <tbody><tr>
          <td>${esc(counts.eligible ?? 0)}</td><td>${esc(counts.detected ?? 0)}</td>
          <td>${esc(counts.missed ?? 0)}</td><td>${esc(counts.skipped ?? 0)}</td>
          <td>${esc(counts.errors ?? 0)}</td>
        </tr></tbody>
      </table>`;
    const cases = Array.isArray(result.cases) ? result.cases : [];
    casesBox.innerHTML = cases
      .map((item) => {
        const outcome = String(item.outcome || "skipped");
        const cls =
          outcome === "detected"
            ? "approved"
            : outcome === "missed" || outcome === "error"
              ? "rejected"
              : "unreviewed";
        const observed = Array.isArray(item.observed_codes) ? item.observed_codes : [];
        const injected = Array.isArray(item.injected_sample_ids) ? item.injected_sample_ids : [];
        return `
          <div class="list-item ${cls}">
            <div class="top"><span class="title">${esc(item.case_id)} · ${esc(outcome)}</span><span class="sub">expected ${esc(item.expected_code)}</span></div>
            <div>observed: ${esc(observed.join(", ") || "none")}</div>
            <div class="sub">injected samples: ${esc(injected.join(", ") || "none")} · ${esc(item.reason || "")}</div>
          </div>`;
      })
      .join("");
  }

  async function runFaultTests() {
    if (!requireEpisode("fault-status")) return;
    const raw = $("fault-config").value.trim();
    let config = null;
    if (raw) {
      try {
        config = JSON.parse(raw);
      } catch (error) {
        $("fault-status").textContent = `Fault config JSON is invalid: ${error.message}`;
        return;
      }
      if (config === null || typeof config !== "object" || Array.isArray(config)) {
        $("fault-status").textContent = "Fault config must be a JSON object.";
        return;
      }
    }
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    $("fault-status").textContent = "Running controlled faults on deep copies…";
    try {
      const result = await API.post(episodePathFor(key, "/fault-tests"), { config });
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      state.faultResult = result;
      renderFaultResult(result);
      $("fault-status").textContent =
        "Controlled fault suite completed on injected copies. Original source files and public footage are unchanged.";
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      if (error.status === 503) {
        $("fault-status").textContent =
          "Controlled fault tests are unavailable (503): no fault runner was composed. Review and export remain usable.";
      } else {
        $("fault-status").textContent = `Fault suite failed (${error.status || "network"}): ${error.message}`;
      }
    }
  }

  function downloadJson(filename, value) {
    const blob = new Blob([JSON.stringify(value, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  function downloadFaultEvidence() {
    if (!state.faultResult) return;
    downloadJson(`fault-evidence-${safeId(state.faultResult.run_id)}.json`, state.faultResult);
  }

  // ---------------------------------------------------------------- export
  function renderExportResult(result, isExport) {
    const box = $("export-result");
    if (!result) {
      box.innerHTML = "";
      return;
    }
    const eligibility = result.eligibility || {};
    const included = Array.isArray(result.included_records) ? result.included_records : [];
    const excluded = Array.isArray(result.excluded_records) ? result.excluded_records : [];
    const limitations = Array.isArray(result.limitations) ? result.limitations : [];
    const reasons = Array.isArray(eligibility.reasons) ? eligibility.reasons : [];
    const assets = Array.isArray(result.asset_refs) ? result.asset_refs : [];

    box.innerHTML = `
      <p>Eligibility <span class="badge badge-${eligibility.status === "eligible" ? "good" : eligibility.status === "blocked" ? "bad" : "warn"}">${esc(eligibility.status || "undecided")}</span>
      · purpose ${esc(result.purpose)} · robot_action_candidate <strong>${esc(String(eligibility.robot_action_candidate ?? false))}</strong>
      ${isExport && result.export_id ? `· export <span class="mono">${esc(result.export_id)}</span>` : "· preview writes nothing"}</p>
      ${isExport && result.manifest_media_id ? `<p><a href="/api/media/${encodeURIComponent(result.manifest_media_id)}" target="_blank" rel="noopener">Open exported manifest through registered media route</a> <span class="hint">(manifest_path is hidden by the HTTP boundary)</span></p>` : ""}
      <h3>Included records</h3>
      ${
        included.length
          ? `<table><thead><tr><th>Kind</th><th>Record ID</th><th>Revision</th></tr></thead><tbody>${included
              .map((item) => `<tr><td>${esc(item.kind)}</td><td class="mono">${esc(item.record_id)}</td><td>${esc(item.revision)}</td></tr>`)
              .join("")}</tbody></table>`
          : '<p class="hint">No records included.</p>'
      }
      <h3>Excluded records and reasons</h3>
      ${
        excluded.length
          ? `<table><thead><tr><th>Kind</th><th>Record ID</th><th>Revision</th><th>Reasons</th></tr></thead><tbody>${excluded
              .map(
                (item) =>
                  `<tr><td>${esc(item.kind)}</td><td class="mono">${esc(item.record_id)}</td><td>${esc(item.revision)}</td><td>${esc(
                    (item.reasons || []).map((reason) => `${reason.code}: ${reason.message}`).join("; "),
                  )}</td></tr>`,
              )
              .join("")}</tbody></table>`
          : '<p class="hint">No records excluded.</p>'
      }
      <h3>Missing training requirements and limitations</h3>
      ${
        limitations.length || reasons.length
          ? `<ul>${limitations
              .map((item) => `<li><strong>${esc(item.code)}</strong>: ${esc(item.message)}</li>`)
              .join("")}${reasons
              .map((item) => `<li><strong>${esc(item.code)}</strong>: ${esc(item.message)}</li>`)
              .join("")}</ul>`
          : '<p class="hint">No additional limitations reported.</p>'
      }
      <h3>Asset references</h3>
      ${
        assets.length
          ? `<table><thead><tr><th>Media ID</th><th>Role</th><th>Availability</th></tr></thead><tbody>${assets
              .map((item) => `<tr><td class="mono">${esc(item.media_id)}</td><td>${esc(item.role)}</td><td>${esc(item.availability)}</td></tr>`)
              .join("")}</tbody></table>`
          : '<p class="hint">No asset references reported.</p>'
      }`;
  }

  function renderExportOptions() {
    const list = $("export-id-options");
    list.innerHTML = state.exportIds
      .map((exportId) => `<option value="${esc(exportId)}"></option>`)
      .join("");
  }

  function rememberExportId(exportId) {
    if (!exportId) return;
    if (!state.exportIds.includes(exportId)) state.exportIds.unshift(exportId);
    state.exportIds = state.exportIds.slice(0, 20);
    renderExportOptions();
    $("export-id-input").value = exportId;
  }

  function renderReopenedExport(result) {
    const box = $("reopen-result");
    const manifestButton = $("download-reopen-manifest");
    const recordsButton = $("download-reopen-records");
    if (!result) {
      box.innerHTML = "";
      manifestButton.disabled = true;
      recordsButton.disabled = true;
      return;
    }
    const manifest = result.manifest || {};
    const records = Array.isArray(result.records) ? result.records : [];
    const assets = Array.isArray(result.assets) ? result.assets : [];
    const included = Array.isArray(manifest.included_records) ? manifest.included_records : [];
    manifestButton.disabled = false;
    recordsButton.disabled = false;
    box.innerHTML = `
      <p>Archived export <span class="mono">${esc(manifest.export_id)}</span> · purpose ${esc(manifest.purpose)} · episode ${esc(manifest.episode_key)}.
      Archived revisions do not change when the active annotation moves on.</p>
      <h3>Archived record revisions</h3>
      ${
        records.length
          ? `<table><thead><tr><th>Kind</th><th>Record ID</th><th>Revision</th><th>Review</th></tr></thead><tbody>${records
              .map(
                (record) =>
                  `<tr><td>${esc(record.kind)}</td><td class="mono">${esc(record.record_id)}</td><td>${esc(record.revision)}</td><td>${esc(record.payload?.review_state || record.payload?.test_mode || "n/a")}</td></tr>`,
              )
              .join("")}</tbody></table>`
          : '<p class="hint">No archived records in this export.</p>'
      }
      <h3>Included references</h3>
      ${
        included.length
          ? `<table><thead><tr><th>Kind</th><th>Record ID</th><th>Revision</th></tr></thead><tbody>${included
              .map((item) => `<tr><td>${esc(item.kind)}</td><td class="mono">${esc(item.record_id)}</td><td>${esc(item.revision)}</td></tr>`)
              .join("")}</tbody></table>`
          : '<p class="hint">No included references.</p>'
      }
      <h3>Assets</h3>
      ${
        assets.length
          ? `<table><thead><tr><th>Media ID</th><th>Role</th><th>Availability</th></tr></thead><tbody>${assets
              .map((asset) => `<tr><td class="mono">${esc(asset.media_id)}</td><td>${esc(asset.role)}</td><td>${esc(asset.availability)}</td></tr>`)
              .join("")}</tbody></table>`
          : '<p class="hint">No assets reported.</p>'
      }
      <p class="hint">Filesystem paths are hidden by the HTTP boundary; retrieve the manifest through its registered media ID.</p>`;
  }

  async function reopenExport() {
    if (!requireEpisode("reopen-status")) return;
    const exportId = $("export-id-input").value.trim();
    if (!exportId) {
      $("reopen-status").textContent = "Enter an export ID to reopen.";
      return;
    }
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    $("reopen-status").textContent = "Reopening archived export…";
    try {
      const result = await API.get(`/api/exports/${encodeURIComponent(exportId)}`);
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      state.reopenedExport = result;
      rememberExportId(exportId);
      renderReopenedExport(result);
      $("reopen-status").textContent =
        "Archived export reopened. It reflects the exact record revisions selected when the export was written.";
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      if (error.status === 404) {
        $("reopen-status").textContent = "No export with that ID is registered in this workspace.";
      } else if (error.status === 422) {
        $("reopen-status").textContent = `Export ID is not a valid identifier: ${error.message}`;
      } else {
        $("reopen-status").textContent = `Reopen failed (${error.status || "network"}): ${error.message}`;
      }
    }
  }

  function downloadReopenedManifest() {
    if (!state.reopenedExport) return;
    const manifest = state.reopenedExport.manifest || {};
    downloadJson(`manifest-${safeId(manifest.export_id)}.json`, manifest);
  }

  function downloadReopenedRecords() {
    if (!state.reopenedExport) return;
    const manifest = state.reopenedExport.manifest || {};
    downloadJson(`archived-records-${safeId(manifest.export_id)}.json`, {
      export_id: manifest.export_id,
      records: state.reopenedExport.records || [],
    });
  }

  async function previewExport() {
    if (!requireEpisode("export-status")) return;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    const purpose = $("export-purpose").value;
    $("export-status").textContent = "Building export preview…";
    try {
      const preview = await API.post(episodePathFor(key, "/export-preview"), { purpose });
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      state.lastExport = preview;
      renderExportResult(preview, false);
      $("export-status").textContent = "Preview only: no export or manifest was written. Check revisions, exclusions, and missing requirements before exporting.";
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      $("export-status").textContent = `Preview failed (${error.status || "network"}): ${error.message}`;
    }
  }

  async function runExport() {
    if (!requireEpisode("export-status")) return;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    const purpose = $("export-purpose").value;
    $("export-status").textContent = "Saving export through the pipeline…";
    try {
      const result = await API.post(episodePathFor(key, "/exports"), { purpose });
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      state.lastExport = result;
      renderExportResult(result, true);
      if (result.export_id) rememberExportId(result.export_id);
      $("export-status").textContent = "Export saved locally. It is not a claim of training readiness.";
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      $("export-status").textContent = `Export failed (${error.status || "network"}): ${error.message}`;
    }
  }

  // ---------------------------------------------------------------- harness
  function renderHarnessResult(run) {
    const box = $("harness-result");
    if (!run) {
      box.innerHTML = "";
      return;
    }
    const plan = run.plan || {};
    const blockers = Array.isArray(run.blockers) ? run.blockers : [];
    const validation = run.action_validation || {};
    const steps = Array.isArray(plan.steps) ? plan.steps : [];
    box.innerHTML = `
      <p>Mode <span class="badge badge-warn">${esc(run.mode)}</span> · execution_allowed <strong>${esc(String(run.execution_allowed))}</strong> · episode ${esc(run.episode_key ?? "null")} · run <span class="mono">${esc(run.run_id)}</span></p>
      <p>Plan status <span class="${statusClass(plan.status)}">${esc(plan.status || "unknown")}</span> · plan_id <span class="mono">${esc(plan.plan_id || "")}</span> · action_validation <span class="${statusClass(validation.state)}">${esc(validation.state || "unknown")}</span></p>
      <h3>Blockers</h3>
      ${
        blockers.length
          ? `<ul>${blockers.map((blocker) => `<li><strong>${esc(blocker.code)}</strong>: ${esc(blocker.message)}</li>`).join("")}</ul>`
          : '<p class="hint">No blockers reported.</p>'
      }
      <h3>Symbolic steps</h3>
      <p class="hint">Returned template steps and declared dependencies, not robot motion or a grounded trajectory.</p>
      ${steps.length ? `<ol class="plan-steps">${steps.map((step) => `
        <li><strong>${esc(step.step_id)} — ${esc(String(step.skill || "").replaceAll("_", " "))}</strong>
          <p>${esc(Object.entries(step.arguments || {}).map(([key, value]) => `${key}: ${typeof value === "string" ? value : JSON.stringify(value)}`).join(" · "))}</p>
          <p class="muted">Depends on: ${esc((step.depends_on || []).join(", ") || "none")}<br>
          Completion: ${esc((step.completion_conditions || []).join(", ") || "not declared")}</p>
        </li>`).join("")}</ol>` : '<p class="hint">No symbolic steps were returned.</p>'}
      <p class="hint">Mock output can never become expert supervision or authorize execution. No robot controls are exposed.</p>
      <details class="disclosure"><summary>Inspect structured run</summary>
        <pre>${esc(JSON.stringify({ plan, action_validation: validation, mock_action: run.mock_action, blockers }, null, 2))}</pre>
      </details>`;
  }

  async function submitHarness() {
    if (!requireEpisode("harness-status")) return;
    const generation = state.loadGeneration;
    const key = state.episodeKey;
    const selected = $("harness-instruction").value;
    const approved = state.records.find(
      (record) =>
        record.record_id === selected &&
        record.kind === "annotation" &&
        record.payload?.annotation_kind === "instruction" &&
        record.payload?.review_state === "approved",
    );
    const task = state.bundle.task || {};
    const projectTaskId =
      projectTaskIdValue() ||
      approved?.payload?.task_id ||
      state.instruction?.taskId ||
      task.task_id ||
      null;
    if (!projectTaskId) {
      $("harness-status").textContent =
        "Confirm a project task ID before submitting a mock harness request. The publisher task_id may be null.";
      return;
    }
    let instructionRef = null;
    let prompt = task.text || "";
    if (selected) {
      if (!approved) {
        $("harness-status").textContent = "The selected instruction is not an approved annotation revision.";
        return;
      }
      const instructionId = approved.payload.instruction_id || projectInstructionIdValue();
      const instructionRevision = approved.payload.instruction_revision;
      if (
        typeof instructionId !== "string" ||
        !instructionId ||
        !Number.isInteger(instructionRevision) ||
        instructionRevision < 1
      ) {
        $("harness-status").textContent =
          "This approved instruction has no bindable semantic instruction reference. Save and approve it with the project instruction ID first.";
        return;
      }
      instructionRef = {
        record_id: approved.record_id,
        revision: approved.revision,
        instruction_id: instructionId,
        instruction_revision: instructionRevision,
      };
      prompt = approved.payload.text;
    }
    const request = {
      schema_version: "rebot.parallel/1",
      run_id: nowId("harness"),
      mode: "mock",
      prompt,
      task_id: projectTaskId,
      instruction_ref: instructionRef,
    };
    $("harness-status").textContent = "Submitting mock harness request…";
    let run;
    try {
      run = await API.post(episodePathFor(key, "/harness"), request);
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      if (error.status === 503) {
        $("harness-status").textContent = "Mock harness is unavailable (503): no harness was composed. Review and export remain usable.";
      } else {
        $("harness-status").textContent = `Harness request failed (${error.status || "network"}): ${error.message}`;
      }
      return;
    }
    if (generation !== state.loadGeneration || key !== state.episodeKey) return;
    state.lastHarness = run;
    renderHarnessResult(run);
    $("harness-status").textContent = `Mock run ${run.run_id} saved as immutable evidence. Mode mock; execution is not allowed.`;
    try {
      const records = await API.get(episodePathFor(key, "/records"));
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      state.records = records;
    } catch (error) {
      if (generation !== state.loadGeneration || key !== state.episodeKey) return;
      setMessage(
        `Mock run ${run.run_id} was saved, but refreshing the record list failed: ${error.message}.`,
        "warn",
        0,
      );
    }
  }

  // ---------------------------------------------------------------- navigation
  function requestNavigation(action) {
    if (!hasUnsaved()) {
      action();
      return;
    }
    state.pendingNav = action;
    $("nav-status").textContent = "";
    $("nav-dialog").classList.remove("hidden");
  }

  function closeNavDialog() {
    $("nav-dialog").classList.add("hidden");
    state.pendingNav = null;
    $("episode-select").value = state.episodeKey || "";
  }

  async function saveAllDrafts() {
    if (state.audio.recorder && state.audio.recorder.state === "recording") {
      $("nav-status").textContent = "Stop or discard the active recording before saving drafts.";
      return false;
    }
    $("nav-status").textContent = "Saving drafts…";
    if (state.instruction?.dirty && !(await saveInstruction(false))) {
      $("nav-status").textContent = "Instruction draft could not be saved. Resolve the error before leaving.";
      return false;
    }
    if (labelHasUnsaved() && !(await saveLabel(false))) {
      $("nav-status").textContent = "Timed-label draft could not be saved. Resolve the error before leaving.";
      return false;
    }
    if (state.findingDirty && !(await saveFindingReview(null))) {
      $("nav-status").textContent = "Finding review could not be saved. Resolve the error before leaving.";
      return false;
    }
    if (state.errorDirty && !(await saveErrorEvent(null))) {
      $("nav-status").textContent = "Error-event draft could not be saved. Resolve the error before leaving.";
      return false;
    }
    return true;
  }

  function discardAllDrafts() {
    if (state.instruction) {
      state.instruction.draftText = state.instruction.savedText;
      state.instruction.dirty = false;
      renderInstruction();
    }
    if (state.label?.saved) {
      loadLabel(state.label.recordId, true);
    } else {
      state.label = emptyLabelDraft();
      $("label-text").value = "";
      $("label-start").value = "";
      $("label-end").value = "";
      $("label-phase").value = "";
      $("label-meaning").value = "";
      $("label-outcome").value = "unknown";
      resetAudio();
      renderLabelState();
    }
    resetErrorForm();
    state.findingDirty = false;
    $("finding-decision").value = "accepted";
    $("finding-note").value = "";
    clearConflict();
    renderDirtyUi();
  }

  // ---------------------------------------------------------------- events
  function bindEvents() {
    $("trace-details").addEventListener("toggle", () => {
      if ($("trace-details").open) drawTraces();
    });
    $("trace-channel").addEventListener("change", drawTraces);
    $("trace-canvas").addEventListener("click", (event) => {
      const canvas = $("trace-canvas");
      const x = event.clientX - canvas.getBoundingClientRect().left;
      const left = Number(canvas.dataset.plotLeft);
      const right = Number(canvas.dataset.plotRight);
      if (Number.isFinite(left) && Number.isFinite(right) && right > left && x >= left && x <= right) {
        seekEpisode((x - left) / (right - left) * traceDuration(state.bundle));
      }
    });
    $("download-episode-bundle").addEventListener("click", () => {
      if (state.bundle) downloadJson(`${state.episodeKey}-episode-bundle.json`, state.bundle);
    });
    $("episode-select").addEventListener("change", (event) => {
      const key = event.target.value;
      requestNavigation(() => loadEpisode(key));
    });
    $("refresh-episodes").addEventListener("click", () => loadEpisodes());
    $("episode-list").addEventListener("click", (event) => {
      const button = event.target.closest("[data-episode-key]");
      if (!button) return;
      requestNavigation(() => loadEpisode(button.dataset.episodeKey));
    });

    $("camera-tabs").addEventListener("click", (event) => {
      const button = event.target.closest("[data-camera-index]");
      if (!button) return;
      loadCamera(Number(button.dataset.cameraIndex), true);
    });

    $("play-pause").addEventListener("click", togglePlayback);
    $("playhead").addEventListener("input", (event) => seekEpisode(event.target.value));
    $("episode-video").addEventListener("loadedmetadata", onVideoMetadata);
    $("episode-video").addEventListener("timeupdate", onVideoTimeUpdate);
    $("episode-video").addEventListener("ended", () => {
      state.playing = false;
      updateTransport();
    });
    $("episode-video").addEventListener("error", onVideoError);

    $("instruction-text").addEventListener("input", (event) => {
      if (!state.instruction) return;
      state.instruction.draftText = event.target.value;
      state.instruction.dirty = event.target.value.trim() !== state.instruction.savedText;
      renderInstruction();
    });
    $("save-instruction").addEventListener("click", () => saveInstruction(false));
    $("approve-instruction").addEventListener("click", () => saveInstruction(true));
    ["project-task-id", "project-instruction-id"].forEach((id) => {
      $(id).addEventListener("input", markIdentityDirty);
    });

    ["label-kind", "label-phase", "label-start", "label-end", "label-meaning", "label-outcome", "label-text"].forEach((id) => {
      $(id).addEventListener("input", () => { markLabelDirty(); drawTraces(); });
      $(id).addEventListener("change", () => { markLabelDirty(); drawTraces(); });
    });
    $("new-label").addEventListener("click", newLabel);
    $("save-label").addEventListener("click", () => saveLabel(false));
    $("approve-label").addEventListener("click", () => saveLabel(true));
    $("label-list").addEventListener("click", (event) => {
      const button = event.target.closest("[data-edit-label]");
      if (button) loadLabel(button.dataset.editLabel);
    });

    $("record-audio").addEventListener("click", startRecording);
    $("stop-audio").addEventListener("click", stopRecording);
    $("listen-audio").addEventListener("click", listenAudio);
    $("discard-audio").addEventListener("click", discardAudio);

    $("run-validation").addEventListener("click", runValidation);
    $("run-faults").addEventListener("click", runFaultTests);
    $("download-faults").addEventListener("click", downloadFaultEvidence);
    $("harness-instruction").addEventListener("change", () => {
      const selected = $("harness-instruction").value;
      const record = state.records.find(
        (item) =>
          item.kind === "annotation" &&
          item.payload?.annotation_kind === "instruction" &&
          item.record_id === selected,
      );
      if (!record) return;
      if (!projectTaskIdValue() && record.payload?.task_id) {
        $("project-task-id").value = record.payload.task_id;
      }
      if (!projectInstructionIdValue() && record.payload?.instruction_id) {
        $("project-instruction-id").value = record.payload.instruction_id;
      }
      markIdentityDirty();
    });
    $("finding-list").addEventListener("click", (event) => {
      const locate = event.target.closest("[data-locate-finding]");
      if (locate) {
        const interval = state.findings[Number(locate.dataset.locateFinding)]?.finding?.interval;
        const t = traceNumber(interval?.start_s);
        if (t !== null && t >= 0 && t < traceDuration(state.bundle)) {
          $("trace-details").open = true;
          seekEpisode(t);
          $("workspace").scrollIntoView({ block: "start" });
        }
        return;
      }
      const button = event.target.closest("[data-finding-index]");
      if (!button) return;
      if (state.findingDirty && !window.confirm("Discard the unsaved finding review?")) return;
      state.findingDirty = false;
      const ref = state.findings[Number(button.dataset.findingIndex)] || null;
      state.selectedFinding = ref;
      if (ref) {
        const existing = findingReviewFor(ref);
        $("finding-status").textContent = "";
        $("finding-decision").value = existing?.payload?.decision || "accepted";
        $("finding-note").value = existing?.payload?.note || "";
        $("finding-author").value = existing?.payload?.author || "local-reviewer";
        renderValidation();
      }
      renderDirtyUi();
    });
    $("finding-review-form").addEventListener("input", () => {
      state.findingDirty = true;
      renderDirtyUi();
    });
    $("finding-review-form").addEventListener("submit", saveFindingReview);

    $("error-form").addEventListener("input", () => {
      state.errorDirty = true;
      renderDirtyUi();
    });
    $("error-form").addEventListener("submit", saveErrorEvent);

    $("preview-export").addEventListener("click", previewExport);
    $("run-export").addEventListener("click", runExport);
    $("reopen-export").addEventListener("click", reopenExport);
    $("download-reopen-manifest").addEventListener("click", downloadReopenedManifest);
    $("download-reopen-records").addEventListener("click", downloadReopenedRecords);
    $("run-harness").addEventListener("click", submitHarness);

    $("conflict-reload").addEventListener("click", reloadConflict);
    $("conflict-review").addEventListener("click", reviewConflictLatest);

    $("nav-save").addEventListener("click", async () => {
      const action = state.pendingNav;
      if (!(await saveAllDrafts())) return;
      $("nav-dialog").classList.add("hidden");
      state.pendingNav = null;
      if (action) action();
    });
    $("nav-discard").addEventListener("click", () => {
      const action = state.pendingNav;
      discardAllDrafts();
      $("nav-dialog").classList.add("hidden");
      state.pendingNav = null;
      if (action) action();
    });
    $("nav-cancel").addEventListener("click", closeNavDialog);

    window.addEventListener("beforeunload", (event) => {
      if (hasUnsaved() || (state.audio.recorder && state.audio.recorder.state === "recording")) {
        event.preventDefault();
        event.returnValue = "";
      }
    });
    window.addEventListener("pagehide", stopCaptureForPageHide);
    window.addEventListener("resize", drawTraces);
  }

  document.addEventListener("DOMContentLoaded", () => {
    window.createApp();
  });
})();
