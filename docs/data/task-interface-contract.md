# Natural-language task interface contract

`rebot.task-plan/0.1` describes symbolic task plans and the proposed later
grounding/control stages. The mock harness implements deterministic templates
and plan validation. Learned parsing, grounding, and task execution remain
future work; not every later-stage record below is implemented.

## Boundary and ownership

The language component outputs **task intent and structured steps**, not authoritative robot positions. A grounding/planning adapter resolves scene references and a control adapter computes/validates executable targets. The [VLA harness](../components/vla-harness.md) owns the interface experiments; coordinate implementation with Nishant's planning and Janhavi's policy work.

Pipeline: prompt → TaskPlan → GroundedPlan → validated controller action → ExecutionEvent. Any stage may block; no earlier-stage output authorizes hardware motion.

## Shared identifiers

- `task_id`: stable project task identity shared with demonstrations and evaluation.
- `instruction_id` plus `instruction_revision`: a specific approved wording and its revision. Preserve original prompt separately.
- `plan_id` plus `plan_revision`: a particular decomposition, not a synonym for task.
- `step_id`: unique within a plan revision; annotations may link to a step only when that mapping is reviewed.
- `episode_id`: scoped by dataset ID and immutable source revision.
- `annotation_id` plus revision: a reviewed instruction/action segment.
- `run_id`: one mock, inference, or later execution attempt.

Native LeRobot `task_index` is dataset-local; it is not this project's universal `task_id`. Use the [dataset task binding](lerobot-interface-contract.md) rather than equating integers across exports.

## TaskRequest input

Required:

- `schema_version`: supported contract identifier.
- `request_id`, `task_id`, and original `prompt` string.
- `instruction_ref`: ID/revision if the prompt comes from a reviewed label; otherwise null.
- `context_refs`: available scene/episode/run references and source revisions; may be empty.
- `capability_profile_ref`: supported skills and policy/controller representations, or null.
- `requested_mode`: `mock`, `offline_model`, or future `simulation`; no hardware mode in the first implementation.

Optional constraints must retain source and units. Do not turn an absent scene, unknown capability, or quoted narration into a verified instruction. Request clarification if prompt intent is ambiguous.

## TaskPlan output

Required top-level fields:

- `schema_version`, `request_id`, `task_id`, `plan_id`, `plan_revision`.
- `original_prompt`, `instruction_ref`, `producer_ref` (parser/model and configuration revision).
- `status`: `needs_clarification`, `needs_grounding`, `ready_for_grounding`, `unsupported`, or `rejected`.
- `clarification_questions`: strings; nonempty when clarification is needed.
- `objects`: symbolic object IDs and text descriptions; evidence references optional until grounded.
- `steps`: ordered records with explicit dependencies.
- `constraints`: structured constraints with sources, or an empty list.
- `completion_conditions`: named predicates for the task, not model assertions that it succeeded.
- `blockers`: reason code and explanation; include missing grounding/capability information.

Each step requires `step_id`, `skill`, `depends_on`, `arguments`, `preconditions`, and `completion_conditions`. Vocabulary/profile versions define valid skills/predicates and required arguments. Unknown skills fail closed. Dependencies must reference existing steps and form an acyclic graph.

Object references such as `cube_red` are symbolic until grounded. Step intent such as `grasp` is not proof of an observed grasp and is not a motor action label.

### Illustrative output, not model inference

```json
{
  "schema_version": "rebot.task-plan/0.1",
  "request_id": "request-example-1",
  "task_id": "task-red-cube-to-bowl",
  "plan_id": "plan-example-1",
  "plan_revision": 1,
  "original_prompt": "Put the red cube in the bowl.",
  "instruction_ref": {"instruction_id": "instruction-example-1", "instruction_revision": 1},
  "producer_ref": {"kind": "manual_fixture", "revision": "fixture-v1"},
  "status": "needs_grounding",
  "clarification_questions": [],
  "objects": [
    {"object_id": "cube_red", "description": "red cube"},
    {"object_id": "bowl_target", "description": "bowl"}
  ],
  "steps": [
    {"step_id": "s1", "skill": "approach", "depends_on": [], "arguments": {"object_ref": "cube_red"}, "preconditions": ["object_grounded"], "completion_conditions": ["approach_reached"]},
    {"step_id": "s2", "skill": "grasp", "depends_on": ["s1"], "arguments": {"object_ref": "cube_red"}, "preconditions": ["approach_reached"], "completion_conditions": ["object_held"]},
    {"step_id": "s3", "skill": "lift", "depends_on": ["s2"], "arguments": {"object_ref": "cube_red"}, "preconditions": ["object_held"], "completion_conditions": ["clearance_reached"]},
    {"step_id": "s4", "skill": "transport", "depends_on": ["s3"], "arguments": {"object_ref": "cube_red", "target_ref": "bowl_target"}, "preconditions": ["object_held", "target_grounded"], "completion_conditions": ["placement_region_reached"]},
    {"step_id": "s5", "skill": "place_release", "depends_on": ["s4"], "arguments": {"object_ref": "cube_red", "target_ref": "bowl_target"}, "preconditions": ["placement_region_reached"], "completion_conditions": ["object_in_target", "gripper_released"]},
    {"step_id": "s6", "skill": "retreat", "depends_on": ["s5"], "arguments": {"from_ref": "bowl_target"}, "preconditions": ["gripper_released"], "completion_conditions": ["retreat_reached"]}
  ],
  "constraints": [],
  "completion_conditions": ["object_in_target", "gripper_released"],
  "blockers": [{"code": "grounding_unavailable", "message": "No observed poses, verified skill profile, or controller mapping supplied."}]
}
```

This fixture illustrates structure only; skill parameters and predicate evaluators still require an agreed profile. It must not pass a grounding/execution gate.

## GroundedPlan handoff

Preserve the TaskPlan reference and bind each needed object/target to:

- Observation evidence and scene revision/time.
- Pose/region representation, frame, units, transform/calibration references.
- Grounding state `resolved`, `ambiguous`, `missing`, or `stale`, with uncertainty.
- Required skill parameters and their verified source.
- Selected skill/policy/controller profile and mapping revision.

Grounding status is `ready` only after every required binding and capability is established. Resolving a textual object name is not enough to establish a calibrated position. Reject guessed coordinates, unsupported frames, stale observations, and silent conversion from relative to absolute actions.

## ControllerAction handoff

Only a verified planning/control adapter produces this record. It includes:

- Contract/version, command ID, plan/step/run references, and controller/profile revision.
- Action representation and validated payload (for example, joint trajectory versus Cartesian target).
- For joint trajectories: names/order, per-channel units, timed waypoints, and required velocity/acceleration semantics.
- Separate gripper representation and conversion metadata.
- State/scene/calibration references, expiration/freshness policy, and validation outcome.
- Execution mode and explicit rejection/stop reasons.

Use actual ordered robot conventions; do not derive a six-joint command by padding a five-channel recording. A fixture output is always `mock` and has no execution authority. A validation decision is not a certified safety guarantee.

## ExecutionEvent output

A future executor returns `run_id`, plan/step/command references, state (`not_started`, `running`, `succeeded`, `failed`, `blocked`, `cancelled`, or `unknown`), timestamps/clock, observation evidence, completion-predicate results, and linked error records.

Distinguish command acceptance, controller arrival, and task success. The next dependent step requires its verified completion conditions. A spoken “done” or successful API return does not alone establish that the cube reached the bowl.

## Connect demonstrations and labels

An annotation may reference `task_id`, instruction revision, and an optional reviewed plan/step reference. Record whether the annotation describes intent or observed behavior. A historical demonstration need not fit the current plan; leave step binding null rather than force it.

The exporter joins these references to dataset episode/frame times via the [LeRobot contract](lerobot-interface-contract.md). Preserve attempted actions, failures, and recovery independently. Do not export parser-generated joint targets as expert demonstrations.

## Rejection and compatibility

Consumers must explicitly support contract and capability versions. Reject unknown required fields/skills, malformed IDs, dangling dependencies, cycles, conflicting constraints, missing units/frames, and ungrounded execution requests. Unknown optional context may remain null, with capabilities appropriately blocked.

Return a structured error (`code`, `message`, `field_path`, `related_ids`, `retryable`) rather than invent a fallback action. Log rejected plans and the original prompt.

## Acceptance checklist

- [ ] One task request produces a versioned structured fixture plan.
- [ ] Ambiguous/unsupported requests block with an explanation.
- [ ] Missing scene grounding cannot yield executable joint commands.
- [ ] Dependency and profile checks reject incomplete/cyclic plans.
- [ ] Instruction/annotation edits invalidate stale approved bindings.
- [ ] Step execution and task outcome remain separately observable.
- [ ] End-to-end IDs resolve from an annotation to task/plan and source episode.
- [ ] Mock-generated targets cannot enter expert-action exports.
