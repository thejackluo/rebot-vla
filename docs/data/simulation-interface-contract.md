# Simulation input contract

`rebot.simulation-export/1` is the direct input format accepted by the pipeline's
simulation adapter. It is tested with synthetic adapter fixtures, not an actual
simulator-produced export. No simulator or physics rollout is included.

## Two supported input paths

1. **Native LeRobot simulation data:** use the existing native adapter with source kind `lerobot`, population `simulation`, a pinned revision, and simulation provenance when supplied. Native layout still follows the [LeRobot handoff](lerobot-interface-contract.md).
2. **Direct simulation export:** source kind `simulation_export`, profile `simulation_export_v1`. Read the project directory below and expose the same [EpisodeBundle](parallel-contract.md) as every other input.

Both feed pipeline → validation → review/text/audio/error labels → export → mock task harness. Neither adds another milestone or requires a simulator installation on the review laptop.

## Direct export layout

```text
simulation-export/
  simulation.json
  episodes/
    episode-000/
      episode.json
      media-map.json
  media/
    camera-0.mp4
```

`simulation.json` indexes episode bundle files. `episode.json` contains the normalized `rebot.parallel/1` bundle, not a guessed official LeRobot extension. `media-map.json` maps media IDs to paths relative to the export root. The adapter verifies all paths remain inside that root.

Exact media-map shape: `{"schema_version":"rebot.simulation-export/1","media":[{"media_id":"camera-0","path":"media/camera-0.mp4","content_type":"video/mp4"}]}`. Empty media lists are valid for trace-only episodes. Duplicate IDs pointing at different assets, absolute/traversal paths, and symlink escapes are rejected; never expose resolved paths in browser JSON.

The simulator/producer owns creating this export. Our project reads it; it does not duplicate robot control or build a physics engine.

## Simulation manifest

Required:

- `schema_version`: `rebot.simulation-export/1`.
- `simulation_id`, immutable `revision`, and `execution_kind`: `simulator_run` or `fixture_only`.
- `engine`: name/version; `model`: robot_type, asset_ref, sha256 (unknown values explicit).
- `control`: method, revision, action_semantics.
- `clock`: id, unit `s`, reset_per_episode boolean.
- `episodes`: entries with episode_id, bundle_path, media_map_path, seed, initial_state_ref, and outcome_evidence.

IDs/revisions and required names/versions are nonempty strings; unknown engine/model/control metadata values may be null. Seed is an integer/null; optional references are opaque strings/null. Bundle/map paths are nonempty relative strings. Episode IDs are unique. Unsupported versions or conflicting registration/manifest revisions fail explicitly.

Real-run provenance should identify engine/model/controller versions, seed/reset conditions, script or operator, and preserved run logs/assets. Missing provenance remains a limitation and may block training claims; the adapter is not independent proof that a physics experiment occurred.

Each outcome_evidence has `status` (`success`, `failure`, `unknown`), `method` (`predicate`, `operator`, `unknown`), `predicate_ref`, and `evidence_ref`. A computed outcome needs a named/versioned predicate and evidence. No outcome evidence means unknown, not success.

Illustrative fixture manifest only:

```json
{
  "schema_version": "rebot.simulation-export/1",
  "simulation_id": "simulation-adapter-fixture",
  "revision": "fixture-v1",
  "execution_kind": "fixture_only",
  "engine": {"name": "test-fixture-generator", "version": "1"},
  "model": {"robot_type": "fixture-arm", "asset_ref": null, "sha256": null},
  "control": {"method": "scripted_fixture", "revision": "1", "action_semantics": "commanded_position"},
  "clock": {"id": "simulation-time", "unit": "s", "reset_per_episode": true},
  "episodes": [{
    "episode_id": "episode-000",
    "bundle_path": "episodes/episode-000/episode.json",
    "media_map_path": "episodes/episode-000/media-map.json",
    "seed": 7,
    "initial_state_ref": null,
    "outcome_evidence": {"status": "unknown", "method": "unknown", "predicate_ref": null, "evidence_ref": null}
  }]
}
```

This proves an adapter test shape, not a simulated pick-and-place result. `fixture_only` must normalize to population `synthetic_fixture`; it must not acquire a `simulation` badge merely because its folder is named simulation.

## Episode normalization

Preserve names/order/units for measured state, actual command targets, and optional leader streams separately. Gripper convention is explicit; six ReBot arm joints plus gripper cannot be inferred from a different embodiment.

Use simulation time for simulation streams, with declared per-stream nominal_rate_hz. State at 100 Hz, actions at 20 Hz, and cameras at 30 FPS must not be joined by row number or checked against one shared rate.

Reset into a new episode identity; a clock reset within an episode is a discontinuity to report, not something to sort away. Preserve original sample references, step/frame counters where available, and gaps.

Camera descriptors preserve media segments and the mapping between simulation time and video presentation time. Matching counts do not prove alignment. Missing cameras still allow trace-only review; they block visual-demo/training claims that need images.

Add an optional `simulation` object to the normalized bundle preserving simulation_id, engine/model/control/clock, seed, initial-state reference, execution_kind, and outcome evidence. Do not silently drop these when exporting annotations.

Exact keys: `simulation_id`, `revision`, `execution_kind`, `engine`, `model`, `control`, `clock`, `seed`, `initial_state_ref`, `outcome_evidence`, using the manifest/selected-episode shapes above. Milestone 2 reads these names directly, without importing an adapter class.

Direct exports must have source kind `simulation_export`. Source ID/revision come from the registration; revision must match the manifest. `simulator_run` uses population `simulation`; `fixture_only` uses `synthetic_fixture`. Conflicting registration, bundle, or stream populations are rejected rather than trusting a misleading simulation badge. Episode keys are derived from source ID/revision/episode ID; preserve the producer's original identity in source references. No evidence or contradictory outcome metadata means unknown outcome plus a limitation.

Native simulated data may omit the optional simulation object if the publisher provides no such provenance. Preserve available fields without inventing seeds or model identities; record missing provenance in capabilities/limitations.

Task instructions, original prompts, scripted control, and observed outcomes remain separate. Scripted simulated actions are not learned-policy outputs, and simulation success is not real-robot performance.

## Milestone ownership and acceptance

- Milestone 1 implements `simulation_export.py` and preserves native-simulation provenance.
- Milestone 2 displays source population, seed/engine when available, and the same annotation workflow without a separate simulator UI.
- Milestone 3 respects per-stream simulation clocks/rates and reports discontinuities/missing prerequisites.
- Milestone 4 accepts reviewed instruction bindings but remains mock and blocked on execution; simulation input alone does not supply a verified policy/controller.

Offline tests use clearly synthetic adapter fixtures: distinct episodes/seeds, heterogeneous rates, nonzero media offsets, missing camera/outcome evidence, clock reset, unsupported manifest version, unsafe paths, and a fixture mislabeled as a physics run.

An actual simulator-produced export can be demonstrated later through the same registration path. No real simulation claim is permitted until such a source/run is supplied and checked. Public physical data remains the mandatory first visual demonstration.
