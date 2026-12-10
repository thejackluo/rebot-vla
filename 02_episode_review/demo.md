# Composed demo — episode review workbench

This is the Milestone 2 composed-demo runbook for the pinned SO-101 public
dataset. It requires the real Milestone 1 pipeline, Milestone 3 checker/fault
suite, and Milestone 4 mock harness. Independent unit tests do not need them;
the demo and integration runner do.

## 1. Prepare the pinned public source

The pipeline preparation command writes the source registration:

```powershell
python 01_data_pipeline/run.py prepare-demo --data-root local_data/so101_real_manual --sources-out local_data/demo-sources.json
```

Use `local_data/demo-sources.json` as `<sources.json>` below, or the path to your
own prepared registration. Add `--download` to preparation if needed. Keep
recordings and source configuration local; do not commit either.

## 2. Run the real-service integration acceptance

Use a **new** disposable workspace. The runner refuses a non-empty workspace so
it never overwrites earlier evidence.

```powershell
python 02_episode_review/run_integration_tests.py `
  --sources <sources.json> `
  --workspace <new-empty-workspace-dir> `
  --evidence-dir <evidence-dir>
```

Expected result (actual run, 2026-12-08):

```text
Ran 6 integration tests: 0 failures, 0 errors, 0 skipped
OK
```

The runner fails clearly (non-zero exit) if a real sibling is missing, the
source file is absent, the workspace is occupied, or the source is not the
pinned ten-episode physical dataset with two usable camera files.

## 3. Launch the composed workbench

```powershell
python 02_episode_review/run.py `
  --sources <sources.json> `
  --workspace <workspace-dir> `
  --demo `
  --port 8765
```

Open `http://127.0.0.1:8765/`.

`--demo` fails startup with an actionable error when the real pipeline, checker,
fault runner, harness, or a physical episode with two available non-empty camera
files is missing. Without `--demo`, the partial development mode still starts
and unavailable features return explicit 503 responses.

## 4. Presentation walkthrough

1. **Source and episodes** — the left panel shows `so101-public`, the pinned
   revision, `kind=lerobot`, `population=physical`, and ten selectable episodes.
   The episode panel shows publisher task text and explicitly unknown
   `task_id`/outcome metadata.
2. **Media and traces** — select the first episode. Two camera tabs (`wrist` and
   `external`) are available. Play/seek is bounded to the declared segment.
   Named traces show six state/action channels with per-channel units (`deg` and
   `normalized_percent`); no arm/gripper semantics are inferred.
3. **Recording checks** — click **Run validation**. The panel shows the real
   `rebot.validation/1` report, integrity/outcome/training status, all seven
   check IDs, skipped/unsupported checks with reasons, and measured findings.
4. **Controlled faults** — click **Run controlled faults**. The panel shows the
   injected-copy badge, expected-vs-observed codes, eligible/detected/missed/
   skipped/errors, and a JSON download. The original source and public footage
   are unchanged; a detection is not a claim that public footage is corrupt.
5. **Labels** — edit/confirm the project task and instruction IDs in the
   instruction editor (prefilled from the approved annotation or a deterministic
   project identity when the publisher `task_id` is null). Save the instruction
   (revision 1, unreviewed), enter a reviewer, approve unchanged (revision 2,
   approved). The editor shows label validity separately from recording checks:
   interval bounds, revision/approval, linked audio, and export eligibility.
6. **Mock harness** — select the approved instruction revision and submit. The
   response shows the deterministic plan, `needs_grounding`, the exact bound
   record/revision, blockers, and `execution_allowed=false`. No robot controls
   or execution are exposed.
7. **Export and reopen** — preview and export `annotation_only`. The included
   refs show the approved instruction revision plus the immutable validation and
   harness-run revisions. Reopen the export ID (the recent-ID list is populated
   after export; an ID can also be typed). The archived records/assets remain at
   their original revisions even after the active annotation is edited. Download
   the manifest and archived annotation/report JSON from the reopen panel.

## 5. Expected screens and claims

- Ten episodes, physical source badge, pinned revision, two camera tabs.
- Real checker output with coverage/unsupported checks and sample references.
- Three eligible controlled-fault cases detected on injected copies; unchanged
  source hashes and media hashes.
- A saved/approved instruction revision, a separate unreviewed test note, and a
  409 stale-revision demonstration.
- Mock plan with `needs_grounding` and no execution.
- Reopened manifest with exact archived revisions and no filesystem paths.

The automated integration note is explicitly labeled test content. It is not a
ground-truth action annotation. A human should select and label an observed
interval in the live walkthrough.

## 6. Actual acceptance results

Run date: 2026-12-08.

| Check | Result |
| --- | --- |
| Independent suite: `python 02_episode_review/run_tests.py` | 41 passed, 0 failed, 0 errors, 0 skipped |
| Real integration suite: `run_integration_tests.py` | 6 passed, 0 failed, 0 errors, 0 skipped |
| Real source | 10 episodes; both cameras resolved 16,248,267 and 40,285,056-byte MP4 files; byte ranges served 206 |
| Real checker | `rebot.validation/1`, seven checks, integrity pass, outcome unknown, training undecided |
| Real fault suite | 3 eligible / 3 detected / 0 missed / 0 skipped / 0 errors; source and media hashes unchanged |
| Records | save/approve/edit-requires-reapproval/stale 409/invalid interval 422 through HTTP |
| Harness | exact approved revision, `needs_grounding`, `execution_allowed=false`, no mock action |
| Export/reopen | archived instruction+validation+harness revisions preserved after active edit; no path fields |
| Browser smoke (Chromium in OpenCode desktop) | loaded 10 episodes and two cameras with no console errors; validation, controlled faults 3/3, instruction save/approve, harness, export/preview/reopen all rendered; media metadata/range requests returned 206 |

Sanitized evidence snapshot: [`02_episode_review/demo-evidence/`](demo-evidence/).
It contains no source media, personal audio, or absolute paths.

Still manual (honest pending, not demo-ready claims):

This list records the integration run's scope. A later
[launcher browser check](../scripts/readme.md#verification-on-december-8-2026)
did play the selected public video; it did not complete the full checklist below.

- Actual playback through the selected public video (start/middle/end and camera
  switch) on the presentation machine. The browser smoke confirmed media range
  delivery and metadata loading, not audible/visual playback.
- Microphone permission, record/stop/listen/discard/re-record, and track release
  on the presentation machine.
- Target-machine codec behavior for the public MP4 files.

## 7. Troubleshooting

- **503 for validation/faults/harness** — the corresponding real sibling was not
   composed. Run without `--demo` only for partial review; for the demo check
   the component files/dependencies in this checkout and use `--demo`.
- **Startup says `--demo` requires ...** — the missing service or physical
  camera/media requirement is named in the error. Re-run `prepare-demo`; verify
  the source root, revision, and both camera files.
- **Port already in use** — pass another loopback port, e.g. `--port 8877`, or
  stop the existing local server.
- **Harness says the instruction has no bindable identity** — the publisher
  `task_id` is null. Confirm the project task and instruction IDs, save the
  instruction, approve it, then submit the harness request.
- **Integration runner refuses the workspace** — use a new empty directory. This
  is intentional protection against overwriting evidence.
- **Reopen says not found** — export IDs are workspace-local. Use the exact ID
  from the export result; the recent-ID list is session-local and empties on a
  full page reload.
- **Unreadable media** — annotations/traces remain usable; check the source
  registration and whether the public files were moved.

## 8. Backup evidence

- Sanitized JSON: `02_episode_review/demo-evidence/`.
- Recommended local-only recording/screenshots: `local_results/demo-recording/`
  (do not commit personal audio or third-party footage).
- The integration workspace is disposable and may be deleted after copying the
  evidence JSON.
