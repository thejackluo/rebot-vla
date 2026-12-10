# Milestone 2 handoff — episode review workbench

Historical implementation/test notes. Later launcher checks exercised selected
video playback; full device acceptance remains separate. Start with the
[current guide](readme.md) and [project progress](../docs/planning/progress.md).

## Scope

Milestone 2 implements the injected FastAPI/vanilla-JS episode review workbench under `02_episode_review/`. It does not implement the pipeline, checker, or harness services itself. Those remain sibling dependencies, injected through `create_app` and optional 503 composition behavior.

## Exact public boundary

```python
from episode_review.app import create_app
app = create_app(pipeline, validator=None, harness=None, fault_runner=None)
```

Production composition:

```powershell
C:\miniconda3\python.exe 02_episode_review/run.py --sources <sources.json> --workspace <dir> --port 8765
C:\miniconda3\python.exe 02_episode_review/run.py --sources <sources.json> --workspace <dir> --demo
```

The launcher keeps loopback binding, loads sibling pipeline/validator/harness/fault-runner implementations only in production composition, and reports unavailable sibling features instead of substituting test doubles. It verifies each imported module resolves inside its assigned milestone root, so a stale module from another worktree cannot be composed silently. `--demo` additionally requires a physical source with both camera media and every real service; otherwise startup fails with an actionable message.

## Implemented

- FastAPI app factory and all frozen episode, record, media, validation, export, and harness routes.
- Loopback Host enforcement on every non-OPTIONS request (closing DNS-rebinding reads); the Origin must match the request loopback host, scheme, and port on writes.
- Registered-media reads with Range support and traversal rejection; multi-range responses have their boundary moved into `Content-Type` (Starlette 0.41.x writes it into `Content-Range`), and media responses set `X-Content-Type-Options: nosniff`.
- Audio upload limits and MIME allowlist; uploaded/registered media types are reduced to header-safe values before being served.
- Revision-aware record saves and 409 conflict handling; the generic record route refuses `validation_report` and `harness_run`, which are created only by their dedicated immutable endpoints.
- Immutable validation/harness record persistence through pipeline interfaces; checker and harness results are shape-checked (schema fields, finite JSON, exact episode/run binding, mock-only, `execution_allowed=false`) before persistence, so malformed results fail explicitly instead of being stored.
- JSON write bodies are bounded to 4 MiB, must be UTF-8 objects, and reject the non-standard `NaN`/`Infinity` literals that Python's JSON parser otherwise accepts.
- Export responses recursively null `manifest_path` at any nesting depth, so resolved filesystem paths cannot leak through nested or future fields.
- Audio uploads are preflighted against the declared body size, then bounded to 25 MiB and the MIME allowlist.
- Vanilla HTML/CSS/JS workbench with episode/camera navigation, named trace canvas, labels, audio lifecycle, finding review, error events, export preview/reopening, controlled-fault panel, and mock-harness panel.
- `POST /api/episodes/{key}/fault-tests` calls the injected real `run_fault_suite` on deep copies and returns the controlled experiment; the UI labels it as injected-copy evidence and never claims the public footage is corrupt.
- `GET /api/exports/{export_id}` reopens the archived export through `pipeline.reopen_export`, returning `{manifest, records, assets}` with nested local paths scrubbed; saved revisions remain visible after an active annotation changes.
- The harness panel accepts a project task identity when publisher data exposes no semantic `task_id`, pre-filling from the approved annotation instead of refusing the request.
- Playback is bounded to valid declared segment/episode bounds, and native video controls are omitted so seeking cannot bypass the bound. Invalid/missing bounds disable playback.
- Episode loads and validation/harness/export/record responses are generation-guarded so stale async results cannot replace a newer selection.
- Starting a replacement recording snapshots the existing linked clip and restores it on permission denial, recorder failure, no captured data, or discard; saving is blocked while capture is active.
- No-op draft saves are disabled/refused by comparing instruction text and composed label content (including interval, phase, meaning, outcome, semantic refs, and audio ref), so edit-and-revert or record-then-discard cannot silently revoke an unchanged approval.
- Capture sessions are invalidated on navigation/discard, and media tracks are released.
- Browser startup exposes `window.createApp()` and starts once on DOM ready.
- No sibling imports are needed for isolated API tests.

## Tested dependencies

Actual test environment versions:

- fastapi==0.115.6
- uvicorn==0.34.0
- httpx==0.28.1
- python-multipart==0.0.20
- starlette 0.41.3 (transitive)
- pydantic 2.14.4 (transitive)

Component requirements: `02_episode_review/requirements.txt`.

## Test command

```powershell
python 02_episode_review/run_tests.py
python 02_episode_review/run_integration_tests.py `
  --sources <real-sources.json> --workspace <new-disposable-dir> --evidence-dir <dir>
node --check 02_episode_review/episode_review/static/app.js
python -m compileall -q 02_episode_review
```

Actual result: **41 independent tests passed** (0 failures, 0 errors, 0 skipped) and **6 real-service integration tests passed** (0 failures, 0 errors, 0 skipped); JavaScript syntax and Python compilation checks passed.

Coverage includes route shapes, stale revisions, interval validation, audio upload limits (including a chunked request with no usable Content-Length), range/media reads (open-ended, suffix, past-EOF, multi-range, malformed), non-finite/oversized JSON rejection, recursive export-path scrubbing, header-safe media types, checker/harness/fault result-shape rejection, fault-summary consistency, exact Host/Origin guards, traversal, immutable evidence creation/update blocking, unavailable validator/harness/fault runner, sanitized unexpected errors, composition root behavior, source-registration validation, duplicate `sys.path` prevention, static UI element IDs, refusal to compose a module from the wrong worktree, clear startup failure for app construction, demo-mode source/service preflight, and a composed launcher + app smoke request.

A read-only cross-check against the real Milestone 3 `validate_episode` (`rebot.validation/1`), `run_fault_suite`, and Milestone 4 `run_harness` outputs confirmed the result-shape checks accept those exact contracts.

## Browser/device status

A real Chromium (OpenCode desktop) smoke against the composed `--demo` server
loaded all ten public episodes, both camera tabs, publisher task text, six
unit-aware trace channels, and project-identity prefills with no console
errors. It ran the real checker, ran controlled faults (3 eligible / 3 detected
with the injected-copy badge), saved and approved an instruction, submitted the
approved revision to the mock harness (`needs_grounding`,
`execution_allowed=false`), exported, and reopened the archived export with
exact revisions and no path fields. Media metadata/range requests returned 206;
actual visual/audio playback was not clicked.

The browser checklist exists at `02_episode_review/tests/browser-checklist.md`.
Actual target-machine playback, codec behavior, and microphone
permission/record/listen/track-release remain explicit manual pending checks,
not successful test claims. No screen recording or screenshot is committed.

A read-only cross-component smoke also passed through this app with the real
Milestone 1 `PipelineService`, Milestone 3 checker/fault suite, and Milestone 4
harness using the shared fixture in a temporary workspace. It exercised
saved/approved instruction records, validation persistence, approved harness
binding with a `needs_grounding` mock plan, annotation export preview, manifest
export/retrieval, and byte-range media reads.

## Real-service integration suite

```powershell
C:\miniconda3\python.exe 02_episode_review/run_integration_tests.py `
  --sources <real-sources.json> --workspace <new-disposable-dir> --evidence-dir <dir>
```

Measured against the actual pinned SO-101 source
(`sreetz-nv/so101_real_manual` at
`975f14991f6d944f8ae418512998a66a0151e40a`) with the merged real services:

```text
Ran 6 integration tests: 0 failures, 0 errors, 0 skipped
- ten episodes listed; both cameras resolve actual bytes; six named channels,
  mixed units
- save/approve/edit/reapprove and stale-revision rejection through the real store
- real fault suite detects its injected cases with source hashes unchanged
- harness binds the exact approved revision -> needs_grounding,
  execution_allowed=false
- export/reopen preserves exact archived revisions after an active edit
- invalid/missing paths fail visibly
```

The launcher was also started with `--demo` against that source; startup
preflight accepts the real services and both camera files. The browser smoke
above used that running launcher. This does not establish target-browser
playback or microphone behavior.

Sanitized evidence snapshot from the final integration run:
`02_episode_review/demo-evidence/` (no source media or absolute paths). The full
disposable workspace remains outside the repository.

## Not implemented

- Actual microphone permission/MediaRecorder record/listen/discard behavior was not exercised on a target browser/device.
- Actual public-episode visual/audio playback (codec decoding, play/pause/seek within the segment) was not clicked in the browser; media metadata/range delivery was exercised.
- No transcription model, cloud service, ROS, model, or robot control was added.
- No screenshot or screen-recording evidence is committed.

## Handoff

- The three sibling implementations are merged in this branch; the launcher composes them directly.
- Integrator review should run the independent suite, the real integration runner on a fresh disposable workspace, and the remaining target-browser playback/microphone checks.
- Missing sibling implementations remain 503 features rather than fake success; `--demo` refuses to start when a required real service or camera media is missing.
- This implementation stayed under `02_episode_review/**`, including the sanitized evidence JSON and `demo.md`.
