# Mock task-planning harness

This component turns two supported instructions into deterministic symbolic
plans. It exercises instruction binding, plan validation, and optional fixture
actions without a model, GPU, simulator, or robot.

Every result is marked `mode: "mock"` and `execution_allowed: false`.
A successful run does not mean a task was executed or that the plan is grounded
in the scene.

## Run it

From the repository root, after [project setup](../readme.md):

```sh
python 04_vla_harness/run.py --request request.json --episode episode.json --annotations annotations.json --out local_results/harness-runs
```

The input files are JSON. The root
[offline walkthrough](../readme.md#4-try-the-pipeline-and-mock-planner-without-downloading-footage)
shows how to create them from the shared fixture.

`--request` and `--out` are required. Episode and annotation context are required
when the request refers to an approved instruction. The CLI writes a directory
named after the run ID and refuses to overwrite an existing one.

## Supported prompts

- `pick up the vial and place it in the rack`
- `put the red cube in the bowl`

Lookup ignores case, surrounding whitespace, and one trailing period. The
original prompt is retained in the result. Both templates produce:

```text
approach -> grasp -> lift -> transport -> place_release -> retreat
```

The steps identify symbolic objects, dependencies, and conditions, not measured
poses or joint targets. A recognized prompt returns `needs_grounding`.
`put it there` returns `needs_clarification`; other prompts are `unsupported`.
This is template matching, not general language understanding.

## Code map and request flow

1. [`run.py`](run.py) reads input files and writes request/result/error evidence.
2. [`service.py`](vla_harness/service.py) exposes
   `run_harness(request, bundle=None, annotations=None)`. The function itself has
   no filesystem or network access and does not mutate its inputs.
3. [`validation.py`](vla_harness/validation.py) checks request/context structure
   and validates the resulting plan graph.
4. [`task_plans.py`](vla_harness/task_plans.py) matches prompts and builds the
   deterministic six-step plans.
5. [`mock_policy.py`](vla_harness/mock_policy.py) validates explicitly supplied
   fixture actions. It is not a robot policy.

`run_harness` first validates the request, then resolves any instruction binding.
It selects a plan status, builds the template, validates the plan, and checks
the optional fixture action profile before returning the run record.

## Why instruction binding is strict

A referenced instruction must match the exact saved annotation record and
revision, semantic instruction ID/revision, task, episode, and prompt text.
It must be an approved instruction with a named reviewer. A newer available
record revision makes an old reference stale.

Template lookup can normalize text; approval binding cannot. Otherwise a plan
could appear to use reviewed wording when the actual prompt was different.
A binding failure returns a rejected plan with an explanatory blocker.

Standalone mock requests may omit `instruction_ref`, but then the result makes
no claim that a human approved its prompt.

## Fixture actions and saved evidence

Without `fixture_action_profile`, `mock_action` is null and action validation is
skipped. An explicit profile must declare ordered channels, units, finite bounds
and values, a separate gripper convention, and `fixture: true`.
Invalid values are rejected rather than clamped or repaired. Even a valid
fixture action cannot enable execution or become an expert training target.

The CLI preserves input files alongside `config.json`, `result.json` or
`errors.json`, and `run.log`. Exit 0 includes valid blocked plans; inspect the
plan status and blockers, not just the process exit code.

## Tests and limits

```sh
python 04_vla_harness/run_tests.py
```

Tests cover instruction revisions, both templates, ambiguous prompts, invalid
plan graphs, fixture actions, deterministic output, input preservation, and CLI
overwrite protection. No hardware or model connection is made.

Real-model inference, learned parsing, scene grounding, inverse kinematics, and
controller execution are future work, not hidden fallback paths.

- [Shared service and JSON interfaces](../docs/data/parallel-contract.md)
- [Task-plan semantics](../docs/data/task-interface-contract.md)
- [Code walkthrough](../docs/code-walkthrough.md)
- [Package internals](vla_harness/readme.md) and [VLA roadmap](../docs/planning/vla-roadmap.md)
- [Milestone goals and checks](../docs/milestones/milestone-4-vla-harness.md)
- [Earlier test notes](handoff.md)
