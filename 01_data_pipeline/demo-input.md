# Public-data demo input handoff (Milestone 1)

## Pinned source

- Dataset: `sreetz-nv/so101_real_manual`
- Immutable revision: `975f14991f6d944f8ae418512998a66a0151e40a`
- Population: `physical` • Permissions: `unverified` (no explicit license grant confirmed)
- Declared metadata: 10 episodes, 3,447 frames, 30 FPS, two AV1 cameras
  (`observation.images.wrist`, `observation.images.external`), one task,
  six state/action channels with a normalized gripper.

Source media stays local. Do not commit, redistribute, or package the footage.

## Preparation

Preferred (needs a working `huggingface_hub`):

```powershell
C:\miniconda3\python.exe 01_data_pipeline/run.py prepare-demo `
  --data-root <local-dataset-dir> `
  --sources-out local_data/so101-sources.json `
  --download
```

Already-downloaded local copy (used for the result below):

```powershell
C:\miniconda3\python.exe 01_data_pipeline/run.py prepare-demo `
  --data-root "C:\Users\Jack Luo\AppData\Local\Temp\opencode\so101-demo" `
  --sources-out "C:\Users\Jack Luo\AppData\Local\Temp\opencode\so101-sources.json"
```

The command verifies `meta/info.json`, `codebase_version v3`, both camera
features and their video files, episode metadata row count, that the adapter
loads every episode, that both cameras resolve to existing media, and that
durations are present. It writes `{sources:[registration]}` only after
verification and always reports `ready`, per-check details, and limitations.

`--download` uses `snapshot_download(repo_id, revision, repo_type="dataset")`.
On this machine that library path failed inside `huggingface_hub`/`httpx2`
(`Decompressor.decompress() got an unexpected keyword argument
'output_buffer_limit'`), so the pinned files were fetched directly over HTTP
from the same immutable revision. This is an environment/tooling blocker, not
an adapter failure.

## Actual result (measured, not claimed)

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
annotation: saved + approved at revision 1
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

## Milestone 2 launch command

```powershell
C:\miniconda3\python.exe 02_episode_review/run.py `
  --sources local_data/so101-sources.json `
  --workspace local_data/review-workspace `
  --demo --port 8765
```

Presentation must be offline-ready: prefetch the dataset, keep
`local_data/` out of git, and confirm AV1 playback on the presentation machine.
If AV1 cannot play there, provide a documented derived playback asset and time
mapping that preserves the original hashes; never substitute synthetic footage.

## Limitations

- Browser playback, seeking, and microphone capture were not checked here (no
  browser/device pass). Metadata/media files and adapter mapping are verified.
- Physical calibration, episode success, and action semantics remain unknown.
- The dataset has no audio; narration is post-hoc and separate.
- No held-out evaluation split exists; `train: 0:10` is a publisher declaration.
