# LeRobot recording and annotation interface contract

Project profile `rebot.lerobot-handoff/0.1` distinguishes native **LeRobotDataset
v3.0 Parquet/MP4 inputs** from proposed future robot-data exports. The current
pipeline reads the pinned public source; native training conversion remains
deferred. Video-only annotation is a separate supported input.

## Native format versus our contract

Simulation-produced native LeRobot data uses the same reader with population `simulation`. Direct non-native simulator exports use the separate [simulation contract](simulation-interface-contract.md), then normalize into the same bundle; they are not falsely described as native LeRobot files.

The native format organizes robot data. This project adds semantic agreements and external annotation/review/task bindings. Project fields below are **not claimed to be official LeRobot keys**.

Official documentation consulted through Context7 and the upstream v3 guide:

- [LeRobotDataset v3.0](https://huggingface.co/docs/lerobot/lerobot-dataset-v3)
- [Upstream source guide](https://github.com/huggingface/lerobot/blob/main/docs/source/lerobot-dataset-v3.mdx)
- [v2.1-to-v3 migration reference](https://github.com/huggingface/lerobot/blob/main/docs/source/porting_datasets_v3.mdx)

These sources track moving upstream documentation, not a pinned installed environment. Before implementing a reader/writer, record the exact library release/commit and dataset revision. Do not infer compatibility from the format name alone. Legacy inputs need an explicitly tested adapter; native v3 storage is not one video/table file per episode.

## Native v3 storage boundary

For the selected Parquet/MP4 profile, resolve paths from metadata:

- `meta/info.json`: schema/features, FPS, format identity, and path templates.
- `meta/stats.json`: feature statistics; review normalization scope separately for training.
- `meta/tasks.parquet`: natural-language tasks and dataset-local integer IDs.
- `meta/episodes/`: chunked episode metadata, boundaries, and offsets.
- `data/`: tabular shards containing multiple episodes.
- `videos/`: per-camera MP4 shards containing multiple episodes.

Readers must honor episode boundaries and path templates, including video segments in shared files. Do not assume a hardcoded camera path or compare a full shared-file frame count against one episode.

For our first robot-action adapter, require declared mappings for timestamp, episode/frame identity, measured state, commanded action, and required camera features. Verify actual native feature names/schema in the pinned source; do not assume all datasets use `observation.images.front` or include all required streams.

`task_index` is a native dataset-local task reference. Reviewed task/instruction bindings are project sidecars, not an overwrite of its meaning.

## Recording producer → dataset adapter

Required project-level source manifest:

- Source dataset/session ID and immutable revision/hashes.
- Robot variant, demonstrator embodiment, collection method, and physical/simulation/mock status.
- Separate raw leader, mapped target, actual applied command if recorded, measured follower, and gripper stream descriptions.
- Ordered channel names, per-channel units, absolute/relative/normalized semantics, and mapping/calibration revisions.
- Source timestamps and clock IDs, receive timestamps when available, episode origin, rates, gaps, and alignment method/tolerance.
- Camera IDs, resolution/rate, media/episode boundaries, presentation-time mapping, and calibration references.
- Original task/instruction source, available outcomes, operator/script provenance, and permissions.

Record missing fields explicitly. Do not call a mapped target an applied hardware command without evidence. Do not pretend a follower position equals the desired action target.

## Current team source: CSV, not yet video dataset

The local `data-collect` source was inspected at commit `67f3c32550a7013e3f972ed47ae6d189218c9cfd`; it was not run:

- [`data_logger.py`](../../00_data-collect/leader-follower/data_logger.py) writes `leader.csv`, `target.csv`, and `feedback.csv` for streams actually received, plus `metadata.json` and available configuration copies.
- CSV headers preserve message index, `source_stamp_ns`, ROS/epoch/monotonic receive times, elapsed seconds, and ordered joint columns.
- Metadata records source/invalid message counts and calibration confirmation.
- [`leader_mapper.py`](../../00_data-collect/leader-follower/leader_mapper.py) scales/offsets/clamps leader positions and copies the incoming stamp into mapped targets.
- [`joint_mapping.json`](../../00_data-collect/leader-follower/joint_mapping.json) currently maps five leader channels to five mock follower joints.

The inspected logger does not record cameras, task instructions, gripper streams, or task-success labels. Its `status = completed` is recording shutdown status, not successful manipulation. Raw invalid messages are counted but not preserved as full records.

The mapper's copied source stamp does not prove command application time or synchronization across machines. Rates differ across streams; do not pair CSV row numbers directly.

This is useful raw input, not already a standardized LeRobot demonstration. The five mock joints do not directly match the six-joint ReBot arm profile plus separate gripper. Mapping, camera capture, task labels, and timing must be resolved before claiming a hardware training export.

Jack also confirms Janhavi has an existing collector. Its exact identity relative to this inspected checkout remains unresolved. Reuse its output through the [pipeline adapter](../../01_data_pipeline/readme.md); do not replace it with a new recorder or assume it shares this CSV schema without inspecting a sample.

## Adapter → native features

For a verified robot-action export, explicitly declare:

- Measured state → configured native state feature with names/dtype/shape.
- Desired/applied action target → configured native action feature, with its exact semantic choice.
- Camera streams → configured native camera features; schema and decoded data must agree.
- Canonical sample time and frame/episode indexing → native temporal/index features.
- Approved task wording → native task mapping, preserving original source and project IDs externally.

Keep raw leader/target/feedback sources available outside the derived export. Additional native features, if needed, must be declared and tested rather than masquerading as standard mandatory keys. Preserve processing and resampling provenance.

When native samples are constructed at a fixed rate, record how each source was matched, interpolated, or held, limits on time mismatch, and invalid/missing intervals. Do not fabricate observations or interpolate through unreviewed recording gaps.

## Annotation workspace: project extension

Keep a separate workspace keyed to immutable source references. Proposed files:

```text
annotation-workspace/
  manifest.json
  task_bindings.jsonl
  annotations.jsonl
  errors.jsonl
  reviews.jsonl
  splits.jsonl
  audio/
```

These are proposed project files, not native LeRobot metadata. JSONL records use the [shared contract](data-contract.md) and preserve revisions; audio paths are workspace-relative. Raw video/state files remain unchanged.

A workspace may reference a standalone video rather than a native dataset. Mark that source `video_only`; robot-action eligibility remains blocked until genuine compatible supervision exists.

## Language/task/video join

Join keys:

1. Immutable dataset/media source plus episode identity.
2. Native episode index and local task index, when present.
3. Project `task_id` and instruction ID/revision.
4. Annotation ID/revision plus episode-relative segment.
5. Optional reviewed plan/step binding from the [task-output contract](task-interface-contract.md).

Illustrative sidecar binding, not native metadata or real trial output:

```json
{
  "schema_version": "rebot.lerobot-handoff/0.1",
  "source_ref": {
    "kind": "lerobot",
    "dataset_id": "example/fixture-dataset",
    "revision": "fixture-v1",
    "episode_index": 0
  },
  "native_task_index": 0,
  "task_id": "task-red-cube-to-bowl",
  "instruction_ref": {"instruction_id": "instruction-example-1", "instruction_revision": 1},
  "annotation_ref": {"annotation_id": "annotation-example-1", "annotation_revision": 1},
  "interval": {"start_s": 1.2, "end_s": 2.6},
  "meaning": "observed",
  "phase": "grasp",
  "segment_outcome": "unknown",
  "plan_step_ref": {"plan_id": "plan-example-1", "plan_revision": 1, "step_id": "s2"},
  "binding_review": "unreviewed",
  "training_eligibility": "undecided"
}
```

Native task lookup, annotation wording, and planned intent may disagree. Surface the conflict for review; never silently rewrite the native task or force an observed clip to match a planned step. Native integer IDs can change in a derived dataset, so retain original-to-derived mappings.

## Video/frame/label alignment

Use half-open episode-time intervals. Resolve camera media time from its episode segment and verified clock mapping. Associate a label with native samples through their actual timestamps and an explicit matching tolerance.

Store unmatched samples/frames and timing uncertainty. For every exported action chunk, check all target timestamps and language validity across its horizon. A segment boundary is not automatically a new native episode or a new task ID; choose and test the model-specific policy.

Whole-task instructions, observed phase descriptions, errors, and narration remain distinct. The training adapter explicitly selects which approved text conditions a sample. No adapter may treat “the grasp failed” as a desired positive command by default.

## Consumer acceptance and failure behavior

Before a robot-action handoff is accepted:

- [ ] The pinned native reader opens the export and resolves its metadata/shards.
- [ ] Required features, dimensions, channels, units, and action semantics match the declared model/robot profile.
- [ ] Native task references and project task/annotation bindings resolve to reviewed revisions.
- [ ] Video segments decode; observation/action/video alignment is measured or explicitly blocked.
- [ ] Unknown outcome, missing cameras/actions, mock targets, and unreviewed bindings block the relevant training claim.
- [ ] Related source clips and derivatives stay in one [split group](../components/training-export.md).
- [ ] Exclusions, error evidence, processing provenance, and permission conditions are preserved.
- [ ] The target policy loader passes a recorded smoke test before model compatibility is advertised.

Return explicit reasons such as `missing_action_supervision`, `joint_mapping_unresolved`, `clock_alignment_unknown`, `annotation_unreviewed`, or `native_reader_incompatible`. Annotation-only exports may still be accepted when robot-action requirements fail.

## Team review

Recording/teleoperation owners confirm source semantics and clocks; Jack confirms adapter/reviewer/export behavior; policy owners confirm camera/action/language requirements and splits; arm owners confirm mapping/frames/gripper/operating constraints. Names and ownership are proposed until the team confirms them.
