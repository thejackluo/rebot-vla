# Recording validation harness

Design notes for the implemented integrity checker and defect fixtures.
The later sections also describe physical checks that remain deferred.

Implementation: [recording validation](../../03_validation_harness/readme.md), which keeps the legacy checker and reusable core in one component.

## Purpose

Measure whether a checker detects a known recording defect and whether it raises false alarms on unaffected controls. Public-data profiling and controlled defect validation answer different questions.

The harness tests software behavior; it is not a robot simulator or VLA benchmark.

## General architecture

1. **Source adapter:** exposes raw order, declared schema, timestamps, and source references.
2. **Prerequisite resolver:** marks which checks are eligible given units, timing, channels, and limits.
3. **Check runner:** computes independent structured findings without repairing the raw input.
4. **Fixture builder:** creates deterministic isolated cases and expected findings outside the source dataset.
5. **Assertion evaluator:** compares actual reason/location/severity against declared expectations and controls.
6. **Run writer:** saves configuration, findings, coverage, logs, and test summary.

Checks consume episode records, not UI widgets. The same checker can run through a command or a reviewer-triggered job. A job has pending/running/completed/failed state, distinct from the data's pass/warn/fail/incomplete result.

Separate fixture tests from public-data integration runs in reports. Compare against a frozen fixture/configuration, not whichever thresholds happened to make the current sample look good.

## Existing starting point

- [`check_episodes.py`](../../03_validation_harness/check_episodes.py): loader, heuristics, CSV/Markdown reports, and optional plots.
- [`make_fake_dataset.py`](../../03_validation_harness/make_fake_dataset.py): generated joint signals with seeded perturbations.
- [Component guide](../../03_validation_harness/readme.md): current commands, code map, and limitations.

Do not assume the generator's intended clean controls pass. Its videos, when generated, contain random imagery. Its fake robot bounds are fixture settings, not approved ReBot limits.

## First checks

Prioritize schema/dimensions, finite values, timestamp ordering, missing samples/frame indices, and duration reporting. Make physical limits, derivatives, tracking, and camera alignment conditional on verified prerequisites.

Report each check as evaluated/skipped/error. Failed task labels are outcomes, not necessarily corrupt recordings. Unknown outcomes remain unknown.

## Isolated test cases

Build each case from a known control, keeping its expected finding and location in a manifest:

- Duplicate timestamp → timestamp-order finding at the duplicate.
- Timestamp gap / removed samples → timing-gap finding with observed interval and estimated missing count, clearly distinguished.
- Non-finite state or command → invalid-value finding before downstream math.
- State/action shape mismatch → explicit schema finding, not silent omission or crash.
- Missing declared camera → missing-stream finding.
- Constant channel → review warning, not a hardware diagnosis.
- Known joint-bound violation → failure only with fixture-defined units and limits.
- Known tracking offset/delay → report raw and aligned errors only in fixtures with declared comparable channels.

Use one isolated corruption per primary case. Additional findings can be legitimate; store them instead of pretending all non-target findings are false positives. Include short, empty, all-invalid, and all-stationary inputs to test graceful failure.

## Evaluation

For each check and severity of injected defect, report eligible cases, detected cases, misses, and execution errors. For unaffected controls, report unexpected warnings/failures by check. State the matching rule: expected reason code, affected channel, and location tolerance.

Do not collapse unrelated defects into a single impressive detection percentage. Control false alarms and injected-defect detection need separate denominators. Store seeds, fixture parameters, dataset/config versions, and checker commit.

Public-data flags are candidates for human review, not ground-truth corruption labels. Do not compute detection accuracy from unlabeled public episodes.

## Findings from the original code review

The original source inspection found the issues below. Later regression tests
and the reusable validation core address these cases; this list preserves the
reason for that work, not a claim that every original defect remains open:

- The loader sorts by episode/frame index; preserve original order and identify duplicates before normalization.
- Nominal-rate derivatives can misinterpret gaps. Segment at invalid intervals and use actual timing; mark insufficient samples explicitly.
- State values are filled after a non-finite finding. Preserve raw values and disclose/avoid analysis-only interpolation; never repair the source silently.
- Action/state dimension equality does not establish semantic compatibility.
- Current motion thresholds assume a shared angular unit; exclude or separately configure gripper/normalized channels.
- Video counts/metadata spans do not establish camera-to-state synchronization.
- Missing checks are not fully represented in the output.
- Current `keep_for_training` is too strong for incomplete checks or unknown task outcome.
- Very short datasets can leave no derivative population; handle this without crashing.

Keep initial code changes targeted. Freeze reproducible behavior with tests before modularizing.

## Acceptance

- [ ] Deterministic manifest records intended defects and controls.
- [ ] Each demonstrated check has an isolated test.
- [ ] Non-finite actions and incompatible shapes are explicitly handled.
- [ ] Skips/errors appear in saved output and reviewer coverage.
- [ ] Public-data adapter is tested against a fixed small sample.
- [ ] Test results include unexpected findings and failures, not just passes.
- [ ] Repeated runs with identical inputs/config produce identical findings.
- [ ] Original recordings remain unchanged.

## Annotation and export validation

Extend the harness as those features are implemented:

- Reject out-of-bounds, reversed, or non-finite segment times and dangling media references.
- Validate label kinds, taxonomy version, approval revision, and error evidence links.
- Preserve unknown/occluded behavior rather than require guessed phase labels.
- Invalidate approval when approved content or timing changes.
- Keep whole-task instructions from being silently replaced by phase narration.
- Ensure video-only input cannot receive robot-action-training eligibility.
- Keep corrupted copies, repeated footage, and annotations of the same source in the same split group.
- Prevent excluded failure segments or their overlapping action chunks from leaking into successful-demonstration exports.
- Confirm that rejected findings remain in history rather than disappearing from evidence.

The checker validates record structure and eligibility rules, not whether a human's visual interpretation is correct. Evaluate annotation agreement separately if the project later needs label-quality measurements.

## Artifacts

Proposed: fixture manifest, structured findings, per-case expected/observed results, and a short validation summary. Only actual runs may supply presentation counts. Do not copy the earlier “9/9” or “3 clean” slide claims until reproduced under a recorded configuration.
