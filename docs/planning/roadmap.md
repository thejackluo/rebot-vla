# Implementation roadmap and stories

## Current implementation authority: exactly four parallel milestones

The implementation assignments have been consolidated into [four milestone files](../milestones/readme.md). Use those files plus the [frozen boundary](../data/parallel-contract.md)/[fixture](../data/parallel-v1.fixture.json) for four independent workers. The four branches were implemented and integrated into `main`; [progress](progress.md) records the actual evidence.

The R00–R17 catalog below retains code-review rationale, test cases, and future scope. It is **not eighteen separate assignments** or a requirement to implement serially before starting another worker. Runtime integration prerequisites still matter, but test doubles/fixtures remove development blocking. The four milestone specs supersede broader/deferred story scope.

Implementation priorities below are based on code inspection and limited runtime probes at repository commit `8dc53ee6bdaa2e6b0270b46ce5725a35a55a3deb`. These are proposed work items, not completed features or team commitments. Existing January–April goals remain strategic context at the end.

## Recommendation: where to start

The original serial story recommendation was R00 → R01 → R02. For the current four-worker plan, freeze the shared boundary first, then start all four against it and integrate the vertical slice:

Pinned episode → normalized records → honest basic validation → video review → manual label → save/reopen → annotation-only export.

Do not start by implementing four independent applications, wiring a model to the arm, or refactoring the entire checker. The missing foundation is the shared episode/time/annotation boundary and durable storage. A UI built directly around the current CSV and `keep_for_training` field would reproduce misleading assumptions.

The first useful backend milestone is a real episode bundle plus a manual annotation that survives save/export/reopen, even before the browser is complete. Audio attaches to that same record later; it is not a separate pipeline.

### Current implementation reality

- `03_validation_harness/` has executable prototype tools and synthetic sample files.
- `01_data_pipeline/`, `02_episode_review/`, and `04_vla_harness/` currently contain specs, not application implementations.
- The current dependency files provide the checker environment, not a selected UI/server or a tested model environment.
- Existing synthetic signals/random videos are not a complete native-dataset compatibility fixture.
- Janhavi's collector remains an upstream producer. Whether it is the inspected `data-collect` implementation or a distinct collector needs confirmation.

## What the code review changed

### F01 — Input preflight must precede analysis

[`analyze`](../../03_validation_harness/check_episodes.py#L283-L320) builds a dataset-wide derivative population before completing input validation. [`to_matrix`](../../03_validation_harness/check_episodes.py#L137-L138) assumes stackable vectors. Empty/short/inconsistent input can fail before useful findings are emitted.

Observed probe: restricting the source to four rows from episode 0 raised `ValueError: need at least one array to concatenate`.

Implementation consequence: R05 introduces structural/finite-value checks before derivative/tracking logic. Optional calculations cannot prevent basic diagnostics.

### F02 — Invalid commands and clocks can look clean

[`analyze`](../../03_validation_harness/check_episodes.py#L317-L320) checks finite state values, but lacks equivalent command/timestamp validation before later calculations. [`tracking`](../../03_validation_harness/check_episodes.py#L381-L396) silently skips unequal shapes.

Observed in-memory probes on episode 0: all-NaN actions, one-value action vectors, and a NaN timestamp each produced `status=pass`, empty issues, and `keep_for_training=True`. These are reproducible defects to turn into tests, not acceptable compatibility behavior.

Implementation consequence: R05/R06 reject or explicitly report invalid supervision/timing and never hide a skipped comparison.

### F03 — Aggregate pass is not eligibility

[`status`/`keep_for_training`](../../03_validation_harness/check_episodes.py#L415-L418) collapses all checks into one severity and accepts every non-fail episode. Missing limits, missing action streams, and missing video tooling can be invisible.

Observed probe: removing outcome labels left episode 0 as `pass`, `success=unknown`, and `keep_for_training=True`. Unknown outcome need not fail recording integrity, but it cannot approve a successful-demonstration pool.

Implementation consequence: R01/R05/R09 separate integrity, coverage, outcome, review approval, and export-purpose eligibility.

### F04 — Raw order and bounded episode access are missing

[`load_dataset`](../../03_validation_harness/check_episodes.py#L101-L134) scans/concatenates all data shards, sorts rows, defaults missing FPS to 30, and derives names from the first state row. It does not resolve task text or expose a safe episode/media access boundary.

Implementation consequence: R02 preserves source order/row references before normalization, resolves actual metadata/task mappings, and bounds the loaded population. Missing schema/rate cannot silently become invented truth.

### F05 — Video checks are not episode playback or sync validation

[`video_issues`](../../03_validation_harness/check_episodes.py#L197-L250) constructs paths directly, uses packet-count output, infers spans from nominal FPS, and compares shared-file totals. The legacy path iterates existing files, so an absent expected file may never generate a finding. Restricting a dataset can also make whole-file totals incomparable to the selected episode rows.

Observed environment: `ffprobe` was not found in the environment used for the smoke run. No decoded camera alignment was validated.

Implementation consequence: R03 handles actual episode media segments and playback evidence; R05 makes unavailable media checks explicit. Frame-count agreement alone never establishes synchronization.

### F06 — Current motion/tracking results need stronger prerequisites

[`finite_diff`](../../03_validation_harness/check_episodes.py#L265-L268) uses one fixed interval, [`estimate_lag`](../../03_validation_harness/check_episodes.py#L271-L280) chooses a global error-minimizing shift, and [`idle detection`](../../03_validation_harness/check_episodes.py#L398-L408) combines channels under an angular-speed threshold. Dataset-wide thresholds are derived from all supplied episodes.

The public source mixes five degree-valued arm channels and a normalized gripper. A shared vector length does not establish comparable command/state semantics. Lag correction can obscure raw errors and stationary signals do not establish a lag.

Implementation consequence: do not block the first demo on these checks. R13 adds per-channel semantics, raw versus aligned metrics, gap-aware calculations, and fixed reviewed calibration populations.

### F07 — The team logger is useful but not a ready video dataset

[`data_logger.py`](../../00_data-collect/leader-follower/data_logger.py#L248-L354) preserves separate leader/target/feedback CSVs and several clocks; [`metadata`](../../00_data-collect/leader-follower/data_logger.py#L182-L246) records completion/calibration/counts, not task success. Invalid messages are counted but not retained as full rows.

[`leader_mapper.py`](../../00_data-collect/leader-follower/leader_mapper.py#L83-L104) offsets/scales/clamps targets and copies leader timestamps. [`mock_follower.py`](../../00_data-collect/leader-follower/mock_follower.py#L90-L128) updates feedback separately and continues publishing after command timeout, while ceasing movement toward targets. Freshly received feedback alone does not prove a fresh command.

Its target/feedback topic names also differ from the inspected `robby` hardware state interface; five mock joints are not a six-joint ReBot profile. No source change or ROS execution was performed.

Implementation consequence: R12 consumes files without ROS, preserves clocks/producer identity and partial capabilities, and refuses an unverified physical mapping. Do not join streams by CSV row number or assume a shared network/domain establishes clock synchronization.

### F08 — The contracts still need executable, narrow decisions

The specs describe records but contain no validators/store implementation. Annotation approval, finding review, and error confirmation use different concepts; they should have distinct explicit states, not one reusable status field.

Mixed physical-leader/mock-follower recordings need per-stream population provenance. Video duration/media time and sample support are not interchangeable, and durable approval must bind an exact revision.

Implementation consequence: R01 freezes only the records needed for the first vertical slice. Defer the full future task/controller schema implementation.

## Runtime investigation evidence

This was an inspection pass, not a production-code change or a committed test suite:

- Unactivated `python` resolved to Python 3.13.5 and failed to import `numpy`.
- Named `rebot-vla` environment ran Python 3.13.18 with numpy 2.5.5, pandas 3.1.2, pyarrow 26.0.1, matplotlib 3.11.2, PyYAML 6.0.2, and opencv-python-headless 4.14.0.94.
- Existing fixture CLI reproduced **12 episodes: 3 pass, 6 warn, 3 fail**.
- Output was written under the session's approved temporary directory, not over existing reports.
- Five in-memory probes produced the F01–F03 observations. No input recording was modified.
- No public video was decoded, no microphone was recorded, and no ROS/model/hardware run occurred.

R00 turns these observations into reproducible characterization evidence. Passing a legacy count is not the definition of future correctness.

## Story rules and status

All stories below are **pending implementation**, including R00's committed regression/evidence work. Ad-hoc inspection/probes do not mark a story done.

Each story needs a named owner, code/config/input revisions, automated assertions where possible, actual result artifacts, and its stated exit condition. If a test cannot run, mark it blocked/skipped with a reason. Do not commit private collector recordings or third-party footage as test fixtures without permission.

Dependencies refer to story IDs. Proposed file names identify ownership, not files that already exist. No six-hour promise is made for the complete backlog.

## Story group A — Safe data and durable manual annotation

### R00 — Characterize the current executable baseline

- **Owner area / priority:** `data_checker` and environment; first.
- **Depends on:** none.
- **Story:** as a developer, I can reproduce the current checker and know which environment/features actually ran.
- **Implement:** capture exact interpreter/package/tool availability, source/input hashes, and existing CLI results. Add tiny isolated regression fixtures derived independently of the large random fixture. Preserve known defects as explicit expected-failure/reproduction cases until fixed.
- **Tests:** baseline CLI succeeds in the named environment; cases reproduce short/empty input behavior, non-finite actions/times, and action-shape mismatch. Missing video tooling is disclosed. No input hashes change.
- **Exit:** saved characterization report and executable tests; future fixes can change defect expectations deliberately without tuning to retain old counts.

### R01 — Implement the minimum shared records and validators

- **Owner area / priority:** `01_data_pipeline/records.py` and record validation; first foundation.
- **Depends on:** R00.
- **Story:** all components exchange the same episode, annotation, and finding records instead of parsing prose.
- **Implement:** source/episode identity, channel semantics, media segment/time mapping, capability report, annotation/revision, finding, and purpose-specific export reference. Define exact independent states for annotation approval, finding disposition, and error confirmation. Record per-stream provenance for mixed sources.
- **Tests:** valid round-trip; invalid version/ID/reference; finite interval bounds; mixed units; missing clocks; incompatible dimensions; unknown outcome; out-of-bounds source paths; changed content invalidates old approval.
- **Exit:** a small versioned record fixture set validates without importing UI, ROS, or any model. This is not implementation of every future contract field.

### R02 — Open one actual pinned public episode

- **Owner area / priority:** `data_pipeline` source adapter; first data path.
- **Depends on:** R01.
- **Story:** I can load a real episode with its instruction, exact source references, streams, and units.
- **Implement:** inspect native task/episode tables and selected rows from the pinned SO-101 source; resolve path templates/episode offsets; preserve raw row references/order; expose two cameras and the actual task mapping. Use explicitly selected local/cache files; confirm permission before redistribution.
- **Tests:** a tiny independently built metadata/shard fixture with two episodes in one file resolves only the requested episode; source task IDs remain dataset-local; missing schema/FPS/required columns is explicit; gripper remains non-angular; no source writes.
- **Integration test:** inspect a real selected episode and verify row count, IDs, task text, and source segments against its native metadata.
- **Exit:** one normalized real episode bundle plus provenance/capabilities; loading all episodes or claiming universal format support is unnecessary.

### R03 — Establish playable, bounded media and honest time mapping

- **Owner area / priority:** `data_pipeline` media resolution plus reviewer media boundary; early risk spike.
- **Depends on:** R02; can run in parallel with R04/R05 after record freeze.
- **Story:** the displayed video interval is actually this episode, not adjacent footage in a shared file.
- **Implement:** declared episode-media start/end, UI episode time conversion, camera availability, and target-machine decode/playback check. If derived playback media is necessary, preserve original/hash and explicit new time mapping.
- **Tests:** first/last/boundary seeks; two cameras; missing/truncated media; selected episode inside a shared file; uncertain sync visibly flagged; decoded dimensions and time mapping checked rather than packet count alone.
- **Exit:** one real segment plays correctly. A codec problem gets an early decision/fallback, not discovery during the final demo.

### R04 — Persist and reload manual annotations before UI complexity

- **Owner area / priority:** `data_pipeline` workspace store; first backend vertical slice.
- **Depends on:** R01; use a contract fixture while R02 runs.
- **Story:** my labels and review decisions survive restart without altering the source.
- **Implement:** one local workspace writer, immutable record revisions, audio-asset references when present, and a committed manifest/selection. Publish new records only after referenced assets are durable. Detect stale edits; do not claim multi-file atomicity from a single file replacement.
- **Tests:** save/reload; stale revision rejected; interrupted write leaves old approved revision usable; missing audio is surfaced; path escape rejected; edited approval revoked; source hashes unchanged.
- **Exit:** manually create a task instruction and one phase annotation, save them, close/reopen, and compare exact IDs/revisions.

## Story group B — Trustworthy checks and a usable text-labeling workbench

### R05 — Add schema/finite-value checks and explicit coverage

- **Owner area / priority:** `data_checker` preflight and structured output; before trustworthy UI badges.
- **Depends on:** R01 and R00; can use fixtures while R02 runs.
- **Story:** corrupt or unsupported input cannot silently receive a clean training approval.
- **Implement:** validate state, action, and timestamp values/dimensions before derivatives/tracking; handle empty/short input; expose evaluated/skipped/error per check. Bridge legacy CLI convenience reports without parsing `issues` prose into canonical data.
- **Tests:** F01/F02 cases now yield structured findings, not crashes or clean passes; missing action/limits/media prerequisites are explicit; unknown outcome remains separate; no automatic `keep_for_training` approval.
- **Exit:** structured findings and coverage work on fixtures and one public episode; legacy behavior changes are documented rather than hidden.

### R06 — Implement timing checks and an isolated fault harness

- **Owner area / priority:** `data_checker` timing/fixture assertions; first experimental result.
- **Depends on:** R05 and R02 for public integration.
- **Story:** known timestamp/recording defects are detected with evidence and unaffected controls remain inspectable.
- **Implement:** check original ordering, duplicate/non-finite times, index inconsistencies, gaps, nominal versus elapsed duration, and missing declared media. Preserve original and normalized references. Distinguish estimated missing samples from observed gaps.
- **Tests:** deterministic duplicate/backward/gap/NaN/shape cases; all-short/all-invalid inputs; expected reason/channel/location matching; controls' unexpected findings saved; dataset subsets do not trigger false whole-shard video mismatches.
- **Exit:** expected-versus-observed report with misses/errors/controls and a public-data report. Do not add lag/jerk complexity to meet an arbitrary “five checks” quota.

### R07 — Build a read-only reviewer against the actual bundle

- **Owner area / priority:** `episode_review`; first visible UI.
- **Depends on:** R02/R03/R05; layout work can use frozen R01 fixtures earlier.
- **Story:** I can watch one episode, switch cameras, inspect named traces, and see findings/coverage.
- **Implement:** thin local browser interface and a bounded local service over pipeline operations; choose one framework after checking its current docs. Source files are exposed through registered media IDs, not arbitrary filesystem paths. No cloud, account system, or hardware controls.
- **Tests:** actual episode/segment/time display; correct units; unavailable trace/video states; localized finding navigation only when mapping supports it; no unapproved remote access/file-path traversal.
- **Exit:** video, traces, task text, and truthful coverage are visible together; fine synchronization/visual polish are not prerequisites.

### R08 — Add manual task/phase labeling and review

- **Owner area / priority:** `episode_review` using R04 persistence; central accepted scope.
- **Depends on:** R04/R07.
- **Story:** I can label different actions and distinguish what was requested from what was observed.
- **Implement:** episode instruction plus timed phase list, editable text, intended/observed meaning, unknown outcome, revisioned approval, and save/discard navigation.
- **Tests:** interval edges and invalid bounds; unlabeled time stays unlabeled; edit requires reapproval; unsaved navigation; stale save conflict; reload retains exact records.
- **Exit:** a real episode has reviewed manual labels that survive restart. Do not require speech transcription.

### R09 — Export and re-import annotation-only evidence

- **Owner area / priority:** `data_pipeline` export; first complete product path.
- **Depends on:** R04/R06/R08.
- **Story:** another teammate can reopen my approved labels and see their source, limitations, and exclusions.
- **Implement:** freeze included annotation/review revisions; export manifest/task bindings/coverage and exclusions; use source mounts/references that can be rebound on another machine. Do not rewrite native task metadata.
- **Tests:** export/re-import equality; changed source revision requires explicit rebinding; missing media/permission conditions disclosed; failure descriptions are not positive commands; video-only/mock targets cannot pass robot-action eligibility; source and derivatives stay in one split group.
- **Exit / Gate B:** real episode → basic checks → visible review → saved approved text labels → reopened export works. No model or microphone is necessary for this gate.

## Story group C — Complete the accepted audio/error demo

### R10 — Attach simple recorded audio to the same annotations

- **Owner area / priority:** `episode_review` recorder plus pipeline asset store.
- **Depends on:** R04/R08; reuse R09 rather than design a second export.
- **Story:** I can record a voice note for a selected interval while retaining an editable manual text label.
- **Implement:** record/stop/listen/discard, visible capture state, saved asset provenance, no automatic transcription, no assumed word-level alignment. Store actual recording format/duration.
- **Tests:** mocked permission-denied/device-interrupted paths; navigation stops capture; failed asset save does not publish broken approval; text-only workflow still works; automated tests use generated permitted audio, not personal recordings.
- **Manual device acceptance:** record/listen on the presentation machine, reload, and reopen the exported clip. Automated permission mocks alone cannot prove microphone functionality.
- **Exit:** a durable post-hoc audio/text annotation survives export/reload.

### R11 — Review task failures and recoveries without automatic diagnosis

- **Owner area / priority:** `episode_review` error panel and shared store.
- **Depends on:** R04/R06/R08.
- **Story:** I can connect a visible failed attempt or uncertain outcome to evidence and keep it separate from recording corruption.
- **Implement:** minimal task-event vocabulary, evidence interval, uncertainty, proposed/confirmed/rejected/inconclusive review, optional recovery link, and disposition queue.
- **Tests:** original finding preserved after rejection; recovery does not overwrite failure; unknown cause stays unknown; event counts and affected-episode counts differ appropriately; confirmed task failure does not become a positive demonstration by default.
- **Exit:** a reviewed event works on a labeled fixture; annotate public footage only if an event is actually observable. No requirement to find a real failure for the demo.

### R12 — Accept Janhavi/team collector exports without ROS

- **Owner area / priority:** `data_pipeline` CSV/collector adapter; early parallel contract work, implementation after core records.
- **Depends on:** R01/R02 adapter pattern/R05; source identity/sample confirmation for a real integration claim.
- **Story:** the existing collector feeds the same inspection workflow without being rebuilt.
- **Implement:** confirm Janhavi's source/version; read representative metadata/CSV exports; preserve independent streams, source/receive clocks, integer nanosecond precision, configured mapping, calibration confirmation, and recording status. Retain partial capabilities when cameras/outcomes are absent.
- **Tests:** synthetic permitted CSV fixture at different stream rates; reordered named joints; duplicate/zero/reset clock stamps; inherited target timestamps; count inconsistencies; invalid-message counts; missing streams/calibration; camera absence; five mock joints not padded to ReBot; import works with no ROS or collector checkout.
- **Exit:** representative export or clearly labeled fixture appears as a partial episode in the same reviewer. No claim of physical recording readiness without an actual verified pilot.

### R13 — Add physically meaningful motion/tracking only after profiles

- **Owner area / priority:** `data_checker`; deferred beyond basic integrity.
- **Depends on:** R05/R06 and verified channel/time/profile semantics.
- **Story:** advanced metrics reveal useful deviations without diagnosing hardware from incompatible signals.
- **Implement:** per-channel units/limits, gap-aware derivatives, raw and aligned command/measurement metrics, identifiable lag with confidence/unknown, separate gripper rules, and frozen known-good calibration cohorts.
- **Tests:** equivalent degree/radian cases; normalized gripper excluded from angular thresholds; continuous/missing limits; stationary lag unknown; injected offset/lag separately detectable; gaps do not create derivative comparisons; held-out episodes do not set thresholds.
- **Exit:** each enabled metric has source semantics and validated synthetic ground truth. No profile means skipped, not guessed.

## Story group D — Language/model foundation

### R14 — Validate a mock task plan and policy interface

- **Owner area / priority:** `vla_harness`; after Gate B, optional for the presentation.
- **Depends on:** R01/R09 and a reviewed instruction binding; no real checkpoint.
- **Story:** a task instruction connects to structured subgoals or mock policy outputs through explicit, non-executing interfaces.
- **Implement:** fixture TaskRequest/TaskPlan validation, skills/dependencies, input builder, deterministic mock adapter, output rejection, and run records. Use a task applicable to the source for the integration example; keep unrelated illustrative tasks separate.
- **Tests:** cyclic/dangling steps; ambiguous/unsupported skills; absent grounding; stale instruction revision; invalid action shape/NaN/unit/frame; deterministic output; no hardware import or motion; mock outputs rejected as expert training targets.
- **Exit:** instruction/annotation → mock run/plan → saved rejection or validated mock record is reproducible, with no claim of inference or motion.

### R15 — Add robot-action export only against an agreed consumer

- **Owner area / priority:** `data_pipeline` plus policy-owner review; conditional.
- **Depends on:** R09, verified actual action/observation supervision and alignment, selected target-model loader; R12 only if using team data.
- **Story:** the policy team receives a versioned compatible candidate dataset, not an unsupported “training-ready” label.
- **Implement:** native-format writer or model-specific manifest adapter, explicit instruction granularity, action normalization/camera requirements, boundary-safe action chunks, and frozen group splits. Preserve raw data and original-to-derived IDs.
- **Tests:** missing actions/clocks/permission/approval block eligibility; chunks cannot cross excluded or incompatible language intervals; native reader and actual target loader reopen a small export; related clips remain grouped; no held-out threshold tuning.
- **Exit:** recorded loader smoke test supports one named compatibility claim. No training-quality or ReBot-transfer claim follows automatically.

### R16 — Reproduce a real baseline, then evaluate targeted collection

- **Owner area / priority:** policy owner with harness integration; conditional next-semester work.
- **Depends on:** a supported repo/commit/checkpoint/environment and evaluation protocol; R14 interface, R15 if training.
- **Implement:** reproduce a documented supported environment before embodiment adaptation; log actual inputs/outputs/timing. Only after controller/simulator readiness define fixed attempts, task success, language contrasts, and collection hypotheses.
- **Tests:** supported smoke input; negative interface cases; held-out task conditions; explicit loading/interface/task failure separation. Training comparisons control data size, budget, and evaluation protocol.
- **Exit:** evidence-backed baseline or precise blocker. Grounding/control/safety gates are required before any prompt-to-joint rollout or hardware trial.

## Release gate and testing strategy

### R17 — Prove the integrated workflow and freeze the demo

- **Owner area / priority:** integrator across four areas; mandatory for a claimed release.
- **Depends on:** R09; R10/R11 for the full accepted audio/error demo. R12/R14 are optional extensions.
- **Story:** a fresh session can reproduce the workflow without a live robot, network dependency during presentation, or hidden manual repair.
- **Tests:** register pinned source → open exact episode → run basic checks → annotate/review → save/restart → optional record/listen → export/reopen → inspect source/label revisions and exclusions. Include a generated bad-input case, denied microphone, missing media, interrupted save, and stale revision in the regression suite.
- **Evidence:** code/config/source manifest, actual assertions including skips/failures, source hashes, short backup recording, and a limitations note. Environment setup is tested from a clean state before advertising portability.
- **Exit:** documentation shows real commands/UI actions and verified outputs, not placeholder launchers. A known limitation is not silently converted to a passing test.

### Test layers

- **Unit:** record validation, eligibility, time conversion, raw-order checks, finite values, shape checks, revision/approval logic, deterministic fixtures, and task-plan dependencies.
- **Filesystem integration:** shared-shard slicing, metadata lookup, media references, workspace durability, export/reopen/rebind, CSV source clocks, and unchanged input hashes.
- **Browser integration:** playback bounds/camera switching, manual edits/review, save/reload, finding navigation, mocked audio lifecycle/failure paths. Pick a tested browser tool after the UI stack is selected.
- **Manual device checks:** actual AV1/derived-media playback and microphone permission/record/listen on the presentation machine. Do not replace these with synthetic success badges.
- **Optional external integrations:** pinned public-source access, permitted actual collector sample, future real checkpoint. Report their absence separately; private data and hardware never become default test requirements.

Offline unit/integration fixtures should be independently generated, tiny, deterministic, and shareable. They must model two episodes in one media/data shard, mixed units, partial sources, and nonzero media offsets—not only the existing fake format. Do not commit the third-party videos or lab captures just to make tests self-contained.

## Dependency order and parallel implementation

Current dispatch: freeze the parallel boundary/fixture, then all four milestone workers start from one commit. One owns pipeline/store/adapters, one UI/composition, one pure checker/legacy bridge, one pure task/mock harness. Each tests independently and never edits siblings/shared files.

Gate B path: R02/R03/R05 → R07 → R08, with R04 underneath; R06 + R08 + R04 → R09.

Full accepted demo adds R10 and R11, then R17. Request Janhavi's collector sample during R01, but do not block public-data work waiting for it.

Assign one integrator to shared contracts/root dependencies/end-to-end acceptance. The first-release exact dictionary shapes are frozen before workers start; no worker waits for another's classes. Do not merge incompatible “working” branches and hope to reconcile IDs later.

### Cut order when time is constrained

Defer R16/R15, advanced R13 metrics, R14, and real R12 pilot integration before sacrificing save/reopen correctness, honest preflight coverage, or the backup demo. Preserve manual text even if microphone recording has a device blocker. Do not expand into model training or a second UI stack to compensate for a broken first source.

## Strategic semester outlook (future work, not extra implementation milestones)

### Presentation delivery

**Minimum:** one public episode inspected, known recording defects tested, one spoken video label saved/exported, and a reproducible evidence packet.

**Target:** a connected reviewer with readable findings, trace inspection, audio recording, persisted review decisions, and tested exports.

**Stretch:** mock policy-interface harness or a second public dataset adapter, only after the integrated demo is stable.

No new training, physical deployment, or autonomous rollout is required for this delivery.

### January 2027 — Reproducible foundation

- Stabilize the public-data adapter and review/annotation workflow.
- Pin tested dependencies and source revisions.
- Agree on a proposed team data contract with recording/arm owners.
- Recover Andy's last runnable setup or record why it is unavailable.
- Review task/action vocabulary, annotation approval rules, and recording-versus-task error categories with dataset and policy owners.
- Test the structured task-plan contract on fixtures, including ambiguous prompts and missing-grounding rejection; coordinate planning ownership.

Acceptance: a teammate can reproduce the offline demo from documented inputs and inspect its provenance; unsupported checks are explicit.

### February — Team pilot and simulation decision

- Inspect one permitted export from the actual team recorder, when available.
- Resolve per-channel mapping/units, clocks, calibration references, and outcome labels.
- Tune checks against reviewed known-good/known-bad pilot recordings.
- Validate timed action labels and reviewed task-error evidence; export annotation-only data separately from action-supervised candidates.
- Choose a simulation path deliberately: mock-controller integration and physics-based manipulation answer different questions.

Acceptance: reviewer displays the pilot correctly and findings are reviewed with hardware owners. If no team data exists, continue public-data validation and record the blocker rather than invent pilot results.

### March — Supported policy baseline

- Reproduce one checkpoint in its documented supported environment.
- Record preprocessing, cameras, action normalization, timing, and model revision.
- Confirm a scripted controller and success predicate before adapting any policy to a fixed ReBot simulation task.
- If justified, propose targeted data collection for categorized failures.
- Connect observed trial errors to versioned inputs/instructions and a held-out evaluation protocol rather than train immediately on every flagged episode.
- If supported, connect task subgoals to observed object/target poses and a verified simulation/controller mapping. Demonstrate prompt-to-joint targets only with explicit grounding, conventions, timing, and feedback.

Acceptance: a supported baseline has saved evidence, or a precise reproducible blocker. Do not infer embodiment compatibility from a successful load or matching action size.

### April — Conditional research evaluation

If data, baseline, and evaluation readiness permit:

- Compare unfiltered, QA-curated, and size-matched randomly selected demonstrations.
- Freeze task splits, training budgets, model configuration, and evaluation protocol.
- Keep related episodes/scenes/operators from leaking across train/evaluation splits.
- Report task success with denominators, seeds/repeated runs where feasible, failure categories, and timing.
- Consider a controlled language-label comparison only with an appropriate baseline and budget.

Acceptance: documented evidence can distinguish effects of curation from dataset size and other changes. No performance improvement is assumed.

Physical trials require a separate team-approved safety and calibration gate; they are not a dependency for an honest simulation/offline result.

### Semester goal levels

- **Minimal:** reproducible review/validation/annotation tooling and one supported baseline or precise blocker.
- **Nominal:** accepted team recording interface, reviewed pilot export, and a fixed simulated task with a valid controller/evaluation contract.
- **Reach:** evidence-backed policy/curation or language-label study; approved hardware transfer only if readiness permits.

Webcam control, gloves, advanced audio alignment, and larger synthetic datasets remain separate pilots. Add them only when they answer a defined question and have an owner.

### Fine-tuning decision

Fix broken cameras, clocks, action conventions, simulation, or model loading first. Consider fine-tuning only after comparable baseline failures are categorized and a targeted recording pilot could plausibly address them. If the agreed task already works, retain the baseline and defer unnecessary training.

Update [progress](progress.md) with evidence and blockers at each milestone rather than treating the calendar as proof of completion.
