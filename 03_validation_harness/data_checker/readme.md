# Inside recording validation

The [component guide](../readme.md) covers commands and report interpretation.
This package keeps recording-integrity math separate from file loading and UI.

## `validation.py`: one bundle, one report

[`validate_episode`](validation.py) accepts the shared episode dictionary and
optional configuration. It never rewrites measurements or opens source files.
Its implementation follows this order:

1. `_normalize_config` determines required checks, gap factor, and run identity.
2. `_stream_views` exposes stream/sample data for the checks.
3. `_quality_index` relates wire nulls to original invalid-token evidence.
4. Schema, finite-value, timing, and media-declaration checks return entries.
   The three physical check IDs return explicit prerequisite skips.
5. Exceptions become check errors; aggregate status and coverage are calculated.
6. `_scrub_nonfinite` keeps the result serializable without invalid JSON numbers.

Small numeric/canonicalization helpers at the top handle malformed direct-call
inputs, huge numbers, and stable hashing. Their purpose is to retain diagnostic
evidence without letting a broken measurement crash every other check.

Read `checks`, `coverage`, and `errors` together. `integrity_status` is a summary;
it does not mean the task succeeded or the episode may be used for training.

## Controlled faults in the same module

`run_fault_suite` validates an untouched baseline, chooses usable injection
sites, and validates a deep copy for each perturbation.

The `_plan_*` helpers select sites that are not already explained by the same
baseline finding. `_fault_case_result` matches the expected finding code and
injected sample ID. Missing prerequisites produce skipped cases; exceptions
produce errors, not detections.

The public fault suite and the larger fixture audit below are related but
different. The suite tests three copy-based changes against the selected
episode; it is the operation exposed in the browser.

## `harness.py`: fixture and control audit

[`make_default_cases`](harness.py) constructs a broader collection of defect
and control bundles. `evaluate_cases` invokes the validator on copies and
separates eligible defects, detections, misses, execution errors, and control
false alarms. `write_harness_report` serializes those results.

Keep unexpected findings in the report. A control false alarm and a detected
injected defect have different denominators and should not be combined into a
single accuracy percentage.

## `legacy_bridge.py`: keep the original CLI usable

[`bundle_from_legacy_dataset`](legacy_bridge.py) translates the existing
`Dataset` object into a normalized bundle. It checks selectors, preserves
source-row ordering, creates stream samples, and attaches quality events to
invalid cells. Unknown values stay unknown.

[`check_episodes.py`](../check_episodes.py) owns loading and legacy physical/task
heuristics. Its `--validation-json` path calls the bridge and reusable validator
alongside existing CSV/Markdown/plot output. Do not move filesystem access into
the pure validator to make this integration easier.

[`make_fake_dataset.py`](../make_fake_dataset.py) generates planted-defect data
for local experiments. It is synthetic signal generation, not a physics model
or evidence of a real robot failure.

## Package entry point and tests

[`__init__.py`](__init__.py) re-exports `validate_episode`, `run_fault_suite`,
and report schema versions.

Tests are grouped by validation behavior, malformed input, legacy bridging,
per-stream timing, and controlled faults under [`tests/`](../tests/).
See the [development guide](../../docs/development.md) for the command and skip
rules. New checks need both a defect case and appropriate controls.
