# Milestone 4: test instructions with a mock planner

## Goal

Check that a reviewed instruction can be traced to the exact saved label and
represented as a structured task plan. Keep symbolic planning separate from
scene grounding, controller mapping, and execution.

## What is in place

`run_harness(request, bundle=None, annotations=None)` validates a request,
checks any approved instruction reference, creates a deterministic template
plan, and validates an optional explicit fixture action profile.

The pure service has no filesystem, network, model, simulator, or robot access.
The CLI stores input/output evidence in a run-specific directory.
Every result remains `mode: "mock"` and `execution_allowed: false`.

The [component readme](../../04_vla_harness/readme.md) includes the command,
code map, binding rules, and supported prompts.

## Supported behavior

Two templates are recognized:

- Pick up the vial and place it in the rack.
- Put the red cube in the bowl.

They produce symbolic approach, grasp, lift, transport, place/release, and
retreat steps. The result is `needs_grounding`, with no invented coordinates.
“Put it there” asks for clarification; other prompts are unsupported.

An instruction reference must resolve the exact approved record/revision,
semantic instruction ID/revision, task, episode, and prompt wording. Edited,
stale, rejected, narration, or wrong-task records cannot substitute for approval.
Standalone mock requests are allowed but carry no reviewed-instruction claim.

Without an explicit fixture action profile, no mock action is produced.
Supplied profiles must declare fixture status, ordered channels, units, finite
bounds/values, and a separate gripper convention. Invalid profiles are rejected,
not clamped. Valid fixture values still do not enable execution.

## How to check this milestone

```sh
python 04_vla_harness/run_tests.py
```

Tests cover approved and invalid bindings, both templates, ambiguous/unsupported
prompts, duplicate/dangling/cyclic plan steps, unknown skills, fixture action
rejection, deterministic output, unchanged inputs, and refusal to overwrite
existing CLI evidence.

In the composed workbench, save and approve the supported public instruction,
submit that exact revision, and inspect the returned plan, binding, and
grounding blocker. The UI must display the actual service result rather than a
substitute plan.

## Outside this milestone

There is no learned language parser, checkpoint inference, inverse kinematics,
physics rollout, expert-action export, or hardware deployment. An approved
instruction does not supply object poses, calibration, executable targets,
or a safe trajectory.

Future model and control work needs a separately verified interface and
evaluation. Mock outputs must remain distinguishable from expert demonstrations.
