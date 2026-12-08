# Episode review — composed demo guide

Status: the independent suite and the real-service integration suite pass on
this branch. Browser playback and microphone capture remain manual target-machine
checks; no claim is made that they were run here.

## Prerequisites

- Python 3.13 (the repository's `.venv` or an existing environment).
- The pinned public dataset prepared locally:
  `sreetz-nv/so101_real_manual` at
  `975f14991f6d944f8ae418512998a66a0151e40a`.
- Repository root as the working directory.

Prepare or verify the source (already-downloaded copy):

```powershell
C:\miniconda3\python.exe 01_data_pipeline/run.py prepare-demo `
  --data-root <local-dataset-dir> `
  --sources-out local_data/so101-sources.json
```

Check `ready: true`, ten episodes, and both cameras available. Media stays
local; do not commit or redistribute footage.

## Launch the composed demo

```powershell
C:\miniconda3\python.exe 02_episode_review/run.py `
  --sources local_data/so101-sources.json `
  --workspace local_results/review-workspace `
  --demo --port 8765
```

Open `http://127.0.0.1:8765`. `--demo` fails startup with an actionable error
if the real pipeline, validator, fault runner, harness, a physical source, or
both camera media are missing. Without `--demo`, the app runs in partial
development mode and unavailable features return 503.

## Presentation walkthrough

1. Select a public episode; show source/revision/population, task text,
   wrist/external camera choice, and named unit-aware traces.
2. Run recording checks; inspect required/unsupported checks and findings.
3. Select an action interval, type a label/phase, optionally record audio, save
   and approve. Reload or restart and confirm the same records return.
4. Run controlled fault tests. Show expected-versus-observed results, the
   injected-copy badge, and that the original source hash is unchanged.
5. Choose the approved instruction (use the project task identity if the
   publisher has no semantic `task_id`); show the six-step `needs_grounding`
   plan and `execution_allowed=false`.
6. Preview and export, then reopen the export by ID. The archived annotation
   revision and evidence remain visible even after an active edit.
7. Download the annotation/report/manifest JSON from the evidence panels.

## Automated acceptance results

Independent suite:

```powershell
C:\miniconda3\python.exe 02_episode_review/run_tests.py
```

```text
Ran 41 tests: 0 failures, 0 errors, 0 skipped
```

Real-service integration suite (actual configured public source, new disposable
workspace):

```powershell
C:\miniconda3\python.exe 02_episode_review/run_integration_tests.py `
  --sources local_data/so101-sources.json `
  --workspace local_results/integration-workspace `
  --evidence-dir local_results/integration-evidence
```

Measured on the composed real services:

```text
6 integration tests: 0 failures, 0 errors, 0 skipped
- public source lists ten episodes, both cameras resolve actual bytes,
  six named channels and mixed units
- save/approve/edit/reapprove/stale-revision through the real store
- real controlled fault suite detects its injected cases without touching source
- harness binds the exact approved revision, returns needs_grounding,
  execution_allowed=false
- export/reopen preserves exact archived revisions after an active edit
- invalid/missing paths fail visibly
```

## Manual checks still required

- Play both camera segments in the target browser; confirm seeking inside the
  episode segment (media time = `segment_start_s + episode time`).
- Microphone permission, record, stop, and listen on the actual machine;
  denial/cancel paths.
- Visual layout at the presentation resolution and offline operation after the
  dataset is prefetched.

Record a short backup screen capture/screenshot in `local_results/` (ignored by
git) so the walkthrough is still presentable if live playback fails.

## Troubleshooting

- **`--demo` startup error:** the message names the missing service/source;
  run `prepare-demo` again or fix the sources file.
- **503 on validate/fault/harness:** you launched without `--demo` and that
  sibling is unavailable; the independent API is still usable.
- **AV1 does not play:** use a browser with AV1 support or a documented derived
  playback asset that preserves hashes/time; never substitute synthetic video.
- **Port in use:** pass `--port 8766`.
- **Existing workspace:** the integration runner refuses to overwrite it; use a
  new `--workspace` directory.
