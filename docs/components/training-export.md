# Annotation export and training handoff

Design notes for annotation manifests and later training handoff. Annotation and
failure-analysis exports are implemented; model-specific conversion, training,
and fine-tuned checkpoints are not.

Implementation: [data pipeline](../../01_data_pipeline/readme.md), together with source ingestion and workspace storage.

## Goal

Export reviewed language/action annotations, recording findings, and error evidence with enough provenance for the policy team to make a training decision. Avoid calling a video-label file a robot-action dataset when it lacks the required targets.

This supports Janhavi/Nishant's policy work; it does not establish a second training stack or assign their responsibilities.

Use the [LeRobot boundary contract](../data/lerobot-interface-contract.md) for native format mappings and task/video joins, and the [task-output contract](../data/task-interface-contract.md) for optional reviewed plan/step references. Our annotation sidecars are not official native format fields.

## General architecture

1. **Selection resolver:** freeze source episodes, approved label/review revisions, and purpose.
2. **Eligibility evaluator:** verify required streams/semantics, permissions, outcomes, and unresolved findings.
3. **Time/label joiner:** associate native samples and action horizons with approved language intervals.
4. **Split grouper:** preserve source/derivative group integrity and held-out boundaries.
5. **Purpose-specific writer:** annotation-only manifest first; native robot-data conversion is a later tested adapter.
6. **Round-trip validator:** reopen references/records, compare counts/IDs, and report exclusions and missing assets.

Exports use a frozen selection, not live editor state. Partial output is not marked complete on failure. Do not rewrite native source tasks or videos when producing annotation-only exports.

## Export purposes

### Annotation-only

Video references, task instructions, action segments, audio/text provenance, and review decisions. Works for video-only input and is the first supported target.

This is useful annotation material. It does not supply missing robot commands or automatically match any VLA's training interface.

### Robot-action candidate

Requires actual aligned observations and action targets, verified channel/units/frame semantics, source permissions, reviewed labels, declared outcome policy, and a tested target-model adapter. If a requirement is missing, retain the source as annotation-only and emit a reason.

The word “candidate” matters: structural compatibility does not guarantee beneficial training or safe deployment.

### Failure analysis

Preserve reviewed task failures, recoveries, recording errors, disputed annotations, and relevant run logs. Default to separate from positive-imitation samples. Any later use for preference, recovery, or failure-aware learning needs its own declared objective, compatible supervision, and validation.

## Language-to-sample mapping

Preserve original episode instructions, approved phase labels, and narration separately. A model-specific configuration chooses one of these explicitly; never concatenate all speech into the task command.

Use episode-relative half-open segment bounds from the [contract](../data/data-contract.md). Map labels through the actual observation timestamps/media segment mapping, not just `frame_number / fps` when timing is irregular.

For chunked samples, verify that all target action times are eligible and that the conditioning language remains valid across the chunk. Do not let a sample cross excluded failure/unknown intervals or a phase boundary that changes its instruction unless the adapter explicitly defines and tests that behavior.

Review the wording of segment instructions: “approaching” is narration until intentionally converted and approved as an instruction. Preserve both original and approved versions. “Failed to grasp” is not a desired command.

## Eligibility and exclusions

An exporter checks, rather than guesses:

- Data-use permission and source revision.
- Approval of the exact annotation revision.
- Available required cameras/state/actions and their alignment.
- Compatible embodiment/action representation for the declared model.
- Recording-check coverage and reviewer dispositions.
- Task/segment outcomes under the selected objective.
- Unresolved contradictory or unsupported labels.

Unknown outcomes may remain in annotation/failure-analysis exports but are not silently called successful demonstrations. Do not auto-promote an entire episode because its final outcome was successful: earlier failed attempts may still need exclusion or a separate objective.

## Split and leakage rules

Split by source episode or stronger related-source group, not random frames. Keep overlapping clips, alternate audio labels, corrupt copies, repeated takes of the same source footage, and derived exports in the same group. For claims about unseen scenes/operators/instructions, define appropriate group-level holdouts.

Record split IDs, grouping rule, seed if used, source revision, and excluded records. Do not calibrate thresholds or make training-selection decisions using held-out evaluation outcomes. Public-data adapter testing is not a policy evaluation result.

## Manifest and handoff

Proposed manifest:

- Export/schema version, purpose, creation time, and code/config revision.
- Dataset/source and permitted media references, not unrestricted copied footage.
- Exact included episode/segment/annotation/review revisions.
- Instruction-source mapping and target-model requirements if selected.
- Action/observation schema and time alignment, or explicit absence.
- Split/group membership.
- Exclusion reasons, unresolved findings, and review coverage.
- Links to validation results and error-analysis records.

The policy owner confirms required fields, action normalization, camera preprocessing, context/horizon, label strategy, and loader compatibility. Only after a versioned export successfully loads in a verified training setup should that specific compatibility be reported.

## Acceptance

- [ ] Export/re-import preserves approved label revisions and media references.
- [ ] Video-only sources cannot pass robot-action eligibility.
- [ ] Narration and failure descriptions do not silently become desired actions.
- [ ] Excluded intervals cannot leak through overlapping action chunks.
- [ ] Related clips/annotations stay grouped across splits.
- [ ] Exclusion/missing-requirement reasons are explicit and reproducible.
- [ ] No exporter modifies raw source recordings or treats mock actions as expert targets.
