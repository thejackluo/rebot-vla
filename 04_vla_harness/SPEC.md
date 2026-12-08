# VLA and natural-language harness: component specification

Status: component folder/specification created. No checkpoint, language parser, model adapter, or execution environment is implemented here.

Implementation backlog: [R14 and conditional R16](../docs/planning/roadmap.md), after the review/export path. Do not block a useful dataset tool on model or robot availability.

## Responsibility

Consolidate offline policy-interface testing and future natural-language task decomposition in one component. Keep language interpretation, grounded planning, and robot action mapping as separate stages inside it.

Coordinate policy requirements with Janhavi and task-planning/control interfaces with Nishant and the arm owners. This is not a replacement ROS controller or an independent duplicate training stack.

## Contract sources

- [Task request/plan/grounding/controller contract](../docs/data/task-interface-contract.md)
- [Policy-run and shared record contract](../docs/data/data-contract.md)
- [Dataset/language binding](../docs/data/lerobot-interface-contract.md)
- [Harness design](../docs/components/vla-harness.md)
- [Pipeline export](../01_data_pipeline/SPEC.md)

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
