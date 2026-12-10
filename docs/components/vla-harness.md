# Offline VLA harness foundation

Design notes for the implemented mock harness and possible future policy work.
There is no tested checkpoint, real-model environment, or model result.

Implementation: [mock task harness](../../04_vla_harness/readme.md), including future decomposition work rather than a separate language-control application.

## Objective

Create an explicit, reproducible boundary between recorded observations/instructions and policy outputs. Test that boundary with a mock adapter before selecting or installing a real model.

This is a separate harness from [recording validation](validation-harness.md). It tests the policy interface and logging, not demonstration quality.

## General architecture

- **Input builder:** resolves immutable observation, instruction, and annotation references.
- **Task-plan stage:** optional hierarchical prompt decomposition using the root task-output contract.
- **Grounding/capability gate:** establishes what the scene/controller actually supports; missing context blocks execution.
- **Policy adapter:** mock first; real checkpoint only after environment reproduction.
- **Output validator:** checks explicit action representation, shape, finite values, units, and declared bounds.
- **Run/evidence writer:** stores mode, inputs/outputs, rejection reasons, and timing.
- **Future execution adapter:** separately gated simulation/control mapping; absent in the initial offline path.

The task-plan and low-level policy paths are distinct. Neither labels nor generated plans are fed directly to hardware. Reuse the error/annotation/export records instead of creating a competing set of dataset IDs.

## First version: no robot execution

1. Load an approved episode/frame reference.
2. Assemble available images, measured state, timing, and reviewed instruction according to a declared input schema.
3. Validate required inputs and freshness relative to the selected observation context.
4. Call a deterministic mock adapter.
5. Validate output shape, finite values, action meaning, units, and configured bounds.
6. Save raw inputs/references, raw outputs, validation decisions, timing, and errors.

Do not import the hardware control package or send actions from this path. “Mock adapter passed” must never be reported as VLA inference or task success.

## Adapter declaration

A future real adapter must declare:

- Repo/commit, checkpoint/revision, license, and tested environment.
- Camera order, preprocessing, observation history, and required state.
- Instruction format and approved annotation source.
- Action type: joint target, Cartesian target/delta, velocity, or another explicit representation.
- Ordered channels, units, normalization, frame, gripper convention, action horizon, and timing.
- Bounds and rejection rules, with their source.

If any required convention is unknown, fail with a precise blocker. Do not silently substitute zeros, clamp model outputs into an apparently valid result, or interpret a seven-element action as six joints plus gripper without evidence.

## Modes and metrics

- **Mock contract test:** deterministic output; tests plumbing/rejection/logging only.
- **Offline model inference:** runs a verified checkpoint on recorded observations; reports output validity and timing, not closed-loop success.
- **Closed-loop simulation:** deferred until model, controller mapping, reset protocol, cameras, and success predicate are verified.
- **Physical rollout:** separately approved future milestone, not enabled by this harness.

For real inference, separate model load/preprocessing/inference timing and identify the timed boundary, device, warm-up, and sample count. Median/p95 require actual measured runs. Offline action errors are meaningful only when target semantics match and are not a substitute for task evaluation.

## ReBot interface findings

The [local arm snapshot](../data/repository-integration.md) expects six ordered arm positions and a separate gripper interface. Its point-to-point planning API is not automatically an action-chunk or high-rate policy controller.

A future adapter must explicitly resolve action meaning, command timing, transformations, gripper conversion, and safety behavior. Do not stream arbitrary model outputs into `move_joints` or call a source snapshot “ReBot support.”

The snapshot's mock-controller simulation and its scripted planning-scene attachment are not proof of physics-based grasping or language-conditioned manipulation.

## Future natural-language decomposition

Jack's eventual goal is to break a natural-language prompt into parts that can lead to joint targets. Keep this as a stage of this harness, coordinated with planning/control owners, not as a second independent robot controller.

Proposed stages:

1. **Interpret:** preserve the original prompt and identify requested task, objects, destination, and constraints.
2. **Decompose:** represent subgoals/skills and dependencies; reject unsupported skills and request clarification for ambiguity.
3. **Ground:** resolve object/target references from observations in a known scene/frame. Never invent coordinates for unseen or ambiguous objects.
4. **Plan/map:** select a compatible skill/policy, then map its verified action representation through the controller or kinematic planner as appropriate.
5. **Validate:** enforce model/controller conventions, limits, freshness, feasibility, and team-approved stop conditions.
6. **Execute and observe:** future simulation first; use feedback/completion conditions before advancing, and log stops or replanning. Hardware remains separately gated.

For “put the red cube in the bowl,” an illustrative decomposition is locate → approach → grasp → lift → transport → place/release → retreat. This is a proposed skill plan, not measured robot action data, a loaded VLA policy, or a guarantee the task is reachable.

Joint targets depend on pose grounding, calibration, inverse kinematics or another verified action mapping, the current robot state, and timing. The same prompt can admit many joint trajectories. A target vector alone does not define a safe executable trajectory.

Keep semantic plan output and low-level action output separate. If a future policy produces low-level actions directly, declare that alternative path rather than falsely claiming it implements explicit decomposition.

### First safe milestone

Define the [task-output contract](../data/task-interface-contract.md) and test illustrative fixtures for step dependencies, missing grounding, ambiguous objects, and unsupported skills. Connect reviewed labels through the [dataset handoff](../data/lerobot-interface-contract.md). No actual parser, planner, checkpoint, or hardware adapter is implemented by this document.

Mock coordinates/joints must be marked fixture data and must not enter training exports as expert actions. Closed-loop simulation and a verified controller mapping are prerequisites before demonstrating prompt-to-motion.

## Error extraction and future fine-tuning

Use the [error-analysis records](error-analysis.md) to store invalid inputs/outputs, loading failures, timeouts, and later reviewed task failures. A model-load error is an environment problem; an invalid action is an interface problem; a missed grasp requires task evidence from an actual trial. Do not collapse them into a single policy-failure rate.

When real trials exist, link run/checkpoint/configuration, instruction revision, seed/initial state, observations, outputs, and reviewer evidence to each event. Aggregate reviewed error categories with explicit eligible-attempt denominators, not raw counts of flags.

The handoff is a categorized failure set and a proposed targeted collection/evaluation plan, not automatic fine-tuning. Follow [training export](training-export.md): approved language annotations need compatible action targets and held-out splits before supervised policy training is plausible.

Video-only annotations and mock-adapter outputs are not substitute expert robot actions. Do not train on mock outputs or relabel a failure description as a desired action.

## Tests and acceptance cases

- Missing required camera/instruction → explicit failure.
- Wrong shape, non-finite output, or out-of-range fixture action → rejection and saved reason.
- Unknown units/frame → blocked mapping.
- Mock timeout/error → bounded failure, no execution.
- Identical mock input/config → identical output record.
- No hardware import/connection and no control commands in mock/offline modes.
- Missing grounding, unsupported task, or ambiguous prompt → blocked plan/clarification, not guessed joint commands.
- Dependency completion is required before a future execution step advances.

## Acceptance and next gate

- [ ] Mock adapter and negative cases pass with saved logs.
- [ ] Input/output schemas are named and versioned.
- [ ] Every result names its mode and configuration.
- [ ] Public-data language labels remain traceable to review.
- [ ] No model loading, simulation success, or transfer result is invented.

Next, recover Andy's repo, commit, checkpoint, launch command, environment, and known input/output example; otherwise select one documented supported benchmark. Reproducing that benchmark still does not establish ReBot compatibility.
