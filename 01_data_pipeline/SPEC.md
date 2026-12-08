# Data pipeline: component specification

Status: component folder/specification created; adapter, workspace store, and exporter are not implemented.

Implementation backlog: [R01–R04, R09, R12, and conditional R15](../docs/planning/roadmap.md). Start with records and one episode; do not implement the full exporter/model contract first.

## Responsibility

Own source ingestion, normalized episode records, annotation-workspace persistence, and export. Consolidate dataset adapters and training handoff here rather than building separate ingestion/export applications.

Consumers: `02_episode_review/`, `03_validation_harness/`, and `04_vla_harness/`. Native datasets and raw team recordings remain read-only.

## Contract sources

- [Shared record contract](../docs/data/data-contract.md)
- [LeRobot/video/annotation handoff](../docs/data/lerobot-interface-contract.md)
- [Selected public dataset](../docs/data/dataset-profile.md)
- [Export design](../docs/components/training-export.md)

Those documents define fields and semantics; this specification defines implementation ownership and delivery order. Do not create competing schemas in the UI or checker.

## Inputs

### First source: pinned public dataset

`sreetz-nv/so101_real_manual`, revision `975f14991f6d944f8ae418512998a66a0151e40a`.

Begin with one actual metadata-selected episode. Preserve two camera references, five angular channels in degrees, and the normalized gripper channel. Task/episode table inspection and decoded playback still need validation.

### Future source: team `data-collect` recordings

Treat `data-collect` as an external recording producer, not an application dependency:

Recording team → raw episode directory → CSV adapter → normalized episode → validation/review → approved annotation/export manifest.

Jack confirms Janhavi already has a data collector. Reuse that producer rather than reimplement collection here. Whether her collector is the inspected `data-collect` checkout or a separate tool is unresolved; request its path/commit, minimal export, and camera/time conventions before binding an adapter. This uncertainty does not block the public-data path.

An adapter accepts an explicitly configured recording path, not a hardcoded import from the local team checkout. It reads `metadata.json`, available `leader.csv`/`target.csv`/`feedback.csv`, and copied calibration/mapping files. Preserve the exact upstream episode ID and source hashes.

Current source gaps:

- No camera/video streams or video alignment from the inspected logger.
- No task instructions, gripper recordings, or task-outcome labels.
- Five mock target joints do not equal six ReBot arm joints plus gripper.
- Stream rates and source/receive clocks require explicit matching.
- Recording completion is not task success.

A partial export can still support state-trace inspection with missing capabilities visible. Do not manufacture cameras, pad joints, or claim robot-action training eligibility. Add media only through a separately supplied, verified video/time mapping.

### Standalone video

Allow a video source with no robot streams for annotation-only review. Keep missing action supervision explicit.

## General architecture

1. **Source registry:** resolve source kind, revision, permissions, and available capabilities.
2. **Adapter:** translate source metadata/references into normalized records without altering raw data.
3. **Episode access:** load bounded rows and episode-specific media segments.
4. **Record validation:** validate IDs, dimensions, units declarations, intervals, and references.
5. **Workspace store:** persist annotations, audio references, review decisions, errors, and revisions outside source directories.
6. **Export service:** freeze a selection and write purpose-specific manifests with explicit exclusions.

Shared record definitions must not depend on UI, checker execution, ROS, or a model. Any validation orchestration should call the checker through its record boundary rather than create a circular dependency between adapters and checks.

## Proposed operations

These are internal contracts, not implemented APIs or new runnable commands:

- Register source → provenance, capabilities, and actionable missing prerequisites.
- List/open episode → normalized episode, stream descriptors, and media/time references.
- Save annotation/review/error → durable revision or explicit failure.
- Store audio asset → verified workspace reference before annotation publication.
- Preview export → included records, exclusions, check coverage, unresolved requirements.
- Export/reopen manifest → immutable selection and round-trip validation result.

Reject paths escaping the selected source/workspace, unsupported versions, missing references, and invalid intervals. Do not deserialize arbitrary objects or execute source-provided code.

## Workspace and ownership

Use the external annotation-workspace layout from the root contract. Raw media is referenced, not duplicated into every annotation. Audio is private/local by default.

Persist a complete new revision before publishing it. Failed saves must not leave approved records pointing at missing audio. On reload, flag unavailable assets rather than drop their annotations silently. Detect stale revision writes rather than overwrite another saved revision.

## Export purposes

- Annotation-only: first delivery; requires valid media/label references and selected approved revisions.
- Failure analysis: preserve reviewed events, uncertain outcomes, and original findings.
- Robot-action candidate: later; requires real compatible actions, timing, permission, mapping, and policy-owner confirmation.

Keep original task text, phase labels, narration, and errors separate. Preserve split groups across source footage and derivatives. No real model selected means no model-ready compatibility claim.

## Planned code organization

Create these only when implementing them: source adapters, shared records/validation, workspace storage, export/eligibility service, and component tests. The folder currently contains this specification, not stubbed implementations.

## Implementation slices

1. Pinned source profile and one readable episode bundle.
2. Durable manual annotation/review/error records with reload.
3. Annotation export preview and round-trip.
4. Raw `data-collect` CSV adapter with explicit missing capabilities.
   Confirm Janhavi's collector interface; add a distinct adapter only if its actual export differs.
5. Conditional native robot-data export after team/clock/mapping agreement.

## Acceptance tests

- [ ] One pinned public episode resolves exact row/video segments and source task.
- [ ] Mixed units remain per-channel; unknown semantics stay unknown.
- [ ] Standalone video can be annotated without robot data.
- [ ] A representative team CSV fixture preserves clocks, ordering, provenance, and missing fields.
- [ ] An absent `data-collect` checkout or ROS installation does not prevent public-data review.
- [ ] Janhavi's collector handoff preserves producer/version and original fields without silently substituting the mock CSV profile.
- [ ] Save/reload/export preserves revisions and unchanged source hashes.
- [ ] Partial/mock/five-joint input cannot silently become a physical ReBot training dataset.
- [ ] Export exclusions and unresolved permissions are visible.
- [ ] Failed writes and stale revisions do not destroy prior approved data.

## Completion evidence

Save source/configuration revisions, component test results, input hashes, one reopened annotation export, and the capability report. Folder creation alone is not pipeline implementation.
