# Milestone 1 handoff — data pipeline, storage, and export

Branch: `impl/m1-data-pipeline` (based on `aa8d085`).
Scope: `01_data_pipeline/**` only. No ROS, private collector checkout, web
framework, database server, Torch, or sibling milestone import.

## Exact public boundary

```python
from data_pipeline.service import PipelineService

service = PipelineService(workspace_root, sources)  # Path/str, list[dict]
service.list_episodes()                            # [{episode_key, source_id, task_text, duration_s, outcome}]
service.get_episode(episode_key)                   # rebot.parallel/1 EpisodeBundle
service.get_records(episode_key)                   # latest WorkspaceRecord per ID
service.save_record(kind, record_id, episode_key, payload, expected_revision)
service.put_audio(episode_key, content, content_type)  # {media_id, content_type, byte_length}
service.resolve_media(media_id)                    # {path, content_type, availability} — internal use
service.preview_export(episode_key, purpose)       # writes nothing
service.export_episode(episode_key, purpose)       # registers a JSON manifest asset
```

Supporting modules:

- `data_pipeline.workspace.WorkspaceStore` — append-only JSONL records and a
  content-addressed `assets/index.json`.
- `data_pipeline.exports.build_export / load_manifest / rebind_manifest`.
- `data_pipeline.records` — frozen `rebot.parallel/1` validation.
- `data_pipeline.adapters` — `lerobot` (native v3 Parquet/MP4), `collector_csv`,
  `video_only`, `fixture`.

Domain failures raise built-in `ValueError` whose first argument is
`{code, message, details}` (`not_found`, `invalid_record`, `revision_conflict`,
`unsupported_version`, `unsafe_path`, `unsupported_media`, `payload_too_large`,
`unavailable`, `unsupported_export`).

## CLI

```powershell
C:\miniconda3\python.exe 01_data_pipeline/run.py inspect --sources sources.json --workspace work
C:\miniconda3\python.exe 01_data_pipeline/run.py export  --sources sources.json --workspace work `
    --episode <episode_key> --purpose annotation_only
```

`sources.json` is `{"sources": [registration, ...]}`. Each command prints one
JSON document; failures print `{"ok": false, "error": {...}}` and exit 2.

## Test command and actual results

```powershell
C:\miniconda3\python.exe 01_data_pipeline/run_tests.py
C:\miniconda3\python.exe -m compileall -q 01_data_pipeline
```

Actual result: **46 tests passed**, 0 failures, 0 errors, 0 skipped; compile
check passed.

Coverage highlights (independent fixtures generated in temporary directories):

1. Two native episodes sharing one data shard: exact selected rows, order,
   per-episode task text, frame indices, source rows, and distinct nonzero video
   segment offsets.
2. Mixed/unknown units and semantics stay explicit; a missing declared stream
   remains `missing` instead of being invented.
3. Non-finite tokens remain diagnosable as null plus a quality event; source
   hashes are stable across reloads and match the file on disk.
4. Collector CSV: unequal stream rates, reordered joint columns, inherited/zero/
   large/reset clock strings, NaN/inf tokens, missing calibration/video, and no
   six-joint padding.
5. No ROS, private checkout, or sibling package is imported (asserted).
6. Save → approve → edit → re-approve: immutable history `[1, 2, 3, 4]`, stale
   writes rejected, approval invalidated by semantic edits, instruction
   `instruction_revision` incremented only on wording edits.
7. Interrupted append keeps the previous revision readable and is repaired by
   the next writer; immutable reports/runs cannot be overwritten.
8. Empty/unsupported/oversized audio and escaping stream/media/profiles fail
   before registration; audio is stored before it can be linked.
9. Preview writes nothing; export registers a manifest retrievable through
   `resolve_media`, is deterministic for identical content, and `rebind_manifest`
   refuses a different source revision.
10. The shared synthetic fixture bundle round-trips byte-for-byte unchanged.

Additional real smoke (synthetic LeRobot dataset produced by the Milestone 3
generator, not real robot data):

```text
12 episodes listed; first: 316 state + 316 action samples, 7 channels,
1 camera segment 0.0–10.533 s, gripper available, calibration unknown.
Approved annotation export: status eligible, 1 included record, manifest reload OK.
```

## Adapter bugs found and fixed during hardening

- `lerobot_v3._fill_timestamps` read `stream["sample_id"]` (nonexistent) instead
  of the stream name, raising `KeyError` on every native episode load.
- `lerobot_v3.load_bundle` re-hashed the data shard on every call because
  `setdefault` eagerly evaluated `sha256_file`.
- `collector_csv` computed its time origin from already-nulled sample
  timestamps, so every `t_s` became `null`.

Regression tests cover all three.

## Design decisions worth knowing

- A semantic annotation edit invalidates a prior approval: the edited revision
  is stored as `unreviewed` with `reviewer: null`. Re-approval is a subsequent
  save with unchanged content. This prevents silent re-approval of edited text.
- Instruction wording edits increment `instruction_revision`; the pipeline owns
  that counter, not the client.
- Export IDs and manifest media IDs are deterministic from episode, purpose,
  source revision, and exact included/excluded revisions. Re-exporting unchanged
  content reuses the same manifest; editing creates a new one and the old
  manifest remains readable.
- Exports are manifests of selected revisions and references. `robot_action_candidate`
  returns a blocked eligibility report and never a fabricated native dataset.
- Audio limit is 25 MiB; accepted base types are `audio/webm`, `audio/ogg`,
  `audio/mp4`, `audio/wav` (parameters preserved). Stored names derive from
  generated IDs, never client filenames.
- Unknown episode duration blocks approved timed annotations (video-only case).

## Not tested / limitations

- No smoke against the pinned public dataset (`sreetz-nv/so101_real_manual`) was
  run here; it requires network/Hugging Face access and decoded video checks.
- Video files are treated as declared media with hashes/availability; no frame
  decoding or camera/state synchronization is claimed.
- The collector adapter is validated against an inspected CSV shape only. If
  Janhavi's producer emits a different layout, a real sample is required before
  claiming compatibility.
- Calibration, tracker error, and physical joint-limit semantics remain unknown
  or deferred; they belong to later review/validation work.
- Concurrent multi-process writers are unsupported by design (single-writer
  filesystem store); stale writes fail safely within one process.
