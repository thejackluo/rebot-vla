(() => {
  "use strict";

  // Named browser entry; also useful for automated/hosted UI smoke checks.
  let started = false;
  window.createApp = function createApp() {
    if (started) return;
    started = true;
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
  };

  const PHASE_ORDER = ["approach", "grasp", "lift", "transport", "place", "release", "retreat", "recover", "other"];
  const TRACE_COLORS = ["#58a6ff", "#3fb950", "#d29922", "#bc8cff", "#39c5cf", "#ff7b72", "#a5d6ff", "#7ee787"];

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
    return {
      recordId: record ? record.record_id : `ann-instruction-${safeId(task.instruction_id || bundle.episode_key)}`,
      revision: record ? record.revision : 0,
      savedText: text,
      draftText: text,
      savedPayload: record ? deepCopy(record.payload) : null,
      author: record?.payload?.author || "local-reviewer",
      reviewer: record?.payload?.reviewer || null,
      instructionRevision: record?.payload?.instruction_revision ?? task.instruction_revision ?? null,
      dirty: false,
    };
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
      task_id: saved.task_id ?? task.task_id ?? null,
      instruction_id: saved.instruction_id ?? task.instruction_id ?? null,
      instruction_revision:
        saved.instruction_revision ??
        state.instruction?.instructionRevision ??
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
    renderCameras();
    renderInstruction();
    renderLabels();
    renderErrors();
    renderValidation();
    renderExportResult(state.lastExport, Boolean(state.lastExport?.export_id));
    renderHarnessOptions();
    renderHarnessResult(state.lastHarness);
    $("export-status").textContent = "No export preview or export in this session.";
    $("harness-status").textContent = "No mock harness run in this session.";
    renderDirtyUi();
    drawTraces();
    updateTransport();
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
    if (!state.episodes.length) {
      container.innerHTML = '<div class="hint">No episodes registered.</div>';
      return;
    }
    container.innerHTML = state.episodes
      .map(
        (episode) => `
        <button type="button" class="episode-item ${episode.episode_key === state.episodeKey ? "active" : ""}" data-episode-key="${esc(episode.episode_key)}">
          ${esc(episode.episode_key)}
          <span class="small">${esc(episode.task_text || "no task text")} · ${esc(episode.outcome || "unknown")} · ${fmt(episode.duration_s)} s</span>
        </button>`,
      )
      .join("");
  }

  function populateEpisodeSelect() {
    const select = $("episode-select");
    select.innerHTML = state.episodes
      .map(
        (episode) =>
          `<option value="${esc(episode.episode_key)}">${esc(episode.episode_key)} — ${esc(episode.task_text || "no task text")}</option>`,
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
        <button type="button" class="tab ${index === state.cameraIndex ? "active" : ""}" data-camera-index="${index}">
          ${esc(camera.camera_id)} <span class="muted">(${esc(camera.availability || "unknown")})</span>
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
                <td class="${statusClass(check.severity)}">${esc(check.severity ?? "null")}</td>
                <td>${esc(check.reason || "")}</td>
                <td class="mono">${esc(JSON.stringify(check.metrics || {}))}</td>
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
                <button type="button" class="secondary" data-finding-index="${index}">Review</button>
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
      const approvedUnchanged =
        instruction.savedPayload?.review_state === "approved" && currentText === instruction.savedText;
      $("save-instruction").disabled = instruction.revision > 0 && currentText === instruction.savedText;
      $("approve-instruction").disabled =
        instruction.revision === 0 || currentText !== instruction.savedText || approvedUnchanged;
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

  // ---------------------------------------------------------------- traces
  function drawTraces() {
    const canvas = $("trace-canvas");
    const legend = $("trace-legend");
    const bundle = state.bundle;
    const streams = bundle?.streams || {};
    const entries = [];
    Object.entries(streams).forEach(([streamName, stream]) => {
      const names = Array.isArray(stream.names) ? stream.names : [];
      const units = Array.isArray(stream.units) ? stream.units : [];
      names.forEach((name, index) => {
        entries.push({
          streamName,
          name,
          unit: units[index] ?? null,
          semantics: stream.semantics ?? "unknown",
          samples: Array.isArray(stream.samples) ? stream.samples : [],
          index,
        });
      });
    });

    legend.innerHTML = entries.length
      ? entries
          .map(
            (entry, index) =>
              `<span><span class="swatch" style="background:${TRACE_COLORS[index % TRACE_COLORS.length]}"></span>${esc(entry.streamName)}/${esc(entry.name)} [${esc(entry.unit ?? "unit unknown")}] · ${esc(entry.semantics)}</span>`,
          )
          .join("")
      : '<span class="hint">No named robot streams. Annotation-only mode is available.</span>';

    const rect = canvas.getBoundingClientRect();
    const width = Math.max(320, Math.round(rect.width));
    const height = Math.max(150, entries.length * 46 + 30);
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.height = `${height}px`;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#0c1219";
    ctx.fillRect(0, 0, width, height);

    if (!entries.length) {
      ctx.fillStyle = "#93a4b8";
      ctx.font = "13px system-ui, sans-serif";
      ctx.fillText("No robot streams — annotation-only mode remains usable.", 18, 32);
      return;
    }

    const pad = { left: 132, right: 18, top: 18, bottom: 20 };
    const plotWidth = width - pad.left - pad.right;
    const duration =
      state.duration ??
      Math.max(
        0.001,
        ...entries.flatMap((entry) =>
          entry.samples.map((sample) => num(sample.t_s)).filter((value) => value !== null),
        ),
      );

    ctx.font = "11px system-ui, sans-serif";
    entries.forEach((entry, row) => {
      const top = pad.top + row * 46;
      const bottom = top + 34;
      const values = entry.samples
        .map((sample) => num(sample.values?.[entry.index]))
        .filter((value) => value !== null);
      let min = values.length ? Math.min(...values) : 0;
      let max = values.length ? Math.max(...values) : 1;
      if (min === max) {
        min -= 0.5;
        max += 0.5;
      }
      ctx.strokeStyle = "#223040";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pad.left, bottom);
      ctx.lineTo(width - pad.right, bottom);
      ctx.stroke();

      ctx.fillStyle = "#c8d5e5";
      ctx.fillText(`${entry.streamName}/${entry.name}`, 8, top + 12);
      ctx.fillStyle = "#93a4b8";
      ctx.fillText(`[${entry.unit ?? "unit unknown"}]`, 8, top + 27);
      ctx.fillText(entry.semantics, 8, top + 40);

      const color = TRACE_COLORS[row % TRACE_COLORS.length];
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      let drawing = false;
      entry.samples.forEach((sample) => {
        const t = num(sample.t_s);
        const value = num(sample.values?.[entry.index]);
        if (t === null || value === null) {
          drawing = false;
          return;
        }
        const x = pad.left + (clamp(t, 0, duration) / duration) * plotWidth;
        const y = bottom - ((value - min) / (max - min)) * (bottom - top - 4) - 2;
        if (!drawing) {
          ctx.moveTo(x, y);
          drawing = true;
        } else {
          ctx.lineTo(x, y);
        }
      });
      ctx.stroke();

      ctx.fillStyle = "#93a4b8";
      ctx.textAlign = "right";
      ctx.fillText(fmt(max, 2), pad.left - 6, top + 10);
      ctx.fillText(fmt(min, 2), pad.left - 6, bottom);
      ctx.textAlign = "left";
    });

    const playheadX = pad.left + (clamp(state.episodeTime, 0, duration) / duration) * plotWidth;
    ctx.strokeStyle = "#f0d48a";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(playheadX, pad.top - 6);
    ctx.lineTo(playheadX, height - pad.bottom + 6);
    ctx.stroke();
    ctx.fillStyle = "#f0d48a";
    ctx.fillText(`${fmt(state.episodeTime, 3)} s`, playheadX + 4, pad.top + 2);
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
    if (approve && !reviewer) {
      setMessage("A nonempty reviewer is required to approve.", "error");
      return false;
    }
    if (!approve && draft.revision > 0 && text === draft.savedText) {
      setMessage("No instruction changes to save.", "warn");
      return false;
    }
    if (approve && draft.revision === 0) {
      setMessage("Save the instruction draft first; approval is a separate save.", "warn");
      return false;
    }
    if (approve && draft.dirty) {
      setMessage("Save the changed content first, then approve the unchanged revision in a separate save.", "warn");
      return false;
    }
    const task = state.bundle.task || {};
    const payload = {
      annotation_kind: "instruction",
      interval: null,
      text,
      phase: null,
      meaning: "intended",
      outcome: "unknown",
      task_id: task.task_id ?? null,
      instruction_id: task.instruction_id ?? null,
      instruction_revision: draft.instructionRevision ?? task.instruction_revision ?? null,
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
      draft.instructionRevision = record.payload.instruction_revision;
      draft.dirty = false;
      replaceRecord(record);
      clearConflict();
      renderInstruction();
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
    // Each click creates new immutable evidence, even for unchanged samples.
    config = { ...(config || {}), run_id: nowId("validation") };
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
    box.innerHTML = `
      <p>Mode <span class="badge badge-warn">${esc(run.mode)}</span> · execution_allowed <strong>${esc(String(run.execution_allowed))}</strong> · episode ${esc(run.episode_key ?? "null")} · run <span class="mono">${esc(run.run_id)}</span></p>
      <p>Plan status <span class="${statusClass(plan.status)}">${esc(plan.status || "unknown")}</span> · plan_id <span class="mono">${esc(plan.plan_id || "")}</span> · action_validation <span class="${statusClass(validation.state)}">${esc(validation.state || "unknown")}</span></p>
      <h3>Blockers</h3>
      ${
        blockers.length
          ? `<ul>${blockers.map((blocker) => `<li><strong>${esc(blocker.code)}</strong>: ${esc(blocker.message)}</li>`).join("")}</ul>`
          : '<p class="hint">No blockers reported.</p>'
      }
      <p class="hint">Mock output can never become expert supervision or authorize execution. No robot controls are exposed.</p>
      <pre>${esc(JSON.stringify({ plan, action_validation: validation, mock_action: run.mock_action, blockers }, null, 2))}</pre>`;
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
    if (typeof task.task_id !== "string" || !task.task_id) {
      $("harness-status").textContent =
        "This episode has no task_id, so a harness request cannot carry verified task context.";
      return;
    }
    let instructionRef = null;
    let prompt = task.text || "";
    if (selected) {
      if (!approved) {
        $("harness-status").textContent = "The selected instruction is not an approved annotation revision.";
        return;
      }
      if (
        typeof approved.payload.instruction_id !== "string" ||
        !approved.payload.instruction_id ||
        !Number.isInteger(approved.payload.instruction_revision) ||
        approved.payload.instruction_revision < 1
      ) {
        $("harness-status").textContent =
          "This approved instruction has no bindable semantic instruction reference. Use standalone mock planning or update the instruction metadata.";
        return;
      }
      instructionRef = {
        record_id: approved.record_id,
        revision: approved.revision,
        instruction_id: approved.payload.instruction_id,
        instruction_revision: approved.payload.instruction_revision,
      };
      prompt = approved.payload.text;
    }
    const request = {
      schema_version: "rebot.parallel/1",
      run_id: nowId("harness"),
      mode: "mock",
      prompt,
      task_id: task.task_id ?? null,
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

    ["label-kind", "label-phase", "label-start", "label-end", "label-meaning", "label-outcome", "label-text"].forEach((id) => {
      $(id).addEventListener("input", markLabelDirty);
      $(id).addEventListener("change", markLabelDirty);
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
    $("finding-list").addEventListener("click", (event) => {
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
