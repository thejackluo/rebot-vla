# Milestone 1: load recordings and preserve review work

## Goal

A recording should be readable without changing its source files, and a
reviewer's labels should survive restarts and exports. Other components should
not need to understand each dataset's directory layout.

## What is in place

The pipeline has adapters for native LeRobot recordings, collector CSV exports,
direct simulation exports, video-only sources, and explicit fixtures.
`PipelineService` exposes episode discovery, record saves, audio storage,
registered-media lookup, and export preview/save/reopen.

The workspace keeps record revisions in JSONL histories. Stale edits fail;
editing approved content invalidates the old approval. Export manifests archive
selected revisions and retain source identity, media references, limitations,
and exclusion reasons.

Start with the [component readme](../../01_data_pipeline/readme.md) for commands
and a file-by-file code map. Exact fields and signatures live in the
[service contract](../data/parallel-contract.md).

## Important input cases

- Public data must retain the selected episode's actual rows, task text, mixed
  units, and video segment offsets.
- Collector streams may have different rates, clocks, joint counts, and missing
  cameras. Preserve those differences rather than matching rows by position.
- Simulation exports retain engine/model/seed and clock provenance. A synthetic
  adapter fixture is not evidence of a physics rollout.
- Video-only sources can support annotation without robot actions. Unknown
  duration limits timed approval.

The collector remains an upstream producer. A representative team export is
still needed before claiming compatibility beyond the tested CSV layout.

## How to check this milestone

```sh
python 01_data_pipeline/run_tests.py
```

Review the tests for these behaviors:

- Episodes sharing a shard still load their exact rows and video offsets.
- Invalid numeric tokens remain diagnosable and source files remain unchanged.
- Missing fields and unknown units/rates stay visible.
- Save, approve, edit, reapprove, and stale-write cases preserve history.
- Interrupted writes leave earlier readable revisions intact.
- Unsafe paths and unsupported/oversized audio fail without registration.
- Preview writes nothing; export/reopen preserves exact archived revisions.
- Native training conversion cannot be mistaken for annotation export.

For public-data verification, run `prepare-demo`, inspect `ready` and its checks,
and load the resulting registration. The
[demo-input notes](../../01_data_pipeline/demo-input.md) identify the pinned
revision and limitations. File availability does not establish video decoding,
sensor synchronization, or redistribution permission.

## Outside this milestone

The pipeline does not record new robot data, run a simulator, infer task success,
train a model, or produce executable actions. `robot_action_candidate` is an
eligibility report, not a model-ready export.

Earlier measurements are kept in [test notes](../../01_data_pipeline/handoff.md);
the [progress page](../planning/progress.md) points to later integrated results.
