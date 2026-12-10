# Milestone 2: review and label an episode

## Goal

Give a reviewer one place to watch footage, inspect robot traces and recording
findings, write labels, and export the reviewed evidence. Text labeling must
remain useful without a microphone.

## What is in place

The local browser workbench composes the real pipeline, validator, controlled
fault runner, and mock harness. It includes camera selection, bounded playback,
named/unit-aware traces, whole-task instructions, timed labels, optional voice
notes, finding reviews, task-error events, export preview/reopening, and a mock
plan panel.

`create_app` takes the services as arguments. `run.py` connects the production
implementations and checks startup prerequisites. Missing optional services
produce explicit unavailable responses; `--demo` refuses an incomplete setup.

The [component readme](../../02_episode_review/readme.md) explains startup, API
routes, draft state, and the frontend source. The
[demo guide](../../02_episode_review/demo.md) walks through the application.

## Behavior to preserve

- Seeking stays inside the selected episode's declared camera segment.
  Switching cameras preserves episode time only when the mapping supports it.
- Every save includes the expected revision. Conflicts retain the draft.
- An edit to approved content requires approval again; a no-op edit should not
  silently invalidate an unchanged label.
- Unsaved navigation asks for a decision. Old asynchronous responses cannot
  replace the newly selected episode.
- Recording starts only after an explicit action. Tracks are released on
  stop/cancel/navigation; failed replacement capture retains the previous clip.
- Automated findings and human-observed task errors remain separate records.
- Controlled faults operate on copies. Mock plans use the approved instruction
  revision and remain blocked on grounding.
- The browser uses registered media IDs, not arbitrary disk paths. Host/Origin
  checks and upload limits remain enforced.

## Automated checks

```sh
python 02_episode_review/run_tests.py
```

The independent suite checks routes, errors, revision conflicts, media ranges,
request limits, service composition, and unavailable features.

With the prepared public dataset, use a new disposable workspace for integration:

```sh
python 02_episode_review/run_integration_tests.py --sources local_data/so101-sources.json --workspace local_results/integration-workspace --evidence-dir local_results/integration-evidence
```

That suite uses the real services. It checks source/media access, label
save/approval/edit/reapproval, invalid/stale writes, real faults, exact mock
instruction binding, and export/reopen after an active label changes.
Its automated note is test content, not a human annotation of an observed action.

## Browser and device checks

Use the [browser checklist](../../02_episode_review/tests/browser-checklist.md)
to check playback, segment bounds, camera switching, text persistence,
microphone permission/record/listen/discard, and export reopening on the target
machine. Keep the text-only path working after microphone denial.

Earlier runs recorded real-service integration and selected public-video
playback. Full microphone and native macOS/Linux checks remain open in
[progress](../planning/progress.md). API success alone does not establish codec,
camera alignment, or microphone behavior.

## Outside this milestone

No automatic transcription, action recognition, cloud upload, training job,
simultaneous synchronized camera wall, or robot controls. Labels preserve human
observations and uncertainty; they do not prove task success or training readiness.
