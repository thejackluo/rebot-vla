# Milestone 3: check recording integrity

## Goal

Produce findings that a reviewer can locate in the original samples, and test
those checks against known defects. A missing prerequisite or failed check must
not look like a successful check.

## What is in place

`validate_episode(bundle, config=None)` checks the shared episode format without
reading files or mutating its input. It returns deterministic, JSON-finite
reports with findings, coverage, errors, outcome, and undecided training
eligibility.

`run_fault_suite(bundle, config=None)` validates a baseline and three independent
perturbations. The legacy CLI is retained, with a bridge that adds structured
reports alongside CSV/Markdown/PNG output.

See the [component readme](../../03_validation_harness/readme.md) for the code map,
synthetic quickstart, and the distinction between the two reporting paths.

## Check coverage

The seven check IDs are:

- `schema`: envelopes, channel/sample structure, and vector dimensions.
- `finite`: invalid state/action/timestamp values and wire quality events.
- `timing`: original-order repeats, backwards times, frame-index gaps, and
  nominal-rate gaps.
- `media_presence`: declared availability, without filesystem probing.
- `joint_limits`, `motion`, `tracking`: skipped in the reusable core until
  verified physical/channel/clock prerequisites are available.

The default required checks are schema, finite values, and timing. Each stream
uses its own nominal rate. With an unknown rate, order checks still run but
rate-based gap expectations remain unavailable.

## How to check this milestone

```sh
python 03_validation_harness/run_tests.py
```

Tests cover healthy fixtures, empty/one/four-sample cases, malformed/ragged
streams, NaN/inf and null quality events, unknown/missing media, duplicate/backward
timestamps, mixed rates, clock resets, invalid configuration, and the legacy bridge.

Check that repeated calls give stable reports, inputs remain unchanged, and
failed check execution is reported as an error. Unknown required checks must
make coverage incomplete rather than weakening validation silently.

The visual fault suite injects:

1. A duplicate timestamp: `timing.non_monotonic`.
2. A null action value with a NaN quality event: `finite.invalid_action`.
3. A truncated action vector: `schema.invalid_shape`.

Detection requires the expected code on the injected sample. Pre-existing
findings do not count, and an unusable input produces a reasoned skip.
Counters distinguish detections, misses, skips, and execution errors.
The broader fixture harness also includes controls and tracks false alarms.

## Interpreting results

A detected synthetic defect is not a measurement of real-world detection
accuracy. Public findings need human review, and frame counts cannot prove
sensor synchronization.

The legacy physical heuristics have a different scope from the reusable core.
Their historic synthetic totals are observations, not correctness targets.
Neither `keep_for_training` nor a passing integrity report authorizes training.

Future calibrated physical checks need verified per-channel units, limits,
action semantics, and clocks. Do not repair source measurements merely to make
the checks pass.
