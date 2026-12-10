# Data pipeline

The pipeline reads recordings, gives the rest of the application a consistent
episode format, and stores review work separately from the original data.
It also exports snapshots of approved annotations and their supporting reports.

## Run it

Run these commands from the repository root after the
[project setup](../readme.md#1-one-click-setup--dataset--browser).

For a local copy of the public demo dataset:

```sh
python 01_data_pipeline/run.py prepare-demo --data-root local_data/so101_real_manual --sources-out local_data/so101-sources.json
python 01_data_pipeline/run.py inspect --sources local_data/so101-sources.json --workspace local_results/pipeline-workspace
```

Add `--download` to the preparation command if you want it to fetch the pinned
dataset. Preparation prints individual checks and a `ready` flag. Check that
flag: the existence of a sources file alone does not mean the data is ready.
See [demo input](demo-input.md) for the dataset revision and access limitations.

Once an episode has approved annotations, export it with its actual episode key:

```sh
python 01_data_pipeline/run.py export --sources local_data/so101-sources.json --workspace local_results/review-workspace --episode YOUR_EPISODE_KEY --purpose annotation_only
```

Use the same workspace you used for review; a new workspace has no saved labels.
The output is a JSON manifest, not copied footage or a model-ready dataset.

## Where to start reading the code

- [`run.py`](run.py) handles commands, source registrations, and demo preparation.
- [`service.py`](data_pipeline/service.py) is the public entry point.
  `PipelineService` connects adapters, record validation, storage, and export.
- [`adapters/`](data_pipeline/adapters/) translates each supported source into an
  episode bundle. `lerobot_v3.py` reads Parquet metadata and video references;
  `collector_csv.py` preserves the collector's separate streams and clocks;
  `simulation_export.py` reads explicitly described simulation exports.
  `video_only.py` supports review without robot streams, and `fixture.py`
  provides an explicit test-data source.
- [`records.py`](data_pipeline/records.py) checks record envelopes, annotation
  intervals, review states, IDs, and error payloads.
- [`workspace.py`](data_pipeline/workspace.py) stores record histories and assets.
- [`exports.py`](data_pipeline/exports.py) selects revisions, explains exclusions,
  writes manifests, and reopens archived exports.

## How an episode moves through the pipeline

1. A source registration identifies the dataset kind, local root, revision,
   population, and permissions. Paths come from local configuration, not the browser.
2. The matching adapter lists episodes and loads the requested episode bundle.
   The bundle contains task text, named state/action channels, source references,
   camera segments, and known limitations.
3. The browser or another caller asks `PipelineService` to read or save records.
   The service checks the payload before handing it to `WorkspaceStore`.
4. Export selection includes approved annotations and eligible evidence records.
   Reopening an export returns its archived revisions, not today's edited labels.

Invalid numeric source tokens are preserved as `null` plus a quality event.
The adapter does not silently repair them. The
[validator](../03_validation_harness/readme.md) determines what those values mean
for recording integrity.

## Saving, approval, and conflicts

`save_record(kind, record_id, episode_key, payload, expected_revision)` creates
revision 1 when `expected_revision` is 0. An update must name the latest revision.
A stale write raises a structured `revision_conflict` error rather than replacing
another edit.

Editing an approved annotation invalidates its approval. Review and approve the
unchanged new content in a separate save. Instruction wording edits also advance
the semantic instruction revision; that is distinct from the saved record revision.
Validation reports and harness runs are immutable records.

The workspace uses this layout:

```text
workspace/
  records/
    <episode_key>.jsonl
  assets/
    index.json
    <media_id>.<extension>
```

Record histories are append-only. Readers ignore an interrupted final JSON line;
the next writer repairs that tail before appending. Assets are written before
their index entries are published. This is a **single-writer** store, not a
multi-process database.

## Export choices

- `annotation_only`: approved annotations, with validation and mock-run evidence.
- `failure_analysis`: also includes error events and finding reviews.
- `robot_action_candidate`: returns a blocked eligibility report. Native training
  conversion is not implemented.

`preview_export` uses the same selection logic without writing a manifest.
`export_episode` archives the selection, and `reopen_export` retrieves it by ID.
Media availability, source permissions, and missing capabilities remain visible.

## Tests and related reading

```sh
python 01_data_pipeline/run_tests.py
```

Tests cover adapters, original source references, revision conflicts, interrupted
writes, approval changes, unsafe paths, audio storage, and export round trips.
They use temporary fixtures and do not require a robot or the public download.

- [Shared service and JSON interfaces](../docs/data/parallel-contract.md)
- [Code walkthrough](../docs/code-walkthrough.md)
- [Package internals](data_pipeline/readme.md) and [adapter guide](data_pipeline/adapters/readme.md)
- [Milestone goals and checks](../docs/milestones/milestone-1-data-pipeline.md)
- [Earlier test notes](handoff.md)
