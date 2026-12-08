# Recording validation: component specification

Status: existing prototype code retained; this folder now also owns the validation-harness specification. No new check logic or regression tests were implemented by creating this file.

Implementation backlog: [R00, R05, R06, and deferred R13](../docs/planning/roadmap.md). Runtime review confirmed preflight defects; tests for them take priority over additional motion heuristics.

## Responsibility

Keep integrity checks, fixture construction, assertion-based validation, and structured reports together in the existing component. Do not create a second `validation/` package beside it.

This tests recordings and checker behavior. It does not determine scene objects, transcribe speech, execute tasks, or approve training data automatically.

## Existing files

- `check_episodes.py`: prototype loading/checking/reporting.
- `make_fake_dataset.py`: synthetic joint signals with intended defects.
- `joint_limits_example.yaml`: example settings, not a complete approved robot profile.
- `README.md`: existing usage and limitations.

Preserve working behavior while adding isolated tests. A previously reported smoke run is not proof of general public-data compatibility or all checks' correctness.

## Contract sources

- [Validation design](../docs/components/validation-harness.md)
- [Structured findings and review coverage](../docs/data/data-contract.md)
- [Public source profile](../docs/data/dataset-profile.md)
- [Pipeline input boundary](../01_data_pipeline/SPEC.md)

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
