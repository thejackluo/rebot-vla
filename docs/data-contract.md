# Shared data contract

Status: proposed application contract, version `0.1`. Not an implemented schema, an official dataset specification, or an agreed lab recorder format.

## Boundary

The first adapter supports one selected public dataset revision after schema inspection. Preserve that dataset's native files. Normalize references and channel descriptions into an internal episode bundle; do not claim universal compatibility or convert unknown motor values to angles.

Use this document for reviewer/checker/audio/harness integration. A future team configuration can express the same fields in the lab's preferred configuration system after owner review.

## Dataset provenance

Record:

- Dataset ID, source URL, exact revision, license, and access conditions.
- Selected episode IDs and any source file/segment references.
- Native format/version and adapter version.
- Source population: `physical`, `simulation`, or `synthetic_fixture`.
- Robot embodiment and collection method, or `unknown`.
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

Each camera reference identifies a media file and its episode segment, with start/end in that file's timebase. Shared files must not be treated as one episode.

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

Do not mutate checker findings when a reviewer disagrees. Store the disagreement. Do not translate unknown success into successful-demonstration eligibility.

## Audio and language annotation

Required fields:

- Annotation ID, episode ID, annotation revision, and camera/timeline reference.
- Selected video start/end in episode seconds.
- Audio asset reference and recording duration.
- Alignment method, offset if defined, and explicit timing limitations.
- Text, kind (`instruction`, `narration`, or `note`), and text provenance (`manual` or a named transcription run).
- Capture context: `post_hoc` or `during_collection`.
- Review state, author identifier, and timestamps.

Preserve original transcripts separately from edits when transcription is used. Whole-clip annotations need no invented word-level timestamps. Manual text can be approved even if automated transcription is unavailable.

## Policy run

Record mode (`mock` or `offline_model`), adapter/version, source episode/frame references, input schema, instruction source, model/checkpoint identity if any, preprocessing/normalization configuration, action schema, timing boundaries, output validation, and errors.

Mock runs have no checkpoint and no task-success claim. Real-model runs need an immutable checkpoint revision before they can be reproduced.

## Export

An evidence packet should include a manifest plus episode references, structured findings, review decisions, annotations, and run metadata. These are proposed outputs, not an existing exporter.

Validate unique IDs, finite times, interval bounds, channel dimensions, and references on import/export. Reject incompatible major schema versions. Use temporary writes followed by replacement for sidecar updates; preserve prior revisions or an edit history.
