# First integration dataset: SO-101 real manual

This is the pinned public source used by the integrated demo. The declarations
below originated in card/metadata inspection. Later adapter, integration, and
selected playback results are linked from [progress](../planning/progress.md);
they do not establish redistribution permission or complete device acceptance.

## Pinned source

- Dataset: [sreetz-nv/so101_real_manual](https://huggingface.co/datasets/sreetz-nv/so101_real_manual).
- Immutable revision returned for both inspected files: `975f14991f6d944f8ae418512998a66a0151e40a`.
- [Pinned card](https://huggingface.co/datasets/sreetz-nv/so101_real_manual/blob/975f14991f6d944f8ae418512998a66a0151e40a/README.md).
- [Pinned metadata](https://huggingface.co/datasets/sreetz-nv/so101_real_manual/blob/975f14991f6d944f8ae418512998a66a0151e40a/meta/info.json).

Use the revision, not moving `main`, for reproducible input selection. No explicit license grant appeared in the inspected card/metadata; verify usage/redistribution permission before packaging footage or publishing derivative media. Linking to the source is not permission to redistribute it.

## What the source declares

- Physical SO-101 leader/follower demonstrations recorded September 23, 2026.
- Instruction: “Pick up the vial and place it in the rack”.
- 10 episodes, 3,447 frames, nominal 30 FPS; the card reports 114.9 seconds.
- Native format identity `v3.0`, robot type `so_follower`, one task.
- Camera features `observation.images.wrist` and `observation.images.external`.
- Metadata declares both cameras as 640 × 480 RGB, 30 FPS, AV1, and `has_audio: false`.
- Native split declaration `train: 0:10`; this is not an independently designed held-out evaluation split.

These totals are publisher/metadata declarations, not measurements recomputed here. The website's aggregate row count is not a substitute for frame-table inspection.

## Exact state/action schema

Both `observation.state` and `action` are declared float32 vectors of length six, in this order:

1. `shoulder_pan.pos`
2. `shoulder_lift.pos`
3. `elbow_flex.pos`
4. `wrist_flex.pos`
5. `wrist_roll.pos`
6. `gripper.pos`

The card describes the first five channels in degrees and the gripper as a normalized percentage. Preserve those source units; physical gripper calibration and its exact mapping/range still require verification. Do not treat all six entries as radians or six ReBot arm joints.

Native scalar/index features declared in metadata: `timestamp`, `frame_index`, `episode_index`, `index`, and `task_index`. Resolve task text and exact episode/media boundaries from the actual task and episode tables before running the adapter.

Schema equality does not establish that `action` is a raw leader measurement or a time-aligned applied command. Confirm semantics before calling differences leader/follower tracking error.

## Initial adapter behavior

Follow the [LeRobot contract](lerobot-interface-contract.md):

- Resolve data/video shards through metadata path templates.
- Begin with one metadata-selected episode; expand to all ten after the slice/replay path passes.
- Keep source data read-only and project labels/audio in a separate workspace.
- Display per-channel units and allow one camera at a time initially.
- Test decoding on the presentation machine. If a derived playback copy is necessary, preserve original media and document the new asset/hash/time mapping; never silently change episode timing.
- Disable ReBot limit checks and physical tracking diagnoses without the matching source profile.

The current checker exposes one global angular-unit flag and several assumptions that do not cover this mixed-unit schema. A new source profile/adapter must not be represented as already supported merely because the vectors load.

## Labeling use case

There is no audio according to camera metadata. Record Jack's own post-hoc spoken labels and preserve that provenance.

Proposed task identity: `task-vial-to-rack`. Resolve its native task index from the task table; do not assume an ID without reading it. Preserve the publisher's instruction as source text and store reviewed paraphrases as separate revisions.

Suggested manual segments: approach vial, align, attempted grasp, lift, transport, insert/place, release, and retreat. Annotate only what is visible. A missed grasp, drop, or recovery is not assumed to occur; create an error record only with evidence and appropriate uncertainty.

The card explicitly says its upload audit does not establish success for every episode or recovery effectiveness. Keep outcomes unknown until reviewed against an agreed success criterion.

## What this dataset can and cannot establish

Useful for public-data ingestion, mixed-unit handling, two-camera review, post-hoc action labels, controlled recording-fault tests, and export provenance.

It is not team ReBot data, a ReBot calibration reference, a policy evaluation, a generalization benchmark, or evidence that our annotation/QA improves learning. One recorded task cannot establish broad instruction-following.

## Remaining checks

- [ ] Read actual task/episode metadata and choose the first episode.
- [ ] Inspect selected Parquet rows, timestamps, and action meanings.
- [ ] Decode/play both camera segments and preserve alignment evidence.
- [ ] Confirm permission conditions and keep media local until resolved.
- [ ] Run/check/report with per-channel semantics and explicit unavailable checks.
- [ ] Review one episode's instruction, phase labels, and outcome.
- [ ] Export/re-import annotations without changing source files.
