# Milestone 3 — Recording validation and defect harness

## Parallel assignment: read this first

Implement this milestone only. Required reading: this file, the [frozen boundary](../data/parallel-contract.md), [shared fixture](../data/parallel-v1.fixture.json), timing rules in the [simulation contract](../data/simulation-interface-contract.md), and existing checker/generator.

Edit only `03_validation_harness/**`. No siblings/shared/root/private edits; no other agents. Start against fixture dictionaries without importing or waiting for a source adapter.

This is one of exactly four parallel deliverables. First-release scope explicitly skips advanced physical metrics despite broader future requirements below.

## Files and exact interface

Implement `data_checker.validation.validate_episode(bundle, config=None)` as pure, non-mutating, deterministic, and JSON-finite.

Also implement `data_checker.validation.run_fault_suite(bundle, config=None)` from the frozen boundary. The visual UI calls this actual function; do not leave the controlled experiment only inside hidden unit tests.

```text
03_validation_harness/
  data_checker/
    __init__.py
    validation.py
    legacy_bridge.py
  check_episodes.py
  make_fake_dataset.py
  run_tests.py
  tests/test_*.py
  handoff.md
```

Keep current CLI flags/convenience output where practical. Bridge the legacy Dataset object to frozen records; do not duplicate native ingestion. Structured reports are authoritative; no prose parsing.

### Checks and exact scope

Emit all seven frozen IDs:

- schema: envelope/channel/sample structure and vector dimensions; shape mismatch is explicit.
- finite: state/action/timestamp, direct NaN/inf and wire null+quality_events.
- timing: original-order repeats/backward stamps/gaps/indices, nominal duration versus observed span.
- media_presence: declared availability only; pure core never probes filesystem/decoding.
- joint_limits, motion, tracking: skipped with missing-profile prerequisites in this milestone.

Default required checks schema/finite/timing. Healthy four-sample fixture passes; short duration is not an arbitrary default failure. Unknown camera mapping is visible; unknown outcome remains unknown; training_eligibility always undecided.

Stable codes: `schema.invalid_shape`, `schema.missing_field`, `schema.empty_stream`, `finite.invalid_state`, `finite.invalid_action`, `finite.invalid_timestamp`, `timing.non_monotonic`, `timing.frame_index_gap`, `timing.timestamp_gap`, `media.missing`, `prerequisite.missing_profile`, `prerequisite.insufficient_samples`, `prerequisite.media_unknown`.

Findings include affected stream/sample IDs, valid interval if available, measurement/threshold. Invalid timestamps fail finite and explicitly block/flag dependent timing. Gap factor 1.5 warns on observed gaps, not a fabricated exact sensor-drop count.

### Regressions and CLI

Confirmed baseline defects: four-row-only crash; all-NaN actions, shape mismatch, and NaN timestamp could pass episode 0; unknown success could retain training approval.

Fix preflight/coverage/eligibility, not expected input data. Legacy 3/6/3 counts are characterization, not the correctness target.

Represent invalid source tokens as null+quality_events; never backfill raw measurements. Empty/short/all-invalid cases cannot reach uncaught statistics failures.

Keep existing numbered-folder CLI working on its synthetic fixture and add validation.json. Disclose changed statuses/skips. No sync claim from absent ffprobe or matching counts. Tests cannot overwrite user reports/committed fixtures.

## Independent acceptance and handoff

Run `python 03_validation_harness/run_tests.py`, with no sibling imports.

Assert healthy shared fixture; empty/one/four/ragged/all-invalid cases without crashes; invalid commands/times fail; original duplicate/backward/gap/index evidence retained; absent actions/mismatches cannot hide; missing versus unknown media differs; mixed units never share guessed thresholds; required skips/errors affect aggregate; input deeply unchanged; output JSON-finite/stable; CLI has no UI/ROS/model dependency.

Generate expected/observed fault manifest/report with eligible cases, detections, misses, execution errors, and control false alarms separately. Public flags are not ground-truth accuracy labels.

The visual suite uses baseline plus three independent deep-copied perturbations, invokes the same validator, matches injected code/sample IDs, and never edits source files. Test no hardcoded detected counts, honest skips for partial inputs, deterministic results, and unchanged inputs.

Simulation/collector timing uses each stream's nominal_rate_hz and clock_id rather than camera FPS. Add cases with 100 Hz state, 20 Hz action, and 30 FPS camera, unknown rate, and within-episode simulation-clock reset. No simulator import is required.

Deliver `03_validation_harness/handoff.md`: actual tests/skips, exact import/signature, CLI changes, fixture report, and deferred physical metrics. Native public-data loader integration is not a reason to wait.

## Original component requirements and rationale

Status: existing prototype code retained; this folder now also owns the validation-harness specification. No new check logic or regression tests were implemented by creating this file.

Historical story mapping: R00, R05, R06; R13 advanced physical metrics are deferred. The assignment above defines first-release checks.

## Responsibility

Keep integrity checks, fixture construction, assertion-based validation, and structured reports together in the existing component. Do not create a second `validation/` package beside it.

This tests recordings and checker behavior. It does not determine scene objects, transcribe speech, execute tasks, or approve training data automatically.

## Existing files

- `check_episodes.py`: prototype loading/checking/reporting.
- `make_fake_dataset.py`: synthetic joint signals with intended defects.
- `joint_limits_example.yaml`: example settings, not a complete approved robot profile.
- `readme.md`: existing usage and limitations.

Preserve working behavior while adding isolated tests. A previously reported smoke run is not proof of general public-data compatibility or all checks' correctness.

## Contract sources

- [Validation design](../components/validation-harness.md)
- [Structured findings and review coverage](../data/data-contract.md)
- [Public source profile](../data/dataset-profile.md)
- [Pipeline assignment](milestone-1-data-pipeline.md)

## Inputs and outputs

Input: normalized episode streams with original-order/source references, per-channel semantics, timing, and optional verified physical limits.

Output: versioned findings, check availability, metrics/thresholds, run metadata, and isolated-test results. Continue existing CSV/Markdown outputs as convenience views; structured records must preserve information prose cannot.

The checker may inspect a partial team CSV export. It must explicitly skip absent video/physical-limit/tracking checks, not fail to launch merely because a full training dataset is unavailable.

## General architecture

1. Resolve prerequisites per check.
2. Validate raw structure/values/timing before downstream calculations.
3. Run eligible checks without mutating source data.
4. Save findings, metrics, coverage, errors, and configuration.
5. For fixtures, compare with declared expected findings and unaffected controls.

Reusable checks accept records rather than UI state. The existing loader can be bridged to normalized bundles without a large pre-demo rewrite. Shared record definitions belong to the pipeline contract; checker-specific math and fixtures stay here.

## First implementation slice

Schema/dimensions, finite values, timestamp ordering/gaps, frame-index consistency, and duration summaries. Keep action/state semantics, physical limits, derivatives, and camera alignment conditional.

For the selected public dataset, five arm channels and one normalized gripper cannot share one angular threshold. Native action/state vector equality alone does not justify a leader/follower interpretation.

Do not interpolate invalid values into apparent original observations. Any analysis-only repair must be explicit and cannot erase the original finding.

## Validation harness

Use deterministic fixtures with one primary injected defect, source references, a seed, and expected reason/location/severity. Retain controls and unexpected findings.

First cases:

- Duplicate timestamp.
- Missing samples/time gap.
- Non-finite state or command.
- Incompatible shape.
- Declared missing camera.
- Constant channel warning with no hardware diagnosis.

Additional tracking/limit cases need fixture-defined comparable units/channels. Report eligible cases and detections/misses/errors separately. Do not infer detection accuracy from unlabeled public data.

## Failure behavior

Empty/short/unreadable/all-invalid inputs produce explicit outcomes rather than an uncaught statistics error. A failed check execution is an error, not a pass. Missing prerequisites yield skipped/incomplete coverage.

Task success and training suitability stay separate from recording integrity. Do not use the current `keep_for_training` field as automatic approval when outcomes or required checks are unknown.

## Acceptance tests

- [ ] Every advertised check has an isolated assertion-based case.
- [ ] Controls' unexpected warnings/failures are included in results.
- [ ] Invalid actions, incompatible shapes, empty input, and insufficient derivative samples are handled.
- [ ] Per-channel units and required mappings gate physical comparisons.
- [ ] A partial team-recording fixture lists unsupported checks explicitly.
- [ ] One pinned public sample passes an ingestion test, with actual findings recorded.
- [ ] Identical source/configuration yields repeatable findings.
- [ ] Raw files remain unchanged.
- [ ] UI and CLI report the same findings for the same bundle/configuration.

## Completion evidence

Keep fixture manifest, expected/observed assertions, raw output/logs, input/config/code revisions, and control false alarms. No hardcoded “9/9” target is accepted as a substitute for measured results.
