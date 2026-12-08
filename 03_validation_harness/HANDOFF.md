# Milestone 3 — Validation and defect harness handoff

## Implemented

- Pure `data_checker.validation.validate_episode(bundle, config=None)` implementation.
- Seven frozen check IDs with schema/finite/timing/media coverage and explicit physical prerequisites.
- Stable run IDs from canonical bundle/config normalization, including direct NaN/inf tokens.
- JSON-finite findings, metrics, coverage, and error records.
- Legacy bridge from the existing `check_episodes.Dataset` loader to `rebot.parallel/1` bundles.
- Legacy CLI option `--validation-json` writes a `rebot.validation-batch/1` document for all episodes without replacing existing CSV/Markdown/PNG convenience output.
- Deterministic defect harness with controls and execution/detection/false-alarm counters.
- Independent test runner: `03_validation_harness/run_tests.py`.

## Test command

```powershell
C:\miniconda3\python.exe 03_validation_harness/run_tests.py
```

Actual result: **42 tests passed**, 0 failures, 0 skips.

Additional real smoke commands:

```powershell
C:\miniconda3\python.exe 03_validation_harness/make_fake_dataset.py --out local_data/fake_dataset
C:\miniconda3\python.exe 03_validation_harness/check_episodes.py --root local_data/fake_dataset --urdf local_data/fake_dataset/fake_robot.urdf --labels local_data/fake_dataset/labels.csv --out local_results/fake_smoke --validation-json local_results/fake_smoke/validation.json
C:\miniconda3\python.exe -m compileall -q 03_validation_harness
```

Actual smoke: 12 episodes generated; legacy report was `3 pass, 6 warn, 3 fail`; `validation.json` contained 12 reports (`11 pass, 1 warn` for integrity) and all 12 had `training_eligibility="undecided"`. The validation status is not a re-labeling of the legacy physical/task report; physical checks remain explicitly skipped. These are measured synthetic fixture results, not public-dataset accuracy claims.

## Public imports/signatures

```python
from data_checker.validation import validate_episode
report = validate_episode(bundle, config=None)

from data_checker.legacy_bridge import bundle_from_legacy_dataset
bundle = bundle_from_legacy_dataset(dataset, episode_index, outcome="unknown", units="deg")

from data_checker.harness import make_default_cases, evaluate_cases, write_harness_report
```

## Implemented evidence

- Shared fixture passes with required schema/finite/timing checks complete.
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

## Unresolved / not tested

- Real public/physical SO-101 ingestion and row/video decoding are not claimed.
- Physical joint-limit, motion, and tracking checks remain explicitly skipped.
- `ffprobe`/camera synchronization are not claimed by the pure checker or synthetic smoke.
- Camera presence remains declaration-only.
- The default harness probe is a defect/control audit, not ground-truth accuracy on real data.
- Legacy labels map only the existing CSV fields; outcome semantics remain unknown if the label file is absent or malformed.
- Camera presence remains declaration-only; field-type checks do not establish that media files decode or that `media_id` resolves.
- Unknown required checks are reported through `errors`/`coverage`, not as an eighth check. A consumer that reads only `checks` must also inspect `coverage.unknown_required_checks` or `errors`.
- Duplicate sample IDs and malformed camera/quality-event structure reuse `schema.invalid_shape` / `schema.missing_field`; no new finding code was added to the frozen contract.
- The legacy bridge derives duration from row count and declared fps when fps is present. It is a derived recording span, not an independent timestamp measurement.
- Run-ID stability is tested within the suite and manually across hash seeds for set-valued required checks; no formal multi-process determinism harness is committed.

## Scope

Only `03_validation_harness/**` was changed for this milestone. No shared docs, siblings, root dependencies, private collector data, or hardware was edited.
