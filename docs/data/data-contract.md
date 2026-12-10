# Shared data contract

Status: proposed application contract, version `0.2`. Not an implemented schema, an official dataset specification, or an agreed lab recorder format. This revision extends `0.1` with action segments, error events, purpose-specific exports, and future task-plan records; consumers must explicitly declare supported revisions.

For implemented first-release fields, use the exact [rebot.parallel/1 boundary](parallel-contract.md) and [fixture](parallel-v1.fixture.json). This document supplies conceptual semantics; it is not a second set of field names or a requirement to implement all future records.

## Boundary

The first adapter supports one selected public dataset revision after schema inspection. Preserve that dataset's native files. Normalize references and channel descriptions into an internal episode bundle; do not claim universal compatibility or convert unknown motor values to angles.

Use this document for reviewer/checker/audio/harness integration. A future team configuration can express the same fields in the lab's preferred configuration system after owner review.

Detailed boundary contracts:

- [Natural-language task outputs](task-interface-contract.md): task request/plan, grounding, controller handoff, and execution events.
- [LeRobot handoff](lerobot-interface-contract.md): native v3 storage versus project annotations, raw recorder inputs, and task/video/sample bindings.
- [Simulation handoff](simulation-interface-contract.md): native simulated data or direct exports, engine/model/seed provenance, per-stream clocks/rates, and outcome evidence.

Those profiles share the IDs and semantics defined here. Their current subsets
and proposed future records are distinguished by the component guides and the
implemented service contract.

## Dataset provenance

Record:

- Dataset ID, source URL, exact revision, license, and access conditions.
- Selected episode IDs and any source file/segment references.
- Native format/version and adapter version.
- Source population: `physical`, `simulation`, or `synthetic_fixture`.
- Robot embodiment and collection method, or `unknown`.
- Demonstrator embodiment: robot, human, or unknown; source population alone does not establish action supervision.
- File hashes where feasible; evidence must distinguish a full dataset from a small subset.

## Episode bundle

Required minimum:

- Stable `episode_id` scoped by dataset ID and revision.
- Source references and source population.
- Available streams and explicitly missing required streams.
- Nominal rate if declared, actual timestamps where available, and clock descriptions.
- Instruction text with provenance, or null.
- Task outcome: `success`, `failure`, or `unknown`, with label source.

Channel descriptions must include names/order, units per channel, semantics, and limits if independently established. Keep these streams separate when present:

- Measured follower state.
- Actual commands sent to the follower.
- Raw leader measurements.
- Gripper command and measured feedback.

Do not assume `action` contains raw leader readings. Do not assume every state channel is an angular joint. Reject incompatible mappings rather than compare by array position.

## Video and time

Each camera reference identifies a media file and its episode segment, with start/end in that file's timebase. Shared files must not be treated as one episode. Bounded intervals use `[start_s, end_s)` with finite times and `0 <= start_s < end_s <= episode_duration_s`; point events use a distinct `time_s` rather than an empty interval.

Use episode-relative seconds for the UI and annotations. Preserve the mapping to original timestamps and media presentation times:

- Which clock produced each timestamp?
- What is the episode origin?
- Are times measured, nominally inferred, or manually aligned?
- Is an offset known? Is drift evaluated?

Do not infer synchronization from equal frame counts. If the mapping is absent, display approximate timing as approximate and disable claims requiring precise alignment.

## Validation finding

A structured finding contains:

- Run, episode, check ID, and check version.
- Evaluation state: `evaluated`, `skipped`, or `error`.
- For evaluated checks only: severity `pass`, `warn`, or `fail`.
- Reason code and human-readable explanation.
- Affected channel and time interval/sample indices when localizable.
- Measured value, unit, threshold, and threshold rationale.
- Missing prerequisites and evidence references.

Derive an episode integrity summary separately from check coverage: `fail` if an evaluated check fails, otherwise `warn` if one warns, otherwise `pass` only when every required check was evaluated and passed. Incomplete required coverage yields `incomplete` (unless an evaluated warning/failure already applies); execution errors are also exposed independently. Never hide missing checks behind an aggregate green badge.

## Human review

Store reviewer decisions as sidecars:

- Episode/finding ID, decision, author identifier, and timestamp.
- `unreviewed`, `accepted`, `needs_review`, or `rejected`, with reason.
- Separate task-outcome override and its provenance.
- Optional proposed training eligibility: `undecided`, `candidate`, or `exclude`.
- The annotation/error/export revision the decision applies to. A content or interval edit requires reapproval; preserve the old decision as history.

Do not mutate checker findings when a reviewer disagrees. Store the disagreement. Do not translate unknown success into successful-demonstration eligibility.

## Audio and language annotation

Required fields:

- Annotation ID, episode ID, annotation revision, and camera/timeline reference.
- Selected video start/end in episode seconds.
- Optional audio asset reference and recording duration; text-only labeling is valid.
- Alignment method, offset if defined, and explicit timing limitations.
- Text, kind (`instruction`, `action_segment`, `narration`, or `note`), and text provenance (`manual` or a named transcription run).
- Capture context: `post_hoc` or `during_collection`.
- Review state, author identifier, and timestamps.

Preserve original transcripts separately from edits when transcription is used. Whole-clip annotations need no invented word-level timestamps. Manual text can be approved even if automated transcription is unavailable.

For `action_segment`, additionally record:

- Vocabulary/version, phase tag, and lane (for example, arm activity versus gripper activity).
- Meaning: `intended` or `observed`; narration is not automatically either.
- Optional grounded object/target references, with evidence or explicitly unknown identity.
- Segment outcome `success`, `failure`, or `unknown` and evidence references.
- Linked error/recovery IDs, coverage limitations, and review revision.

Episode instructions and action segments are separate records. Unannotated time has no implied action. Overlaps across different lanes are allowed; conflicting claims in one lane need review. These semantic phase labels are not the robot's motor-command action vectors.

## Error event

An error record contains:

- Event ID/revision, episode ID, and linked segment/run/finding IDs as available.
- Category: `recording`, `task`, `interface`, `environment`, or `annotation`.
- Versioned reason code, description, and a point or bounded interval when localizable.
- Origin: automated check, human observation, injected fixture, or future model run.
- Observed evidence, uncertainty/visibility limitations, and separate suspected cause if any.
- Review state: `proposed`, `confirmed`, `rejected`, or `inconclusive`, with reviewer and revision.
- Optional recovery linkage and disposition: review, re-record, fix interface, targeted pilot, or keep for failure analysis.

Review state describes confirmation of an event, not confidence in its cause. Keep the raw finding and original episode outcome even if a reviewer rejects a proposed interpretation. An unobserved phase must not be given a precise timestamp. See [error analysis](../components/error-analysis.md).

## Future task plan and execution trace

Belongs to the [VLA harness](../components/vla-harness.md), not annotation approval. Store:

- Plan ID/revision, original prompt, parser/planner version, and clarification status.
- Ordered or dependency-linked subgoals with skill intent, object/target references, preconditions, and completion conditions.
- Grounding state/evidence; unknown coordinates/frames remain unknown.
- Execution mode and proposed action representation; controller/robot/calibration versions if applicable.
- Per-step mapping/validation decisions, feedback, stop/block reasons, and future execution result.

Joint targets, if ever computed, have names/order, units, reference frame where relevant, timing, and a separate gripper convention. Do not store generated positions as measured expert demonstrations. First-version fixture plans have no hardware execution authority.

## Policy run

Record mode (`mock` or `offline_model`), adapter/version, source episode/frame references, input schema, instruction source, model/checkpoint identity if any, preprocessing/normalization configuration, action schema, timing boundaries, output validation, and errors.

Mock runs have no checkpoint and no task-success claim. Real-model runs need an immutable checkpoint revision before they can be reproduced.

## Export

An evidence packet should include a manifest plus episode references, structured findings, review decisions, annotations, and run metadata. These are proposed outputs, not an existing exporter.

Each export declares purpose: `annotation_only`, `robot_action_candidate`, or `failure_analysis`; approved/rejected membership and exclusion reasons; exact annotation/review revisions; a grouping/split manifest; label-source mapping; source permissions; and model-adapter requirements if specified. No selected target model means no claim of model-ready compatibility.

Robot-action candidates require actual compatible action targets and a verified observation/action alignment. A policy owner must choose whether whole-task instructions or segment labels condition training. Failed segments are not implicitly positive demonstrations. See [training handoff](../components/training-export.md).

Validate unique IDs, finite times, interval bounds, channel dimensions, and references on import/export. Reject incompatible major schema versions. Use temporary writes followed by replacement for sidecar updates; preserve prior revisions or an edit history.
