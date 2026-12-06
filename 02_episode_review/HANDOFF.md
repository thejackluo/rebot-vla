# Milestone 2 handoff — episode review workbench

## Scope

Milestone 2 implements the injected FastAPI/vanilla-JS episode review workbench under `02_episode_review/`. It does not implement the pipeline, checker, or harness services itself. Those remain sibling dependencies, injected through `create_app` and optional 503 composition behavior.

## Exact public boundary

```python
from episode_review.app import create_app
app = create_app(pipeline, validator=None, harness=None)
```

Production composition:

```powershell
C:\miniconda3\python.exe 02_episode_review/run.py --sources <sources.json> --workspace <dir> --port 8765
```

The launcher keeps loopback binding, loads sibling pipeline/validator/harness implementations only in production composition, and reports unavailable sibling features instead of substituting test doubles. It verifies each imported module resolves inside its assigned milestone root, so a stale module from another worktree cannot be composed silently.

## Implemented

- FastAPI app factory and all frozen episode, record, media, validation, export, and harness routes.
- Loopback Host/Origin protection for writes; the Origin must match the request loopback host, scheme, and port.
- Registered-media reads with Range support and traversal rejection; multi-range responses have their boundary moved into `Content-Type` (Starlette 0.41.x writes it into `Content-Range`), and media responses set `X-Content-Type-Options: nosniff`.
- Audio upload limits and MIME allowlist; uploaded/registered media types are reduced to header-safe values before being served.
- Revision-aware record saves and 409 conflict handling; the generic record route refuses `validation_report` and `harness_run`, which are created only by their dedicated immutable endpoints.
- Immutable validation/harness record persistence through pipeline interfaces; checker and harness results are shape-checked (schema fields, finite JSON, exact episode/run binding, mock-only, `execution_allowed=false`) before persistence, so malformed results fail explicitly instead of being stored.
- JSON write bodies are bounded to 4 MiB, must be UTF-8 objects, and reject the non-standard `NaN`/`Infinity` literals that Python's JSON parser otherwise accepts.
- Export responses recursively null `manifest_path` at any nesting depth, so resolved filesystem paths cannot leak through nested or future fields.
- Audio uploads are preflighted against the declared body size, then bounded to 25 MiB and the MIME allowlist.
- Vanilla HTML/CSS/JS workbench with episode/camera navigation, named trace canvas, labels, audio lifecycle, finding review, error events, export preview, and mock-harness panel.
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
node --check 02_episode_review/episode_review/static/app.js
python -m compileall -q 02_episode_review/episode_review 02_episode_review/run.py 02_episode_review/run_tests.py
```

Actual result: **37 tests passed**, 0 failures, 0 errors, 0 skipped; JavaScript syntax and Python compilation checks passed.

Coverage includes route shapes, stale revisions, interval validation, audio upload limits (including a chunked request with no usable Content-Length), range/media reads (open-ended, suffix, past-EOF, multi-range, malformed), non-finite/oversized JSON rejection, recursive export-path scrubbing, header-safe media types, checker/harness result-shape rejection, exact Host/Origin guards, traversal, immutable evidence creation/update blocking, unavailable validator/harness, sanitized unexpected errors, composition root behavior, source-registration validation, duplicate `sys.path` prevention, static UI element IDs, refusal to compose a module from the wrong worktree, clear startup failure for app construction, and a composed launcher + app smoke request.

A read-only cross-check against the real Milestone 3 `validate_episode` (`rebot.validation/1`) and Milestone 4 `run_harness` outputs confirmed the new result-shape checks accept those exact contracts.

## Browser/device status

Automated API/static checks passed. The browser checklist exists at `02_episode_review/tests/browser-checklist.md`, but actual target-browser microphone, media decoding, range seeking, and canvas behavior were not run in this pass. Those items remain explicit manual pending checks, not successful test claims.

A read-only full cross-component smoke passed through this app with the real Milestone 1 `PipelineService`, Milestone 3 checker, and Milestone 4 harness, using the shared fixture in a temporary workspace. It exercised saved/approved instruction records, validation persistence, approved harness binding with a `needs_grounding` mock plan, annotation export preview, manifest export/retrieval, and byte-range media reads.

The actual `run.py` launcher was then started from a temporary merged layout outside the repository (copies of all four components plus a fixture source). It served the UI and `/api/episodes`, ran the real checker, completed a standalone mock harness run with `execution_allowed=false`, produced an export preview with no exposed path, and served a 206 media range. This is launcher-level integration evidence, not a claim that the four branches have been merged on `main`.

## Not implemented

- A real pipeline was not introduced in this branch.
- Actual microphone permission/MediaRecorder behavior was not exercised on a target browser/device.
- Actual public-episode video playback was not exercised.
- No transcription model, cloud service, ROS, model, or robot control was added.
- No real browser screenshot/device evidence is claimed.

## Handoff

- Integrator provides a real pipeline implementation under `01_data_pipeline` and optionally real validator/harness objects.
- Missing sibling implementations remain 503 features rather than fake success.
- Worker scope stayed under `02_episode_review/**`.
