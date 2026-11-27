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

The launcher keeps loopback binding, loads sibling pipeline/validator/harness implementations only in production composition, and reports unavailable sibling features instead of substituting test doubles.

## Implemented

- FastAPI app factory and all frozen episode, record, media, validation, export, and harness routes.
- Loopback Host/Origin protection for writes.
- Registered-media reads with Range support and traversal rejection.
- Audio upload limits and MIME allowlist.
- Revision-aware record saves and 409 conflict handling.
- Immutable validation/harness record persistence through pipeline interfaces.
- Vanilla HTML/CSS/JS workbench with episode/camera navigation, named trace canvas, labels, audio lifecycle, finding review, error events, export preview, and mock-harness panel.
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
C:\miniconda3\python.exe 02_episode_review/run_tests.py
```

Actual result: **22 tests passed**, 0 failures, 0 errors, 0 skipped.

Coverage includes route shapes, stale revisions, interval validation, audio upload limits, range/media reads, Host/Origin guards, traversal, immutable evidence, unavailable validator/harness, sanitized unexpected errors, composition root behavior, source wrappers, and static UI assets.

## Browser/device status

Automated API/static checks passed. The browser checklist exists at `02_episode_review/tests/browser-checklist.md`, but actual target-browser microphone, media decoding, range seeking, and canvas behavior were not run in this pass. Those items remain explicit manual pending checks, not successful test claims.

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
