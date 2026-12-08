# Milestone 1 — Data pipeline and collector handoff

## Parallel assignment: read this first

Implement this milestone only. Required reading: this file, the [frozen boundary](../data/parallel-contract.md), [shared fixture](../data/parallel-v1.fixture.json), [dataset profile](../data/dataset-profile.md), and [simulation input contract](../data/simulation-interface-contract.md). Older notes are rationale, not additional scope.

Edit only `01_data_pipeline/**`. No sibling/shared/root/private-source edits; no other agents. Report interface-change requests to the integrator. Start against shared JSON without importing/waiting for other milestone implementations.

This is one of exactly four parallel deliverables, not a sequential phase. The first-release instructions here and frozen boundary supersede broader future requirements retained below.

## Files and exact interface to implement

```text
01_data_pipeline/
  data_pipeline/
    __init__.py
    service.py
    records.py
    workspace.py
    exports.py
    adapters/
      __init__.py
      lerobot_v3.py
      collector_csv.py
      simulation_export.py
      fixture.py
      video_only.py
  run.py
  run_tests.py
  DEMO_INPUT.md
  tests/test_*.py
  HANDOFF.md
```

Implement `data_pipeline.service.PipelineService` with all nine frozen methods/signatures, including reopen_export. Internal helpers may vary; public names/shapes may not. Use plain dictionaries, existing Parquet dependencies, and standard-library storage. No database server, web framework, Torch, or training package.

### Adapter requirements

- Native v3: actual task/episode tables and path templates; requested shards/rows only; preserve source order/references, exact units, and unknown semantics.
- Collector CSV: configured metadata/leader/target/feedback files without ROS. Preserve clocks as integer strings, mapping/calibration/counts and absent fields. Use declared receiver elapsed_seconds unless source-clock alignment is verified; never row-number joins.
- Simulation: native LeRobot with simulation population, plus the direct [simulation export adapter](../data/simulation-interface-contract.md). Preserve engine/model/controller/seed/reset/outcome evidence and per-stream simulation clocks/rates. No simulator installation or new physics environment required.
- Explicit fixture: registered directory with `episode.json` in frozen shape and optional `media-map.json` (ID → root-relative file). Never silently substitute fixtures for production.
- Video-only: registered media map/descriptor with known task/duration/camera metadata. Unknown duration stays unknown and blocks timed approval; no fabricated robot streams.

Stable URL-safe episode/media IDs derive from source ID/revision/native identity. Local paths stay in the registry. Reject resolved/symlink escapes from source/workspace roots.

Preserve malformed numeric evidence as null plus quality_events. Safe envelope validation belongs here; scientific sample shape/finite validation belongs to Milestone 3. Partial collector recordings remain inspectable with missing capabilities and blocked robot-training eligibility.

Janhavi's collector is upstream. If unseen output differs from the inspected CSV shape, report the required sample rather than claim compatibility or build a replacement recorder.

### Storage/export requirements

Implement all record kinds, expected-revision conflicts, creation at revision 1, semantic-edit approval invalidation, and immutable report/run records.

Use one single-writer filesystem store. Publish new manifests only after referenced revisions/assets are durable. Interrupted saves preserve the previous readable revision; unrelated JSONL appends are not a transaction.

Store audio before linking it; enforce frozen size/type rules. Preview writes nothing. Annotation-only/failure-analysis exports preserve exact revisions, source/media references, coverage, exclusions, grouping, and permission limitations; do not copy source footage or invent expert actions.

Add export-reopen/rebind support in `exports.py`. Different source revision must not silently bind to an old export. `robot_action_candidate` returns an eligibility report only; native training conversion is deferred.

### Entry points

`run.py` adds its own numbered root to sys.path and supports:

- `inspect --sources <json> --workspace <dir>`
- `export --sources <json> --workspace <dir> --episode <key> --purpose <purpose>`
- `prepare-demo --data-root <dir> --sources-out <json>` — prepare/verify the actual pinned public dataset and write its source registration.

Sources file is `{sources:[registration,...]}` per frozen boundary. Return structured results/errors. These are future commands to implement, not existing tools.

## Mandatory visual-demo input handoff

The complete four-milestone result must use actual public footage, not only shared protocol fixtures. `prepare-demo` supports an already-downloaded local dataset or an explicit pinned public download/verification. Respect access/use conditions; never commit or redistribute source media automatically.

Prepare all ten episode metadata entries and their required data/video shards locally; record revision/hashes and verify both camera assets exist. No network should be needed at presentation time after preparation.

Write `01_data_pipeline/DEMO_INPUT.md` with exact preparation command, source-config example, pinned revision, actual inspection result, media limitations, and the Milestone 2 launch command. Paths/data stay local.

If native AV1 cannot play on the presentation machine, provide or coordinate a documented derived playback asset/time mapping, retaining original hashes. Never replace it with random/synthetic footage or silently change timing.

Public-data/media blockers can be reported, but then the component is independently implemented, not public-demo ready. A synthetic pass does not satisfy this handoff.

## Independent acceptance and handoff

Run `python 01_data_pipeline/run_tests.py`. Generate tiny permitted fixtures under temporary directories:

1. Two native episodes share a shard; selected rows/task and nonzero media offsets are exact.
2. Mixed units/unknown semantics survive; missing schema/rate/streams remain explicit.
3. Non-finite tokens remain diagnosable and raw hashes unchanged.
4. CSV case: unequal rates, reordered joints, inherited/zero/reset stamps, large clocks, invalid counts, missing calibration/video, no six-joint padding.
5. No ROS, private checkout, or sibling implementation is needed.
6. Save/reload/approve/edit/reapprove and stale writes preserve immutable history.
7. Interrupted publication/missing assets leave old records usable.
8. Escaping paths and empty/unsupported/oversized audio fail before registration.
9. Preview/export/reopen preserve selection, exclusion reasons, and exact source binding.
10. Explicit fixture registration loads the shared bundle's shape unchanged.
11. Direct/native simulation inputs preserve distinct populations, engine/seed/model/outcome evidence and heterogeneous rates; fixture-only exports cannot be mislabeled physics runs.

Deliver `01_data_pipeline/HANDOFF.md`: files, exact imports/signatures, tests/skips, source commands/results, and limits. Offline tests establish independent implementation. Final milestone completion additionally requires the actual public-data handoff above. Blocked access/media/permission is a limitation, not a synthetic pass.

## Original component requirements and rationale

Status: component folder/specification created; adapter, workspace store, and exporter are not implemented.

Historical story mapping: R01–R04, R09, R12; R15 is deferred. The assignment above is authoritative for parallel implementation.

## Responsibility

Own source ingestion, normalized episode records, annotation-workspace persistence, and export. Consolidate dataset adapters and training handoff here rather than building separate ingestion/export applications.

Consumers: `02_episode_review/`, `03_validation_harness/`, and `04_vla_harness/`. Native datasets and raw team recordings remain read-only.

## Contract sources

- [Shared record contract](../data/data-contract.md)
- [LeRobot/video/annotation handoff](../data/lerobot-interface-contract.md)
- [Selected public dataset](../data/dataset-profile.md)
- [Export design](../components/training-export.md)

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
