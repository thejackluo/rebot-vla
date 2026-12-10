# Milestone 4 handoff — mock-only VLA harness

Historical component test notes. HTTP integration was exercised later by the
review integration suite. Start with the [current guide](readme.md) and
[project progress](../docs/planning/progress.md).

Branch: `impl/m4-vla-harness` (based on `aa8d085`)
Scope: `04_vla_harness/**` only. No model SDK, Torch/Transformers, ROS/CAN,
simulator, robot connection, downloads, or execution path was added.

## Exact public signatures

```python
run_harness(
    request: dict,
    bundle: dict | None = None,
    annotations: list[dict] | None = None,
) -> dict
```

`run_harness` is in `vla_harness.service` and is re-exported from
`vla_harness`. It is pure: no filesystem, network, model, or robot access; it
does not mutate `request`, `bundle`, or `annotations`.

Supporting validators:

```python
validate_task_plan(plan: dict) -> {
    "valid": bool,
    "errors": [{"code", "message", "field_path", "step_ids"}],
    "status": str | None,
}

validate_mock_action(profile: object) -> {
    "state": "valid" | "rejected",
    "reasons": [{"code", "message"}],
}

accepted_mock_action(profile: dict) -> dict  # clean copy, only after valid
validate_request_envelope(request) -> normalized request dict
validate_context(bundle, annotations) -> (bundle, annotations)
```

## Returned run record

`run_harness` returns exactly:

```text
schema_version, run_id, episode_key, mode, instruction_ref, plan,
action_validation, mock_action, execution_allowed, blockers
```

- `mode` is always `"mock"`.
- `execution_allowed` is always `False`.
- `plan` follows `rebot.task-plan/0.1` with `request_id = run_id`,
  `plan_id = "<run_id>-plan"`, `plan_revision = 1`, and
  `producer_ref = {"kind": "deterministic_template", "revision": "template-v1"}`.
- `plan.original_prompt` preserves the request prompt exactly.
- `plan.instruction_ref` contains only semantic
  `{instruction_id, instruction_revision}` or null. The run-level
  `instruction_ref` additionally preserves annotation `record_id`/`revision`.
- `blockers` mirrors the plan blockers. Action rejection details live in
  `action_validation.reasons`.

## Instruction binding

With `instruction_ref`, the harness requires all of:

- exact annotation record ID and revision, both positive integers;
- a supported `rebot.parallel/1` annotation envelope;
- no newer revision of the same record (stale reference is rejected);
- record `kind="annotation"` and `payload.annotation_kind="instruction"`;
- `review_state="approved"` and a nonempty `reviewer`;
- exact prompt text equality with `payload.text` (no normalized comparison);
- matching `task_id`;
- matching semantic `instruction_id`/`instruction_revision`;
- matching `episode_key` against the supplied bundle;
- bundle task context (a missing `task` object blocks); when the publisher
  declares a non-null `task.task_id` it must match, while a null publisher
  `task_id` is allowed because public LeRobot tables may expose text and a
  native index without a semantic ID. The request and approved annotation still
  carry the project-assigned identity.

Binding failures produce a valid blocked run with plan status `rejected` and a
named blocker, not an exception:

```text
annotations_unavailable, episode_context_missing, instruction_not_found,
instruction_revision_stale, instruction_record_ambiguous,
unsupported_record_version, record_kind_mismatch,
invalid_instruction_record, not_instruction_annotation,
instruction_not_approved, instruction_reviewer_missing,
instruction_prompt_mismatch, instruction_task_mismatch,
instruction_semantic_mismatch, instruction_episode_mismatch,
episode_task_mismatch
```

With `instruction_ref = null`, standalone mock planning is allowed and
`instruction_ref` is null at both plan and run level. No approval claim is
emitted.

## Deterministic templates

Lookup trims outer whitespace, removes one final period, and lowercases. The
original prompt is never replaced in output evidence.

Supported exactly:

- `pick up the vial and place it in the rack`
- `put the red cube in the bowl`

Both produce symbolic objects and six steps:

```text
s1 approach -> s2 grasp -> s3 lift -> s4 transport -> s5 place_release -> s6 retreat
```

Every step has `step_id`, `skill`, `depends_on`, `arguments`,
`preconditions`, and `completion_conditions`. Recognized plans have status
`needs_grounding` and a `grounding_unavailable` blocker. They contain no
coordinates, joint targets, controller readiness, or task-success claim.

- `put it there` (after normalization) -> `needs_clarification` with questions,
  no steps.
- Any other prompt -> `unsupported`, no steps.

## Plan validation

`validate_task_plan` rejects: non-object plans, unknown schema/status, missing
required fields, duplicate step IDs, dangling dependencies, dependency cycles
(including self-cycles), unknown skills, missing skill arguments, invalid
predicate lists, dangling symbolic object references, duplicate object IDs,
`needs_grounding` without a blocker, `needs_grounding`/`ready_for_grounding`
with no steps, missing clarification questions, coordinate/joint-target
arguments, and malformed blockers. Plans are never mutated.

## Explicit fixture actions

Profile is absent or explicitly null -> `action_validation.state="skipped"`,
one explanatory reason `fixture_action_profile_absent`, `mock_action=null`.

A supplied profile must declare exactly:

```python
{
  "fixture": True,
  "representation": "joint_position",
  "names": [...],           # unique nonempty strings, ordered
  "units": [...],           # "rad" or "deg" per channel
  "bounds": [[lo, hi], ...],# finite, lo <= hi
  "values": [...],          # finite, same length, within bounds
  "gripper": {
      "kind": "gap", "unit": "m", "value": <finite>,
      "bounds": [lo, hi]    # finite, lo <= hi, value within
  }
}
```

Rejection reason codes include `profile_not_object`, `profile_not_fixture`,
`unsupported_representation`, `unknown_profile_key`, `invalid_names`,
`duplicate_channel_name`, `invalid_units`, `unsupported_unit`,
`units_length_mismatch`, `invalid_bounds`, `bounds_length_mismatch`,
`invalid_values`, `non_finite_value`, `values_length_mismatch`,
`value_out_of_bounds`, `invalid_gripper`, `unknown_gripper_key`,
`unsupported_gripper_kind`, `unsupported_gripper_unit`,
`non_finite_gripper_value`, `invalid_gripper_bounds`,
`gripper_value_out_of_bounds`.

Rejected profiles return `mock_action=null`; values are never clamped,
converted, or repaired. Valid profiles return a clean copy in `mock_action`
but still leave the plan `needs_grounding` and `execution_allowed=False`.

## CLI

```powershell
C:\miniconda3\python.exe 04_vla_harness\run.py `
  --request request.json `
  --episode episode.json `
  --annotations annotations.json `
  --out harness-runs
```

`--request` and `--out` are required; `--episode` and `--annotations` are
optional. They are required when `instruction_ref` is present. The runner adds
only `04_vla_harness` to `sys.path`.

Evidence layout:

```text
<out>/<run_id>/
  request.json        raw request bytes, preserved exactly
  episode.json        raw context bytes when supplied
  annotations.json    raw context bytes when supplied
  config.json         mode, run ID, service name, input paths, argv
  result.json         harness result on success
  errors.json         {"error": {code, message, details}} on failure
  run.log             deterministic operation/result log
```

An existing run directory is never overwritten. Exit codes: `0` successful
harness run (including valid blocked plans), `1` input/domain error recorded in
`errors.json`, `2` usage/JSON/unsafe run-ID error before a run directory is
created, `3` refused overwrite.

## Tests and actual results

Command, run from the worktree root:

```powershell
C:\miniconda3\python.exe 04_vla_harness\run_tests.py
```

Actual result on Python 3.13.5:

```text
Ran 100 tests in 1.684s
OK
summary: run=100 failures=0 errors=0 skipped=0
```

Real composed check (after Milestone 1 merge, pinned public episode): an
approved instruction annotation with the publisher's exact prompt returns
`needs_grounding`, steps `s1`–`s6`, `execution_allowed=false`, and only the
`grounding_unavailable` blocker. The publisher exposes no semantic `task_id`,
so the null-publisher-ID rule above is exercised by that run.

Tests cover approved/stale/unreviewed/rejected/narration/wrong-task/mismatched
bindings, malformed/missing annotation envelope fields and episode task context,
standalone planning, both templates, ambiguity, unsupported prompts, plan graph
defects, all fixture action rejection classes, determinism, input immutability,
strict-JSON-finite output, CLI provenance, context requirements, domain error
preservation, and overwrite refusal. No test imports a sibling milestone,
model package, simulator, or robot control.

## Not tested / not implemented

- Real checkpoint inference, learned parsing, model timing, simulation,
  inverse kinematics, controller mapping, hardware, and execution.
- Integration with the Milestone 2 HTTP composition, and the full visual demo,
  remain pending Milestone 2's composed stage (the Milestone 1 binding and
  Milestone 3 validation were exercised directly with plain dictionaries).
- Expert-action export enforcement beyond leaving every run `mode="mock"`,
  `execution_allowed=False`, and mock actions explicitly `fixture=true`.
- Deep validation of unrelated malformed entries in a large annotations list;
  only records matching the requested `record_id` are interpreted.
- Cross-platform filesystem behavior beyond ASCII-safe run IDs and a minimal
  Windows reserved-name check.

## Unresolved contract questions

1. The frozen contract does not say whether `action_validation.reasons` should
   be empty for `state="skipped"`. This implementation emits one explanatory
   `fixture_action_profile_absent` reason rather than an empty list.
2. The contract says the fixture profile has exact keys but does not state
   whether unknown keys should be ignored or rejected. This implementation
   rejects them with `unknown_profile_key`/`unknown_gripper_key` so they cannot
   leak into output evidence.
3. The contract does not specify whether a binding-rejected run should retain
   the template decomposition. This implementation retains the six symbolic
   steps but sets plan status `rejected` and never exposes an action unless an
   explicit profile was independently valid.
4. The relationship between top-level `blockers` and action rejection is not
   specified. This implementation mirrors plan blockers at run level and keeps
   action rejection exclusively in `action_validation`.
5. This implementation uses `rebot.parallel/1` for the run `schema_version`
   and `rebot.task-plan/0.1` for the plan; the frozen contract names the
   plan but does not explicitly restate the run-level value.
6. No `ready_for_grounding` plan is emitted because no grounding adapter
   exists in this slice; the status remains recognized by plan validation.
