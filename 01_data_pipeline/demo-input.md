# Preparing the public demo dataset

Run the commands below from the repository root with the project environment
active, or use the [dataset launcher](../scripts/readme.md).
The measured results later in this guide come from the earlier adapter smoke run.

## Pinned source

- Dataset: `sreetz-nv/so101_real_manual`
- Immutable revision: `975f14991f6d944f8ae418512998a66a0151e40a`
- Population: `physical` • Permissions: `unverified` (no explicit license grant confirmed)
- Declared metadata: 10 episodes, 3,447 frames, 30 FPS, two AV1 cameras
  (`observation.images.wrist`, `observation.images.external`), one task,
  six state/action channels with a normalized gripper.

Source media stays local. Do not commit, redistribute, or package the footage.

## Preparation

Download the pinned source:

```powershell
python 01_data_pipeline/run.py prepare-demo `
  --data-root local_data/so101_real_manual `
  --sources-out local_data/so101-sources.json `
  --download
```

Register an already-downloaded copy without requesting a download:

```powershell
python 01_data_pipeline/run.py prepare-demo `
  --data-root local_data/so101_real_manual `
  --sources-out local_data/so101-sources.json
```

The command checks `meta/info.json`, the v3 format declaration, both camera
features and video files, episode metadata counts, adapter summaries, durations,
and camera availability on the first loaded episode. It writes a sources
configuration and reports `ready`, per-check details, and limitations.
A sources file can exist when `ready` is false; inspect the result before launch.
The real-service integration suite performs additional episode/media checks.

An earlier global Python environment failed during download with an
`output_buffer_limit` error; that run used separately fetched files from the
same immutable revision. A later isolated Windows launcher run downloaded the
source successfully. See [launcher verification](../scripts/readme.md#verification-on-december-8-2026)
for that later result. Prefer the project environment over an unrelated global
installation.

## Earlier adapter smoke result

```text
exit code: 0
episode_count: 10        verified_episode_count: 10
cameras: wrist=available, external=available
checks: info_json, codebase_version_v3, both camera features and video files,
        episode_metadata 10/10, adapter_episodes 10, both cameras available,
        durations_present — all passed
```

Real pipeline round trip against the pinned data:

```text
episodes: 10, task: "Pick up the vial and place it in the rack"
episode 1: duration 10.5 s, 315 state + 315 action samples at 30 Hz
state/action names: shoulder_pan.pos, shoulder_lift.pos, elbow_flex.pos,
                    wrist_flex.pos, wrist_roll.pos, gripper.pos
units: deg, deg, deg, deg, deg, normalized_percent
cameras: wrist + external, both available, metadata_only mapping,
         segment 29.2–39.7 s (non-zero offsets preserved)
source hashes: meta/info.json, meta/tasks.parquet,
               meta/episodes/chunk-000/file-000.parquet,
               data/chunk-000/file-000.parquet
annotation: approved annotation included in the export
export: eligible, 1 included record, manifest registered
reopen: exact archived annotation revision + available source/manifest assets
media resolve: video/mp4
```

## Generated source configuration

```json
{
  "sources": [{
    "source_id": "so101-public",
    "kind": "lerobot",
    "root": "<local-dataset-dir>",
    "revision": "975f14991f6d944f8ae418512998a66a0151e40a",
    "population": "physical",
    "permissions": "unverified",
    "profile": "{\"units\": {\"default\": [\"deg\", \"deg\", \"deg\", \"deg\", \"deg\", \"normalized_percent\"]}, \"semantics\": {\"observation.state\": \"unknown\", \"action\": \"unknown\"}, \"video_mapping\": \"metadata_only\", \"clock_id\": \"so101-native\"}"
  }]
}
```

Semantics stay `unknown` on purpose: schema equality does not prove that
`action` is a raw leader measurement or a time-aligned command.

New annotations in the current service start unreviewed. Save, review, and
approve unchanged content in a subsequent revision.

## Launch the workbench

```powershell
python 02_episode_review/run.py `
  --sources local_data/so101-sources.json `
  --workspace local_results/review-workspace `
  --demo --port 8765
```

Presentation must be offline-ready: prefetch the dataset, keep
`local_data/` out of git, and confirm AV1 playback on the presentation machine.
If AV1 cannot play there, provide a documented derived playback asset and time
mapping that preserves the original hashes; never substitute synthetic footage.

## Limitations

- This adapter smoke did not check browser playback, seeking, or microphone
  capture. Later selected playback is recorded in the launcher guide; the full
  device checklist remains separate.
- Physical calibration, episode success, and action semantics remain unknown.
- The dataset has no audio; narration is post-hoc and separate.
- No held-out evaluation split exists; `train: 0:10` is a publisher declaration.
