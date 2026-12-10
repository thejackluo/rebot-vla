# Earlier development notes

This archive preserves planning and observations from earlier development
passes. Status statements, branch names, and commit IDs describe those earlier
checkouts, not the current one. Some commit IDs also predate the history rewrite.
For current features and open checks, use [progress](progress.md) and the
[component guides](../readme.md).

Presentation deadline supplied by Jack: **December 8, 2026 at 2 PM**. Timezone and team speaking allocation remain to be confirmed. The individual report is a separate deliverable; confirm its submission details in Canvas.

This is a living implementation tracker, not a results report. No implementation or experiments are implied by the existence of these specifications.

## Current baseline

- [x] Inspect existing checker and synthetic generator.
- [x] Inspect supplied ReBot API/configuration, gripper, calibration guide, and demo source.
- [x] Write component specifications, common contract, integration notes, and roadmap.
- [x] Replace the root placeholder README with a status-aware overview.
- [x] Create four component areas with local specifications and consolidated ownership.
- [x] Record Jack's accepted manual-text/audio and simple review defaults.
- [x] Independently reproduce the existing synthetic CLI smoke run.
- [x] Validate checker correctness with committed regression tests and public-data integration.
- [x] Select first public dataset and inspect card/schema metadata; decoding and row-level inspection remain pending.
- [x] Implement reviewer, validation harness, audio labels, and offline harness.
- [ ] Produce runtime evidence and update the presentation.
The supplied arm snapshot and local recorder checkout remain untouched. `theAutobot` still requires authenticated source access. The current task is documentation; no app or new tests have been implemented in this pass.

## Where implementation starts

The original plan used [four milestones](../milestones/readme.md) and the
[shared boundary](../data/parallel-contract.md), with separate implementation
branches. The [story roadmap](roadmap.md) preserves the supporting review context.

The code-review pass reproduced the fixture CLI and exposed edge-case defects, but no implementation is complete merely because an ad-hoc probe ran. Gates below remain high-level summaries; milestone acceptance tests and the final composition gate govern completion.

### Four-worker status

- [x] Milestone 1: pipeline/adapters/workspace/export independently tested.
- [x] Milestone 2: local API/UI/manual labels/audio independently tested.
- [x] Milestone 3: pure validation/defect harness/legacy bridge tested.
- [x] Milestone 4: task templates/binding/mock actions independently tested.
- [x] Integrated release acceptance (not a fifth milestone): composed real services, real public episode, browser playback/persistence reported by the launcher pass; microphone remains a manual check.

Milestone 2 owns final actual-service/public-data wiring and demo evidence after the four branches are available. It is component-ready after independent tests, but not complete until that integration/browser stage passes. Simulation is an input adapter contract inside Milestone 1, not a separate simulator-building milestone.

Milestone pages live under [`docs/milestones/`](../milestones/readme.md).
The original navigation-only component specs have since become practical readmes.

## Build order and gates

### G0 — Freeze shared interfaces and validate one public episode

- [x] Select `sreetz-nv/so101_real_manual`; verify card and schema metadata at a pinned revision.
- [ ] Confirm permitted demo use and redistribution conditions.
- [ ] Select exact episodes/files and inspect row/video contents.
- [ ] Inspect actual channels, units, action semantics, video segments, and clocks.
- [ ] Freeze the first episode/finding/annotation schema from the proposed contract.
- [x] Establish a tested dependency setup and reproducible environment.

Exit: one readable episode plus a provenance/schema manifest. Unknown units remain unknown. Avoid downloading a full corpus.

### G1 — Reviewer and checker integration

- [ ] Show episode/video and available named traces.
- [ ] Generate structured findings and explicit check coverage.
- [ ] Save and reload a human review decision.
- [ ] Keep original recordings unchanged.

Exit: a reviewer can explain one episode and locate one finding. Precise synchronization may be deferred with visible limitations.

### G2 — Validation evidence

- [ ] Add isolated fixtures and expected findings.
- [ ] Test duplicate timestamps, missing samples, non-finite values, and bad dimensions.
- [ ] Record misses, unexpected findings, errors, and controls.
- [ ] Execute a fixed public-data integration test.

Exit: saved expected/observed results with exact inputs/config, not assumed “9/9” counts.

### G3 — Simple spoken labels

- [ ] Select a video interval.
- [ ] Record/stop/listen to a microphone clip.
- [ ] Enter/edit text and approve the label.
- [ ] Save, reload, export, and re-import annotations.
- [ ] Handle microphone denial and cancellation.
- [ ] Add reviewed task/action segments with intended versus observed meaning.
- [ ] Link reviewed errors and recovery intervals without overwriting original failures.
- [ ] Preview annotation-only versus conditional robot-training eligibility.

Exit: reviewable post-hoc spoken/text action labels tied to video intervals, with unknown outcomes preserved. No transcription, word alignment, or training run required.

### G4 — Offline policy harness foundation

- [ ] Implement deterministic mock adapter.
- [ ] Validate missing inputs, invalid outputs, declared units, and bounds.
- [ ] Save reproducible mock run logs.
- [ ] Verify no hardware execution path.

Exit: a mock interface demo, explicitly not model inference. Defer this implementation before sacrificing G1–G3 or sleep.

### G5 — Presentation freeze

- [ ] Export actual reports, test results, annotations, and provenance.
- [ ] Record a short backup demo that runs without network access.
- [ ] Replace unverified slide claims; confirm team contribution credits.
- [ ] Include limitations and minimal/nominal/reach next-semester goals.
- [ ] Rehearse within the allotted speaking time.
- [ ] Link the actual evidence and repository revision in the research journal.

Exit: presentation content is supported by saved evidence or clearly marked proposed.

## Bounded work budget

Planning budget, not a promise: up to six focused hours if available before the deadline, with a sleep cutoff chosen before coding.

- First 45 minutes: G0 and interface decisions.
- Next two hours: independent implementation lanes after G0.
- Next 90 minutes: integration, tests, and blocker fixes.
- Final 90 minutes: evidence, slides, backup, and rehearsal.

Do not interpret this as permission to work through the night or a reliable estimate for the expanded four-milestone scope. If time runs out, report incomplete requirements explicitly rather than dropping mandatory demo checks and declaring completion. Real-model/simulator execution, transcription, and precision synchronization remain deferred.

## Parallel work, when implementation begins

After the schema is frozen, separate file ownership:

- Milestone 1: ingestion (public/collector/simulation), workspace, audio storage, exports.
- Milestone 2: reviewer/audio UI, local API, final real-service integration and public demo.
- Milestone 3: pure recording checker, regression/controlled-fault harness, legacy bridge.
- Milestone 4: approved-instruction binding and template/mock task plan.
- Integrator: shared/root files, review/merge, dependency reconciliation, acceptance verification.

Use four isolated worktrees from one frozen baseline and the ownership in the milestone files. The integrator is a coordination responsibility, not a fifth milestone or required fifth agent. Do not launch real-model work as part of these assignments.

## Blockers and next actions

- Public source selected → inspect episode/task tables, selected rows, decoded cameras, and permission conditions.
- Checker provenance unclear → confirm author and reuse permission.
- `data-collect` source locally inspected; runtime sample/video integration still missing. `theAutobot` source remains unavailable through web access.
- Janhavi has an existing collector per Jack → confirm its source path/version and sample export; reuse it rather than build another recorder.
- Local arm snapshot revision unknown → request resolved upstream commit; do not publish it by default.
- No model/checkpoint → implement only mock/offline contracts; request Andy's handoff later.
- Speaking allocation unknown → confirm before editing the group deck.

## Session log

### 2026-12-08 — Composed integration and demo completion

- Milestone 2 merged: 41 independent API/composition tests and 6/6 real-service integration tests against the pinned ten-episode source. The workbench now exposes the injected fault runner (`POST /fault-tests`), export reopening (`GET /api/exports/{id}`), and `--demo` startup requiring real services plus both camera files.
- Composed `--demo` smoke against the real source: server started, listed 10 episodes, served the UI/bundle, and reported `wrist`/`external` both available. Real integration detected all controlled fault cases and preserved source hashes.
- Launcher suite (29 tests) caught and fixed a real UI defect: error events sent `task_error` instead of the pipeline's accepted `task` category. The optional Node probe was updated to the merged UI contract (server-owned run IDs).
- Root dependency setup and one-click launchers are included; the obsolete commit plan was removed and links repointed.
- Final suites: pipeline 63, review 41 (+6 real integration), validation 54 (1 skip), harness 100, launchers 29.
- Remaining manual checks: microphone recording/listening and native macOS/Linux launcher execution; public-media playback/persistence were verified in the launcher browser pass.

### 2026-12-08 — Milestone implementation and real-data verification

- Milestone 1 merged: nine frozen methods (`reopen_export` added), `simulation_export` adapter, per-stream `nominal_rate_hz`, archived export manifests, evidence linkage, and `prepare-demo`. Independent suite: 63 tests, 0 skips.
- Real pinned source verified locally at revision `975f14991f6d944f8ae418512998a66a0151e40a` (kept out of git): 10/10 episodes, both cameras available, 315 state/action samples at 30 Hz, six named channels with units `deg ×5, normalized_percent`, camera segments 29.2–39.7 s. Save → approve → export → reopen returned the exact archived revision.
- Three real-data adapter defects fixed: `meta/tasks.parquet` stores task text as the pandas index; source hash keys mixed `\` and `/`; camera `has_audio` was never read from publisher metadata.
- Milestone 3 merged: 54 tests (1 skip) after malformed-token/config/camera/quality-event/legacy hardening; `run_fault_suite` detects all three injected cases on the shared fixture and on the real episode with the input unchanged; timing uses each stream’s `nominal_rate_hz`; null camera `has_audio` accepted.
- Milestone 4 merged: 100 tests; real pinned instruction binds to the approved annotation and returns `needs_grounding`, steps `s1`–`s6`, `execution_allowed=false`. Native data exposes no semantic `task_id`, so a null publisher ID is allowed when request/annotation carry the project identity.
- Milestone 2 was in its own audit plus composed-demo stage (fault runner, export reopening, `--demo`, integration runner, `demo.md`); it was not yet merged at this point.
- Root dependencies now include the tested FastAPI/Uvicorn/httpx/multipart stack and optional `huggingface_hub`; the conda environment remains the one-command setup.
- Evidence: [Milestone 1 demo input](../../01_data_pipeline/demo-input.md), per-component handoff files, real dataset retained only in an external temp directory. Browser playback, microphone capture, and the final visual walkthrough remained unverified at this point.
- Next action: merge Milestone 2, run all four suites plus the real composed integration runner, then remove the obsolete commit plan.

### Four parallel milestone dispatch specification

- Consolidated implementation authority into exactly four `docs/milestones/milestone-N-component-name.md` files, based on the original component specs.
- Component-local specs were navigation-only. Numbered folders contain normal Python package names.
- Added frozen `rebot.parallel/1` method/wire/HTTP boundaries and a shared synthetic fixture so four workers can start independently without changing shared files.
- Fixed first-release stack/scope, read sets, file ownership, tests, handoff requirements, and an integrator-only composition gate.
- Added a proposed commit plan; no commits, worktrees, models, or implementation agents were launched.
- Documentation checks: links/whitespace across 32 Markdown files, exactly four milestone files, JSON parsing, and fixture channel/time/annotation/mock-profile consistency passed.
- No application, model, media playback, or microphone implementation was tested in this pass.
- Next action: review/freeze the common baseline, then give each isolated worker its milestone file and shared reading.

### Public visual-demo and simulation-input completion contract

- Made the actual public-data walkthrough a mandatory Milestone 2 completion stage, including real checker/fault-suite/mock-plan calls, label reload, export reopening, browser playback, and audio capability checks.
- Added public preparation/verification handoff to Milestone 1; all ten episodes selectable, with one fully demonstrated. Synthetic-only success cannot satisfy this.
- Extended shared boundaries with reopen_export, run_fault_suite/fault-tests, explicit integration-runner ownership, --demo readiness, and stream-specific nominal rates.
- Added simulation input contract/native-simulation route and direct export adapter scope, preserving engine/model/seed/clocks/outcome evidence without claiming an actual simulator run.
- No application/simulator/model implementation or agents were launched. Re-freeze this amended baseline before starting the four workers.
- Documentation verification passed: relative links/whitespace across 33 Markdown files, exactly four milestone specs, shared-fixture JSON/channel/time/binding checks, simulation manifest example parsing, and git diff whitespace checks (only Windows line-ending warnings). Application, actual public playback, microphone, and simulator runs remain untested.

### Initial documentation pass

- Completed: source inspection, README, specifications, integration notes, progress plan, and roadmap.
- Documentation checks: local relative-link targets and trailing-whitespace checks passed. Snapshot links depend on the supplied local folder and may not exist in a public clone.
- Existing checker README: added unvalidated-status guidance and corrected unsupported testing/eligibility assumptions; no checker logic changed.
- Evidence: linked local source; checker baseline commit recorded in integration notes.
- External access: team repo pages returned sign-in, not source.
- Runtime results: none. No checker, microphone, viewer, model, or hardware test run.
- Next action: G0, then one end-to-end reviewer/validation/audio path.

### Documentation organization and labeling expansion

- Completed: split component specifications into `docs/components/` and planning into `docs/planning/`; retain shared contracts, architecture, and integration at the docs root.
- Added: proposed action-segment labels, reviewed error records, conditional training export, and a team-handoff summary based on Jack's supplied context.
- Attribution: October assignment details remain user-supplied; current individual implementations and ownership still need team confirmation.
- Runtime results: none in this pass. This update changes documentation, not the checker or application.
- Next action: implement one episode review/record-label/export path against the shared contract.

### Contract and dataset architecture pass

- Added detailed task-plan/controller boundaries and native LeRobot/project-sidecar contracts.
- Inspected local `data-collect` at clean commit `67f3c32550a7013e3f972ed47ae6d189218c9cfd`; logger/source presence is not runtime verification.
- Selected source: `sreetz-nv/so101_real_manual`, revision `975f14991f6d944f8ae418512998a66a0151e40a`; fetched card and `meta/info.json` only.
- Added component architectures, source-specific mixed-unit/no-audio requirements, and open design decisions for Jack.
- Documentation checks passed: relative links and trailing whitespace in 20 Markdown files; both illustrative JSON contract examples parse. This is syntax/link checking, not schema or application validation.
- Runtime results: no application, new validator, media-decoding, speech, or model run in this pass.
- Next action: agree on UI/labeling priorities, inspect one episode, then implement the shared record boundary.

### Component folders and approved defaults

- Created local specification pointers in `01_data_pipeline/`, `02_episode_review/`, existing `03_validation_harness/`, and `04_vla_harness/`.
- Consolidated audio/action labels and human error review into the episode workbench; ingestion/storage/export into the pipeline; isolated validation into the existing checker.
- Recorded Jack's approval of manual text plus optional audio, simple phase labels, camera switching, and manual task-error review.
- Integrated Janhavi's collector as an existing upstream producer; exact identity relative to `data-collect` and its export sample are still unresolved.
- Preserved the concurrently reorganized `docs/data/` contracts and `docs/planning/team-handoffs.md`; updated links rather than moving those files back.
- Source code, supplied collectors, and arm snapshot were not changed in this pass. New folders contain specs, not working applications.
- Documentation checks passed across 25 Markdown files: local relative links, trailing whitespace, and parsing of both JSON examples. No application/runtime tests performed.
- Next action: one public episode bundle, saved manual annotation, and annotation-only export/reload before optional harness expansion.

### Deep implementation/code-review pass

- Source baseline reviewed: `8dc53ee6bdaa2e6b0270b46ce5725a35a55a3deb`; inspected checker/generator, team logger/mapper/mock follower, existing reports, specs, and contracts.
- Reproduced existing synthetic CLI in `rebot-vla`: 12 episodes, 3 pass / 6 warn / 3 fail. This is a smoke observation, not validation of every check.
- Environment evidence: default Python lacked numpy; named environment ran Python 3.13.18. `ffprobe` absent there, so decoded video/synchronization checks were not established.
- In-memory probes: all-short input crashed; all-NaN actions, mismatched action shapes, and a NaN timestamp left control episode 0 passing; unknown outcome still yielded `keep_for_training=True`.
- Updated roadmap with source-linked findings, R00–R17 stories, dependency gates, unit/integration/browser/manual test requirements, parallel ownership, and cut order.
- Outputs were written only to the session-specific approved temporary report directory. No recording, checker logic, collector, UI, or model implementation changed.
- Next action: commit isolated regression tests and minimum record validators before building the real-episode adapter/UI.

For each subsequent session append: date/time, contributor, goal, changes, commands, input/config revisions, results including failures, evidence paths, blockers, and next action. Check a gate only after its acceptance evidence is saved. Do not overwrite earlier failed runs.
