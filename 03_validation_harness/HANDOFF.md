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

Actual result: **13 tests passed**, 0 failures.

Additional real smoke commands:

```powershell
C:\miniconda3\python.exe 03_validation_harness/make_fake_dataset.py --out local_data/fake_dataset
C:\miniconda3\python.exe 03_validation_harness/check_episodes.py --root local_data/fake_dataset --urdf local_data/fake_dataset/fake_robot.urdf --labels local_data/fake_dataset/labels.csv --out local_results/fake_smoke --validation-json local_results/fake_smoke/validation.json
C:\miniconda3\python.exe -m compileall -q 03_validation_harness
```

Actual smoke: 12 episodes generated; legacy report was `3 pass, 6 warn, 3 fail`; `validation.json` contained 12 reports and all 12 had `training_eligibility="undecided"`. These are measured synthetic fixture results, not public-dataset accuracy claims.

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

## Unresolved / not tested

- Real public/physical SO-101 ingestion and row/video decoding are not claimed.
- Physical joint-limit, motion, and tracking checks remain explicitly skipped.
- `ffprobe`/camera synchronization are not claimed by the pure checker or synthetic smoke.
- Camera presence remains declaration-only.
- The default harness probe is a defect/control audit, not ground-truth accuracy on real data.
- Legacy labels map only the existing CSV fields; outcome semantics remain unknown if the label file is absent or malformed.

## Scope

Only `03_validation_harness/**` was changed for this milestone. No shared docs, siblings, root dependencies, private collector data, or hardware was edited.
