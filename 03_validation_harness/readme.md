# Recording validation

This folder contains two related tools:

- A reusable validator for normalized episode bundles. The browser uses this
  path for recording-integrity checks and controlled-fault experiments.
- The original command-line checker and synthetic dataset generator. These
  produce the existing CSV, Markdown, and plot reports.

Recording integrity, task success, and permission to train are different
questions. A recording can have valid timestamps and still show a failed grasp.
The reusable validator always leaves training eligibility `undecided`.

## Try it without a robot or download

After [project setup](../readme.md), run these from the repository root:

```sh
python 03_validation_harness/make_fake_dataset.py --out local_data/validation-example
python 03_validation_harness/check_episodes.py --root local_data/validation-example --urdf local_data/validation-example/fake_robot.urdf --labels local_data/validation-example/labels.csv --units rad --out local_results/validation-example --validation-json local_results/validation-example/validation.json
```

The input is synthetic joint data with deliberately planted defects. Warnings
and failures are expected. Use a new output directory to preserve earlier runs;
the generator can overwrite its output and should never target real recordings.

Open these generated files:

- `summary.md`: a readable summary of the legacy checker results.
- `report.csv`: per-episode measurements and legacy findings.
- `episode_lengths.png`, `tracking_error.png`, `jerk_spikes.png`: plots.
- `validation.json`: structured integrity reports, coverage, and errors.

The two report paths have different scopes, so their pass/warn/fail totals need
not agree. The legacy `keep_for_training` column is not training approval.

## Code map

- [`data_checker/validation.py`](data_checker/validation.py) contains
  `validate_episode(bundle, config=None)` and
  `run_fault_suite(bundle, config=None)`. They return dictionaries without
  reading files, changing the input bundle, or importing the browser.
- [`data_checker/legacy_bridge.py`](data_checker/legacy_bridge.py) converts the
  existing checker's `Dataset` into the shared episode format. It preserves
  sample order, source rows, invalid-token evidence, and declared units.
- [`data_checker/harness.py`](data_checker/harness.py) builds the larger
  defect/control fixture set and compares expected findings with actual results.
- [`check_episodes.py`](check_episodes.py) loads datasets and writes legacy
  reports. `--validation-json` also runs the structured path through the bridge.
- [`make_fake_dataset.py`](make_fake_dataset.py) creates the synthetic example.
- [`joint_limits_example.yaml`](joint_limits_example.yaml) is an example profile,
  not an approved calibration for a real robot.

## What the reusable validator checks

Every report contains seven check entries:

- **Schema:** required fields, stream/sample shapes, channel dimensions, and
  camera declarations.
- **Finite values:** invalid state, action, and timestamp values, including
  `null` values accompanied by source quality events.
- **Timing:** repeats, backwards timestamps, index gaps, and rate-based gaps.
  Expectations use each stream's `nominal_rate_hz`, not camera FPS.
- **Media presence:** declared availability only. This function does not open or
  decode video files.
- **Joint limits, motion, tracking:** explicitly skipped in the reusable core.
  Verified physical profiles and comparable channel/clock semantics are not
  available for those checks in this release.

The default required checks are schema, finite values, and timing. A report
includes findings, coverage, and execution errors. Read those alongside
`integrity_status`; an unevaluated check is not a successful check.
Unknown stream rates disable rate-based gap judgments without disabling
timestamp-order checks.

## How controlled faults work

`run_fault_suite` validates a baseline, then makes an independent copy for each
of three changes:

1. Duplicate an adjacent timestamp.
2. Replace an action value with a wire-format null plus a NaN quality event.
3. Shorten an action vector by one channel.

A detection must match the expected finding code **and the injected sample ID**.
A pre-existing finding elsewhere does not count. Cases without a usable
timestamp pair or action sample are skipped with a reason. The returned summary
separates detections, misses, skips, and execution errors.

These experiments test checker behavior. They do not measure accuracy against
human-labeled real-world recording defects.

## Using the legacy checker on real recordings

The dataset root contains `meta/` and `data/`. Optional video probing uses a
separately installed `ffprobe`; matching frame counts alone cannot establish
camera/state synchronization.

Confirm channel names, command/measurement meanings, units, and clocks before
using physical heuristics. The legacy `CONFIG` block controls duration, limit,
jerk, idle, dropped-frame, and tracking thresholds. These are starting
heuristics, not calibrated robot diagnoses.

In particular, do not apply one angular unit to the public SO-101 dataset:
it has five degree-valued arm channels and a normalized gripper channel.
Use the pipeline and structured review path for that dataset.

The original checker is a teammate-recommended starting point. Its exact author
and reuse permission remain to be confirmed; this guide does not change that
attribution.

## Tests and related reading

```sh
python 03_validation_harness/run_tests.py
```

Tests cover empty/short/malformed streams, invalid numbers, timing, missing
media, fault detection, deterministic reports, and the legacy bridge. Some
smoke evidence checks depend on separately generated local reports and may skip
on a fresh checkout.

- [Shared episode and report interfaces](../docs/data/parallel-contract.md)
- [Code walkthrough](../docs/code-walkthrough.md)
- [Validation package internals](data_checker/readme.md)
- [Milestone goals and checks](../docs/milestones/milestone-3-validation-harness.md)
- [Earlier test notes](handoff.md)
