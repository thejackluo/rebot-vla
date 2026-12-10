# Milestone 4 — Natural-language task and mock VLA harness

## Parallel assignment: read this first

Implement this milestone only. Required reading: this file, the [frozen boundary](../data/parallel-contract.md), [shared fixture](../data/parallel-v1.fixture.json), and [task-output semantics](../data/task-interface-contract.md).

Edit only `04_vla_harness/**`. No sibling/shared/root/private edits, model downloads, or other agents. Begin immediately against fixture bundle/annotation dictionaries, without UI, GPU, collector, or source adapter.

This is one of exactly four parallel deliverables. Future real-model/execution requirements below are rationale, not this assignment.

## Files and exact interface

Implement `vla_harness.service.run_harness(request, bundle=None, annotations=None)`. Standard library only. All runs are mode mock and execution_allowed=false.

```text
04_vla_harness/
  vla_harness/
    __init__.py
    service.py
    task_plans.py
    mock_policy.py
    validation.py
  run.py
  run_tests.py
  tests/test_*.py
  handoff.md
```

No model SDK, Torch/Transformers, ROS/CAN, simulator, or hidden execution fallback.

### Instruction binding and template plans

If instruction_ref exists, require exact approved instruction record/revision, semantic instruction ID/revision, matching task/episode and exact prompt. Stale, rejected, edited, narration, or wrong-task records cannot masquerade as approved instructions.

With no reference, standalone mock planning is allowed but has no demonstration-approval claim. Preserve original prompt separately from normalized lookup.

Recognize only these declared deterministic templates, case-insensitive, trimming outer whitespace and one final period:

- `pick up the vial and place it in the rack`
- `put the red cube in the bowl`

Produce task-specific symbolic objects and stable s1–s6 approach/grasp/lift/transport/place_release/retreat steps with dependencies/preconditions/completion conditions using rebot.task-plan/0.1.

This is not general NLP/LLM inference. `put it there` gives needs_clarification; other unknown prompts give unsupported. Recognized plans give needs_grounding and blockers; never coordinates/controller readiness/task success.

Expose plan validation for tests of duplicate/dangling/cyclic steps, unknown skills, missing arguments, and absent grounding.

### Explicit mock actions

Absent fixture_action_profile → null mock_action and skipped action_validation; no invented zero vectors.

Explicit profile requires fixture=true, ordered names/units, per-channel bounds/values, and separate gripper convention/value. Validate only declared fixture values; reject non-finite/out-of-range/shape/unit errors without clamping/mapping to ReBot.

Valid fixture actions still cannot clear grounding, enable execution, or enter expert training targets.

### CLI and logs

`run.py --request <json> --episode <json> --annotations <json> --out <dir>` adds its own numbered root to sys.path. Optional context files are required when bindings need them.

Store request/output/config/errors in run-specific directories without overwriting evidence. Pure service returns records; it does not create another annotation store. Mock timing must not be called real-model inference latency.

## Independent acceptance and handoff

Run `python 04_vla_harness/run_tests.py`.

Assert shared approved binding produces stable s1–s6/needs_grounding/null action/false execution; bad/stale/unreviewed/non-instruction/mismatched references rejected; standalone planning has no approval claim; ambiguous/unsupported tasks blocked; malformed dependency graphs/skills fail; explicit valid/invalid fixture actions handled without correction; input unchanged; finite deterministic output; CLI preserves errors/provenance and refuses overwrite.

No downloads or robot imports/connections in tests. Deliver `04_vla_harness/handoff.md`: exact signatures, supported/rejected templates, tests/skips, CLI examples, and limitations. Do not expand into training, IK, or hardware.

## Mandatory visual-demo connection

Milestone 2 submits the real public instruction, “Pick up the vial and place it in the rack”, after saving/approving it in the pipeline. Return the actual structured plan bound to that exact annotation revision; the UI must not hardcode a substitute plan.

The visible result shows subgoals, source binding, template/mock provenance, needs_grounding, and execution_allowed=false. Simulation input may use the same reviewed binding, but does not authorize execution or prove a checkpoint exists.

Report boundary defects through the integrator. Do not bypass approval or build another UI to make the demo appear complete.

## Original component requirements and rationale

Status: component folder/specification created. No checkpoint, language parser, model adapter, or execution environment is implemented here.

Historical story mapping: R14; real-model R16 is deferred. Implement immediately against shared fixture dictionaries, not after UI/export completion.

## Responsibility

Consolidate offline policy-interface testing and future natural-language task decomposition in one component. Keep language interpretation, grounded planning, and robot action mapping as separate stages inside it.

Coordinate policy requirements with Janhavi and task-planning/control interfaces with Nishant and the arm owners. This is not a replacement ROS controller or an independent duplicate training stack.

## Contract sources

- [Task request/plan/grounding/controller contract](../data/task-interface-contract.md)
- [Policy-run and shared record contract](../data/data-contract.md)
- [Dataset/language binding](../data/lerobot-interface-contract.md)
- [Harness design](../components/vla-harness.md)
- [Pipeline assignment](milestone-1-data-pipeline.md)

## Inputs

- Original prompt or approved instruction reference/revision.
- Explicit mock/offline mode and capability profile.
- Available source episode/observations with immutable references.
- Optional reviewed task/step bindings and scene/calibration context.
- Future model/adapter identity only after it is actually selected and reproduced.

Annotation approval does not establish scene grounding, executable joint targets, or compatible action supervision.

## General architecture

1. **Input builder:** resolve instruction/observation references and required context.
2. **Task-plan path:** represent intent, object references, skill dependencies, and completion conditions.
3. **Grounding gate:** resolve observations/frames/capabilities or return explicit blockers.
4. **Policy path:** deterministic mock first; verified real adapter later.
5. **Action validator:** enforce declared representation, units, dimensions, timing, and bounds.
6. **Run writer:** save inputs/outputs, mode, decisions/errors, and measured timing.
7. **Future execution adapter:** simulation/control mapping only after separate readiness gates.

Some later policies may predict actions directly instead of explicit subgoals. Declare which path runs; do not claim decomposition from an action tensor alone.

## First implementation slice

Accept a structured task-plan fixture and validate its IDs, supported skills, dependencies, and required context. Demonstrate rejection when grounding is absent.

Separately, pass a normalized observation/instruction to a deterministic mock adapter and validate/log its output. Mock-generated plans/actions are test artifacts, never expert demonstrations or model performance.

No hardware mode or robot-control import belongs in this first slice.

## Future prompt-to-joint-target path

Prompt → task steps → scene-grounded targets → verified skill/policy/controller mapping → timed joint targets plus separate gripper command → feedback/completion checks.

Text alone cannot determine valid joints. Missing object poses, ambiguous references, unavailable calibration, stale state, unsupported skills, or unknown action conventions block the mapping. A joint target is also not a complete safe trajectory.

Use current robot/controller conventions. The team's five mock follower channels must not be padded into the arm's six-joint profile. Generated coordinates must not be called measurements.

## Labels, errors, and later training

Preserve task/instruction/episode/annotation/plan/step/run identifiers. Use the pipeline's export records, not a second annotation store.

Classify environment, interface, recording, and observed task failures separately. A checkpoint-load error does not justify collecting more demonstrations; a reviewed grasp failure does not by itself prove fine-tuning is necessary.

A later targeted collection proposal needs a working baseline/interface, categorized failures, compatible real action targets, and independent evaluation. Do not train on mock outputs, narration treated as commands, or inferred hidden robot actions.

## Acceptance tests

- [ ] Structured fixture plan validates its declared contract/capability revision.
- [ ] Cycles, dangling steps, unknown skills, and malformed references are rejected.
- [ ] Ambiguous prompts or missing grounding produce a blocker, not guessed motion.
- [ ] Mock output is deterministic and visibly labeled.
- [ ] Missing inputs, invalid shapes/non-finite values, unknown units, and out-of-range fixture actions are rejected/logged.
- [ ] Mock and future real-model timing/results cannot be mixed.
- [ ] An approved instruction revision resolves back to its episode/annotation.
- [ ] No test imports/connects robot control or issues motion commands.
- [ ] Generated plan/action fixtures cannot enter expert-action exports.

## Deferred

Real checkpoint inference, learned task parsing, physics-based rollouts, native robot-data training, and hardware deployment. Each needs a separate evidence-backed readiness gate rather than a placeholder implementation.
