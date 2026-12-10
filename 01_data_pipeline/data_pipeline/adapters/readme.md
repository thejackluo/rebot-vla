# Source adapters

An adapter knows how one source is laid out on disk. It exposes summaries,
normalized episode bundles, and registered media descriptors so the rest of
the application does not need dataset-specific file logic.

[`build_adapter`](__init__.py) selects an adapter by the registration's `kind`.
Every adapter provides `summaries()`, `load_bundle(episode_key)`, and
`media_descriptor(media_id)`. Source paths stay behind this boundary.

## Shared helpers

[`common.py`](common.py) validates registrations, resolves source roots, hashes
files, parses JSON/profile data, and builds common source/task fields.

`resolve_within` rejects absolute paths, traversal, and resolved escapes.
`nominal_rate` uses a declared stream rate rather than guessing from video FPS.
`parse_profile` accepts JSON-object strings for adapters that use configurable
options; a profile is not a path to an executable configuration file.

Registration revisions must identify the data being read. Declaring a revision
string does not independently verify that every local file came from that
revision; preserve hashes and use the pinned preparation workflow.

## Native recordings: `lerobot_v3.py`

[`LeRobotV3Adapter`](lerobot_v3.py) reads dataset metadata, episode/task tables,
Parquet samples, and camera path templates.

- `_load_episode_metadata` and `_load_tasks` build the metadata lookup.
- `_data_rel_path` and `_video_rel_path` resolve declared shard locations.
- `_stream_from_columns` preserves selected rows, values, channel order, and
  original source-row references.
- `_fill_timestamps` records bad tokens instead of hiding them.
- `_register_camera_media` retains camera identity and episode segment offsets.
- `load_bundle` combines those pieces for the requested episode.

Two episodes may share both data and video shards. Keep their row selections
and segment offsets separate. Do not replace mixed units or unknown action
semantics merely because state/action vectors have equal lengths.

## Collector exports: `collector_csv.py`

[`CollectorCsvAdapter`](collector_csv.py) reads available leader, target, and
feedback CSV streams plus optional metadata/configuration. Profile options can
identify alternate file names.

`_read_stream` interprets each file independently. Original large clocks remain
integer strings in source references. Declared receiver elapsed time supplies
the review timeline; it is not proof of sensor-clock alignment.

`_build` gathers streams, rebases the available elapsed-time origin, and records
duration/task information. `_build_cameras` and `_build_capabilities` make
missing features explicit. An absent camera or gripper is not filled in with
synthetic data.

The tested layout comes from source inspection and small fixtures. A permitted
sample from the actual team producer is still needed for broader compatibility.

## Simulation exports: `simulation_export.py`

[`SimulationExportAdapter`](simulation_export.py) reads `simulation.json` and
the episode/media-map files it indexes. It requires the named profile
`simulation_export_v1`, matching source revision, and a population consistent
with the declared execution kind.

`_validate_manifest` checks provenance and layout; `_load_episode` resolves
root-relative inputs, preserves per-stream clocks/rates, and records simulation
identity. `_read_media_map` registers available media without copying it.
`fixture_only` inputs remain synthetic fixtures, not physics-run evidence.

The [simulation contract](../../../docs/data/simulation-interface-contract.md)
defines the complete format. No simulator is imported or launched.

## Video-only review: `video_only.py`

[`VideoOnlyAdapter`](video_only.py) reads `video.json` or `descriptor.json`,
with an optional `media-map.json`. The descriptor can provide task text,
duration, camera segments, and known outcome.

`_load_descriptor` selects the input; `_build_cameras` resolves media safely.
`load_bundle` exposes no invented robot streams. Unknown duration remains
unknown and limits approval of bounded labels.

## Explicit fixtures: `fixture.py`

[`FixtureAdapter`](fixture.py) reads an existing bundle from `episode.json`
or an explicitly registered file. A wrapper containing `episode_bundle` is
also accepted. Source identity/revision must match the registration.

The bundle is validated and deep-copied on access; an optional media map resolves
local fixture assets. This is a deliberate source kind, never a hidden fallback
when real recordings fail to load.

## Adding or changing an adapter

Preserve IDs, source order, units, invalid-token evidence, and unavailable
capabilities. Use tiny fixtures that test shared shards, nonzero video offsets,
partial streams, and unsafe paths. Check that original source bytes remain
unchanged. The [development guide](../../../docs/development.md) lists the suites.
