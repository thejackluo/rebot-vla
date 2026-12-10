# Milestone 3 — Validation and defect harness handoff

Historical component test notes. Public-source integration was exercised later
by the review integration suite. See the [current guide](readme.md) and
[project progress](../docs/planning/progress.md) for the integrated status.

## Implemented

- Pure `data_checker.validation.validate_episode(bundle, config=None)` implementation.
- `data_checker.validation.run_fault_suite(bundle, config=None)` controlled experiment: baseline plus three independent deep-copied perturbations through the same validator.
- Seven frozen check IDs with schema/finite/timing/media coverage and explicit physical prerequisites.
- Per-stream timing expectations from each stream's `nominal_rate_hz`; camera/bundle FPS is not used for sample-gap or drop checks.
- Stable run IDs from canonical bundle/config normalization, including direct NaN/inf tokens.
- JSON-finite findings, metrics, coverage, and error records.
- Legacy bridge from the existing `check_episodes.Dataset` loader to `rebot.parallel/1` bundles, including `nominal_rate_hz` from the dataset frame rate.
- Legacy CLI option `--validation-json` writes a `rebot.validation-batch/1` document for all episodes without replacing existing CSV/Markdown/PNG convenience output.
- Deterministic defect harness with controls and execution/detection/false-alarm counters.
- Independent test runner: `03_validation_harness/run_tests.py`.

## Test command

```powershell
C:\miniconda3\python.exe 03_validation_harness/run_tests.py
```

Actual result: **54 tests passed**, 0 failures, 0 skips.

Additional real smoke commands:

```powershell
C:\miniconda3\python.exe 03_validation_harness/make_fake_dataset.py --out local_data/fake_dataset
C:\miniconda3\python.exe 03_validation_harness/check_episodes.py --root local_data/fake_dataset --urdf local_data/fake_dataset/fake_robot.urdf --labels local_data/fake_dataset/labels.csv --out local_results/fake_smoke --validation-json local_results/fake_smoke/validation.json
C:\miniconda3\python.exe -m compileall -q 03_validation_harness
```

Actual smoke: 12 episodes generated; legacy report was `3 pass, 6 warn, 3 fail`; `validation.json` contained 12 reports (`11 pass, 1 warn` for integrity) and all 12 had `training_eligibility="undecided"`. The validation status is not a re-labeling of the legacy physical/task report; physical checks remain explicitly skipped. These are measured synthetic fixture results, not public-dataset accuracy claims.

## Public imports/signatures

```python
from data_checker.validation import validate_episode, run_fault_suite
report = validate_episode(bundle, config=None)
suite = run_fault_suite(bundle, config=None)

from data_checker.legacy_bridge import bundle_from_legacy_dataset
bundle = bundle_from_legacy_dataset(dataset, episode_index, outcome="unknown", units="deg")

from data_checker.harness import make_default_cases, evaluate_cases, write_harness_report
```

`run_fault_suite` returns `schema_version="rebot.fault-suite/1"`, deterministic
`run_id`, `episode_key`, `test_mode="controlled_faults"`, `baseline_report`,
three `cases`, `summary`, and `training_eligible=False`. Each case has
`case_id`, `expected_code`, `injected_sample_ids`, `observed_codes`, `outcome`
(`detected`/`missed`/`skipped`/`error`), `reason`, and the actual `report` or
null. `summary` contains `eligible`, `detected`, `missed`, `skipped`, and
`errors`; `eligible` counts cases that executed to a detection or miss.

Required cases:

1. `duplicate-timestamp` → `timing.non_monotonic`
2. `wire-null-action` → `finite.invalid_action` (null value plus a `NaN` quality event)
3. `truncated-action-vector` → `schema.invalid_shape`

Detection requires the expected code on the injected sample ID, not merely a
pre-existing finding elsewhere in the report.

## Implemented evidence

- Shared fixture passes with required schema/finite/timing checks complete.
- Shared-fixture fault suite measured result: `summary={"eligible":3,"detected":3,"missed":0,"skipped":0,"errors":0}`. Cases were `duplicate-timestamp` (injected `state-1`), `wire-null-action` (injected `action-0`), and `truncated-action-vector` (injected `action-0`); all reports were actual non-null validator reports and the input bundle was unchanged.
- Timing tests cover one episode with 100 Hz state, 20 Hz action, and a 30 FPS camera; per-stream intervals/thresholds are used, and a 0.02 s state gap is detected even though it is below a 30 FPS interval.
- Unknown `nominal_rate_hz` keeps order/repeat/frame-index checks, leaves gap thresholds null, and marks rate-based metrics unavailable. A within-episode clock reset is reported as `timing.non_monotonic` with `clock_reset_pairs=1` and the original adjacent sample IDs.
- Camera `has_audio` accepts `true`, `false`, or `null`; strings, numbers, lists, and objects remain `schema.invalid_shape` findings.
- 18-case default harness probe: 14 defect cases, 4 controls, 14 detections, 0 misses, 0 execution errors, 0 control false alarms.
- Direct NaN/inf, wire null+quality-event, ragged values, empty stream, missing action, duplicate/backward timestamps, frame-index gaps, timestamp gaps, legacy bridge, immutability, JSON finiteness, and run-ID stability are covered.
- The synthetic CLI leaves existing report behavior and `keep_for_training` convenience behavior separate from the frozen validation report.
- Malformed-input audit added 29 focused tests covering: non-dict bundle/streams/samples, wrong sample member types, missing sample keys, camera field types/enums, malformed quality events, duplicate sample IDs, huge integer tokens, non-dict/wrong-type config, unknown/duplicate required checks, physical-skip severity, media missing versus unknown, outcome preservation, and byte-identical non-finite reports.
- Legacy bridge audit covers invalid episode selectors, missing/null `frames`, present-null cells, missing timestamp/action columns, strings/NaN/inf, unordered `_source_row` restoration, numpy scalars, empty frames, and input immutability.

## Audit fixes in this pass

- `_coerce_float` now treats integers beyond IEEE-754 range as invalid tokens instead of raising `OverflowError` inside check execution (previously produced `error` checks, or an uncaught error for `gap_factor`).
- Canonical run-ID normalization uses hexadecimal for multi-thousand-digit integers, so `json.dumps(..., allow_nan=False)` and hashing cannot hit Python's decimal conversion limit. Sample IDs, stream keys, camera IDs, and raw-token diagnostics use the same safe text conversion.
- Set-valued `required_checks` are sorted before normalization, so run IDs and coverage order are stable across processes/hash seeds.
- Unknown required check IDs are exposed in `errors` as `config.unknown_required_check` and make coverage incomplete instead of silently weakening validation.
- Schema now flags non-string `episode_key`, duplicate sample IDs per stream, malformed quality-event entries, and wrong camera field types/enums. All use the existing `schema.invalid_shape` / `schema.missing_field` codes; no check ID changed.
- Legacy `episode_index` is rejected with `ValueError({code,message,details})` when it is not a non-negative integer; it is no longer silently replaced with episode 0. Missing/null `frames` raise the same envelope instead of `AttributeError`/`TypeError`.
- Present-but-null legacy cells (values, timestamp, frame index) now emit `invalid_token` quality events; absent columns do not invent events or timestamps.

## New requirements in this pass

- `run_fault_suite` is a public boundary, not a test-only helper. It deep-copies the baseline and every perturbation and calls the same `validate_episode`; it never mutates the input or writes source files.
- Fault cases choose an actual valid timestamp pair, finite action value, or declared compatible action vector. If none exists (partial/empty/no-action bundle), the case is `skipped` with a reason and null report instead of being counted as detected.
- Baseline `(code, sample_id)` evidence is excluded from detection matching, so a pre-existing unrelated finding cannot make an injected case pass.
- Timing never uses camera/bundle FPS as a stream interval. Each stream uses `nominal_rate_hz`; heterogeneous rates have per-stream metrics and no single global interval/threshold.
- Missing/invalid `nominal_rate_hz` is treated as an unknown rate for gap expectations (and invalid declared values are a schema finding). Timestamps are never sorted; backward jumps are preserved and counted as possible clock resets.
- The legacy bridge publishes the dataset frame rate as each stream's `nominal_rate_hz`, so existing CLI timing behavior remains defined by stream metadata rather than camera FPS.
- Camera `has_audio` is optional metadata: boolean or null accepted; other types rejected.

## Unresolved / not tested

- Real public/physical SO-101 ingestion and row/video decoding are not claimed.
- Physical joint-limit, motion, and tracking checks remain explicitly skipped.
- `ffprobe`/camera synchronization are not claimed by the pure checker or synthetic smoke.
- The default harness probe is a defect/control audit, not ground-truth accuracy on real data.
- Legacy labels map only the existing CSV fields; outcome semantics remain unknown if the label file is absent or malformed.
- Camera presence remains declaration-only; field-type checks do not establish that media files decode or that `media_id` resolves.
- Unknown required checks are reported through `errors`/`coverage`, not as an eighth check. A consumer that reads only `checks` must also inspect `coverage.unknown_required_checks` or `errors`.
- Duplicate sample IDs and malformed camera/quality-event structure reuse `schema.invalid_shape` / `schema.missing_field`; no new finding code was added to the frozen contract.
- The legacy bridge derives duration from row count and declared fps when fps is present. It is a derived recording span, not an independent timestamp measurement.
- Run-ID stability is tested within the suite and manually across hash seeds for set-valued required checks; no formal multi-process determinism harness is committed.
- The shared fixture is synthetic; `run_fault_suite` has not been exercised against the real pinned SO-101 episode in this worktree, and the Milestone 2 UI/service integration runner is not present here.
- `rebot.fault-suite/1` is the suite's own schema version; no separate frozen version string was prescribed beyond the required return keys.
- `summary.eligible` means cases that executed to `detected` or `missed`; `errors` are counted separately, matching the earlier defect-harness convention.
- `nominal_rate_hz` is treated as a declared stream rate, not an independently measured rate. Missing rates disable gap judgment rather than inferring a rate from other streams or camera FPS.
- Clock-reset detection is based on a backward timestamp jump in original sample order. It does not attempt to identify the simulator's reset event ID or reorder samples.

## Scope

Only `03_validation_harness/**` was changed for this milestone. No shared docs, siblings, root dependencies, private collector data, or hardware was edited.
