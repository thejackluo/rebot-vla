# Offline VLA harness foundation

Status: specified. No tested checkpoint, working model environment, or model results are available.

## Objective

Create an explicit, reproducible boundary between recorded observations/instructions and policy outputs. Test that boundary with a mock adapter before selecting or installing a real model.

This is a separate harness from [recording validation](validation-harness.md). It tests the policy interface and logging, not demonstration quality.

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

The [local arm snapshot](repository-integration.md) expects six ordered arm positions and a separate gripper interface. Its point-to-point planning API is not automatically an action-chunk or high-rate policy controller.

A future adapter must explicitly resolve action meaning, command timing, transformations, gripper conversion, and safety behavior. Do not stream arbitrary model outputs into `move_joints` or call a source snapshot “ReBot support.”

The snapshot's mock-controller simulation and its scripted planning-scene attachment are not proof of physics-based grasping or language-conditioned manipulation.

## Tests

- Missing required camera/instruction → explicit failure.
- Wrong shape, non-finite output, or out-of-range fixture action → rejection and saved reason.
- Unknown units/frame → blocked mapping.
- Mock timeout/error → bounded failure, no execution.
- Identical mock input/config → identical output record.
- No hardware import/connection and no control commands in mock/offline modes.

## Acceptance and next gate

- [ ] Mock adapter and negative cases pass with saved logs.
- [ ] Input/output schemas are named and versioned.
- [ ] Every result names its mode and configuration.
- [ ] Public-data language labels remain traceable to review.
- [ ] No model loading, simulation success, or transfer result is invented.

Next, recover Andy's repo, commit, checkpoint, launch command, environment, and known input/output example; otherwise select one documented supported benchmark. Reproducing that benchmark still does not establish ReBot compatibility.
