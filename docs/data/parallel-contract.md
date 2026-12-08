# Frozen boundary for the four parallel milestones

Status: implementation specification `rebot.parallel/1`, not implemented code. Freeze this document and the [shared fixture](parallel-v1.fixture.json) in the same baseline commit before launching workers.

This is the concrete first-release projection of [the shared contract](data-contract.md), not an official LeRobot format. Conceptual semantics still apply; use the exact names/signatures here when broader design notes differ. Changes require integrator approval and updated fixtures for all workers.

## Ownership and dependency rule

- Milestone 1 owns `01_data_pipeline/**`: source adapters, storage, export.
- Milestone 2 owns `02_episode_review/**`: local HTTP application, static browser UI, audio capture.
- Milestone 3 owns `03_validation_harness/**`: validation engine, legacy bridge, fixture harness.
- Milestone 4 owns `04_vla_harness/**`: task-plan/mock-policy interface.
- The integrator alone edits root dependency/configuration files, shared docs/fixtures, and CI. Milestone 2 owns real-service integration tests inside `02_episode_review/integration_tests/` after merge; it may import but not edit siblings there.

Workers exchange **plain JSON-compatible Python dictionaries**, not custom classes imported from another worker. Each can start with the shared fixture and test doubles. Only the application composition root connects real implementations after merge.

Numbered folders are ownership boundaries, not Python package names. Put importable packages inside them: `01_data_pipeline/data_pipeline/`, `02_episode_review/episode_review/`, `03_validation_harness/data_checker/`, `04_vla_harness/vla_harness/`. Each worker creates `run_tests.py` in its numbered root; it adds only that root to sys.path and runs unittest discovery in its `tests/`.

For production composition only, `02_episode_review/run.py` resolves repository-relative sibling roots and adds those roots to sys.path before importing public services. No editable install/root packaging change is required. Never use a numbered directory as a Python identifier.

Milestone 2 has independent development and final composed-demo stages. Only its independent suite prohibits sibling imports; its explicit integration runner must use actual implementations. A pending real-service/browser check means the visual demo is not done. This is part of Milestone 2, not a fifth milestone.

Do not copy another worker's implementation into your folder. A missing sibling is an explicit unavailable feature, not permission to return fabricated success.

## Fixed first-release stack

- Python 3.13 and existing numerical/Parquet dependencies for source data.
- Built-in `unittest` for Python tests; no new test framework required.
- Milestone 2: FastAPI local service, Uvicorn launcher, vanilla HTML/CSS/JavaScript; no React, npm build, database server, or separate frontend service.
- Milestone 2 owns `02_episode_review/requirements.txt` with tested FastAPI/Uvicorn/httpx/python-multipart versions. The integrator later reconciles root dependencies; other workers do not edit them.
- No model downloads, cloud services, ROS dependency, transcription model, or robot connection.

FastAPI testing/file-response/upload docs and MDN recording docs were checked during spec preparation:

- https://fastapi.tiangolo.com/tutorial/testing/
- https://fastapi.tiangolo.com/advanced/custom-response/
- https://fastapi.tiangolo.com/tutorial/request-files/
- https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder

Workers must check current docs for APIs they introduce and record actual tested versions. A chosen stack is not proof that it is installed here.

## JSON rules

Use UTF-8, finite numeric values, explicit nulls, and stable string IDs. Reject unsupported `schema_version`. Serialize with non-finite numbers forbidden.

Source NaN/inf values cannot be silently repaired or lost: project numeric samples use null at that position plus a `quality_events` entry naming the source sample/field and original token. The checker treats that event/null as invalid data. The same applies to an invalid timestamp.

Each quality event has `stream`, `sample_id`, `field` (for example `values[0]` or `t_s`), `kind="nonfinite"`, and `raw_value` (`NaN`, `inf`, or `-inf`). Unknown or invalid non-numeric tokens may use kind `invalid_token` with the original string.

Safe envelope validation belongs to Milestone 1; **scientific validity of sample values/shapes belongs to Milestone 3**. Preserve malformed/ragged source rows for diagnosis instead of dropping them or accepting them as clean.

## EpisodeBundle

Required keys are demonstrated in `episode_bundle` in the shared fixture:

- `schema_version`: `rebot.parallel/1`.
- `episode_key`: opaque URL-safe ID, stable for source ID/revision/episode identity; not a filesystem path.
- `source`: `source_id`, immutable `revision`, `kind`, `population`, `permissions`, and `hashes`.
  - Kinds: `lerobot`, `collector_csv`, `simulation_export`, `video_only`, `fixture`.
  - Populations: `physical`, `simulation`, `synthetic_fixture`, `mixed`, `unknown`.
  - Permissions: `unverified`, `permitted`, `restricted`. Availability does not establish redistribution permission.
- `episode_index`: integer or null; `duration_s`, `fps`: positive finite number or null.
- `task`: `task_id`, `instruction_id`, `instruction_revision`, `text`, `native_task_index`, `provenance`; unknown references are null.
- `outcome`: `success`, `failure`, or `unknown`.
- `streams`: dictionary keyed by `state`, `action`, and/or `leader`; absent means absent, not zero-valued.
- `cameras`: list of media segment descriptors.
- `capabilities`: dictionary of declared available/missing/unknown capabilities; preserve evidence limitations.
- `quality_events`: list of source-quality observations, including non-finite source tokens.

Each numeric stream has `names`, per-channel `units`, `semantics`, `clock_id`, `population`, `nominal_rate_hz` (positive finite number/null), and `samples`. Semantics are `measured_position`, `commanded_position`, `relative_leader_position`, or `unknown`. Do not infer them from feature names alone.

Timing-gap expectations use the stream's nominal_rate_hz, never the camera's FPS for heterogeneous collector/simulation streams. With unknown rate, still check finite/order/repeated times but mark rate-based gap/drop metrics unavailable. Simulation provenance follows the [simulation contract](simulation-interface-contract.md).

Each sample has `sample_id`, `frame_index` (integer/null), `t_s` (finite/null), `values` (list), and `source_ref` (file ID and original row). Extra source-clock nanoseconds are preserved as **integer strings**, not rounded floats. Samples retain source order.

Each camera has `camera_id`, `media_id`, `segment_start_s`, `segment_end_s`, `availability` (`available`, `missing`, `unknown`), and `mapping` (`verified`, `metadata_only`, `unknown`). It also has declared `width`, `height`, `fps`, `has_audio` where known.

For the first version, UI episode time maps to `segment_start_s + episode_time_s` at unit playback rate. Unknown mapping disables linked precision claims. Metadata-only mapping is usable for labeled playback but is not proof of sensor synchronization. Media end is exclusive. Non-unit/drifting mappings return `unsupported_time_mapping` rather than invent a conversion.

Media descriptors contain no arbitrary local paths. Milestone 1 resolves `media_id` to a registered path within an allowed source/workspace root.

## WorkspaceRecord and revisions

Envelope: `schema_version`, `kind`, `record_id`, `revision`, `episode_key`, `payload`.

Kinds: `annotation`, `finding_review`, `error_event`, `validation_report`, `harness_run`.

Conceptual `annotation_id` = envelope `record_id`; `annotation_revision` = envelope `revision`. Do not create a conflicting second revision counter.

For annotations, payload requires:

- `annotation_kind`: `instruction`, `action_segment`, `narration`, `note`.
- `interval`: `{start_s, end_s}` or null for a whole-episode instruction.
- `text`; `phase` (phase tag or null); `meaning` (`intended`, `observed`, or null).
- `outcome`: `success`, `failure`, `unknown`.
- `task_id`, `instruction_id`, `instruction_revision`; these are semantic references, not the record's own revision.
- `audio_ref`: media ID or null; `capture_context`: `post_hoc` or `during_collection`.
- `review_state`: `unreviewed`, `approved`, `rejected`; `author`; `reviewer` (string/null).
- `plan_step_ref`: null or exact plan/plan revision/step reference.

Every bounded interval obeys `0 <= start_s < end_s <= duration_s`. Unknown duration blocks timed approval until the interval can be bounded. Creation is unreviewed. Changes to content, interval, audio, semantic binding, phase, meaning, or outcome force the new revision to unreviewed. A separate subsequent save may approve unchanged content with a nonempty reviewer.

For instruction annotations only, a wording edit also increments the semantic instruction_revision for that instruction_id; pipeline owns this increment. Source bundle task text/revision is immutable. Approved manual paraphrases may therefore differ from the publisher's instruction, but retain the same task/source reference. Harness binding compares prompt/semantic revision to the selected approved record, not by requiring equality with the original publisher wording.

Finding-review payload: finding/report reference, decision (`accepted`, `needs_review`, `rejected`), author, note. Error-event payload: category, code, interval or point, evidence references, description, suspected cause separately, confirmation (`proposed`, `confirmed`, `rejected`, `inconclusive`), author, and optional recovery reference.

Validation reports and harness runs are immutable evidence payloads; new runs use new record IDs. Do not overwrite them in place.

## Milestone 1: public Python boundary

Implement `data_pipeline.service.PipelineService(workspace_root, sources)`.

`workspace_root` is a Path/string. `sources` is a list of registration dicts: `source_id`, `kind`, `root`, `revision`, `population`, `permissions`, `profile` (string/null). Paths are local startup configuration, never arbitrary browser inputs.

Exact methods, all returning dicts/lists unless stated:

```python
list_episodes() -> list[dict]  # episode_key, source_id, task_text, duration_s, outcome
get_episode(episode_key: str) -> dict  # EpisodeBundle
get_records(episode_key: str) -> list[dict]  # latest WorkspaceRecord per ID
save_record(kind: str, record_id: str, episode_key: str,
            payload: dict, expected_revision: int) -> dict  # new WorkspaceRecord
put_audio(episode_key: str, content: bytes, content_type: str) -> dict
resolve_media(media_id: str) -> dict  # path, content_type; internal service use only
preview_export(episode_key: str, purpose: str) -> dict
export_episode(episode_key: str, purpose: str) -> dict
reopen_export(export_id: str) -> dict
```

New record uses expected revision 0 and returns revision 1; updates require current latest revision and return +1. Concurrent stale writes fail without modifying prior data.

`put_audio` returns `media_id`, `content_type`, and `byte_length` after durable storage. Limit 25 MiB; empty/unsupported/oversized uploads fail. It does not invent a measured duration; optional recorder duration remains a separately declared observation.

Accepted base MIME types: audio/webm, audio/ogg, audio/mp4, audio/wav; parameters such as codecs may be retained. Derive stored names from generated IDs, not client filenames. These checks validate allowed upload structure, not that speech content or duration has been independently verified.

Export purposes initially supported: `annotation_only`, `failure_analysis`. `robot_action_candidate` returns an eligibility report with explicit unmet requirements, **not a fabricated native dataset**.

Export result: `schema_version`, `export_id`, `purpose`, `episode_key`, `included_records` (exact IDs/revisions), `excluded_records` (IDs/reasons), `source_ref`, `simulation_ref` (bundle simulation object or null), `asset_refs`, `limitations`, `eligibility`, `manifest_media_id`, and `manifest_path` (local service use only). Register the manifest as a generated workspace media asset so the UI can retrieve it through the media route.

Exact nested shapes:

- included_records: `[{kind,record_id,revision},...]`.
- excluded_records: `[{kind,record_id,revision,reasons:[{code,message},...]},...]`.
- source_ref: the bundle's source object, without local paths.
- asset_refs: `[{media_id,role,availability},...]`, role is source_video/annotation_audio/manifest.
- limitations: `[{code,message},...]`.
- eligibility: `{status:"eligible"|"blocked"|"undecided",purpose,reasons:[{code,message},...],robot_action_candidate:false}`. First release never sets the final flag true; model-ready/native conversion is deferred.

`preview_export` has the same selection/eligibility fields but null export ID/manifest references and writes nothing. Annotation-only export includes approved annotation revisions, their permitted local audio references, and source references; does not copy third-party source footage. Failure-analysis export also includes relevant reviewed errors/evidence, with unknown/rejected states visible. Keep unreviewed/contradictory positive labels excluded with reasons.

Annotation-only exports also link associated immutable validation reports and mock harness runs as evidence, never expert targets. `reopen_export` resolves a registered export ID, not a browser-supplied path, and returns `{manifest,records,assets}` for the exact archived record revisions selected at export. Assets report IDs/availability. Reopening does not change active annotations or silently rebind a different source revision.

Domain failures use built-in `ValueError` with first argument a dict: `code`, `message`, `details`. Codes include `not_found`, `invalid_record`, `revision_conflict`, `unsupported_version`, `unsafe_path`, `unsupported_media`, `payload_too_large`, `unavailable`, `unsupported_export`. This avoids needing a sibling's exception class during parallel work.

## Milestone 3: pure validation boundary

Implement:

```python
data_checker.validation.validate_episode(bundle: dict, config: dict | None = None) -> dict
```

No filesystem access, source loading, source mutation, network, or UI import in this function. Camera existence observations come from the bundle; actual decoding is outside this pure checker.

Default config: required checks `schema`, `finite`, `timing`; `gap_factor=1.5`; physical checks disabled. Config may supply a `run_id`; otherwise derive a stable ID from canonical input/config without including wall-clock timing.

Canonical hashing must normalize invalid direct-call tokens deterministically before hashing so NaN/inf diagnosis does not crash during run-ID generation. Do not mutate the input. With no numeric streams, finite/timing are skipped and default aggregate is incomplete; with a declared present but empty stream, schema reports the defect. One sample cannot establish timing; four valid samples can, without any minimum one-second rule.

Return `schema_version`, `run_id`, `episode_key`, `integrity_status`, `outcome`, `training_eligibility`, `checks`. Always `training_eligibility="undecided"` in this release.

Each check entry: `check_id`, `required`, `state` (`evaluated`, `skipped`, `error`), `severity` (`pass`, `warn`, `fail`, or null), `reason`, `metrics`, and `findings`.

Each finding: `code`, `message`, `stream` (string/null), `sample_ids`, `interval` (object/null), `measured`, `threshold`. Use JSON-finite values/null.

Include `unit` (string/null) when a measurement/threshold is numeric. Metrics are named JSON-finite quantities with units in their keys or values, not unlabeled angular values shared with the gripper.

Aggregate: any evaluated fail → fail; otherwise evaluated warning → warn; otherwise a required skipped/error check → incomplete; otherwise pass. Always expose coverage/errors separately. Never infer successful task outcome.

Emit all seven check IDs: `schema`, `finite`, `timing`, `media_presence`, `joint_limits`, `motion`, `tracking`. Unsupported physical checks are skipped with null severity and explicit prerequisite reason.

Also implement `data_checker.validation.run_fault_suite(bundle: dict, config: dict | None = None) -> dict`. It validates a baseline and three independent deep-copied perturbations using the same validate_episode, without writing source files.

Return `schema_version`, `run_id`, `episode_key`, `test_mode="controlled_faults"`, `baseline_report`, `cases`, `summary`, `training_eligible=false`.

Each case has `case_id`, `expected_code`, `injected_sample_ids`, `observed_codes`, `outcome` (`detected`, `missed`, `skipped`, `error`), `reason`, and actual `report` or null. Summary counts eligible/detected/missed/skipped/errors.

Required cases: duplicate a valid timestamp (`timing.non_monotonic`), replace a finite action value with null plus a NaN quality event (`finite.invalid_action`), truncate a compatible action vector (`schema.invalid_shape`). Match the expected code and affected injected sample, not an unrelated pre-existing finding. Missing prerequisites skip honestly. Public baseline flags are not ground-truth corruption labels.

## Milestone 4: pure harness boundary

Implement:

```python
vla_harness.service.run_harness(
    request: dict, bundle: dict | None = None, annotations: list[dict] | None = None
) -> dict
```

Request: `schema_version`, `run_id`, `mode` (only `mock` accepted), `prompt`, `task_id`, `instruction_ref` (record ID/revision plus instruction ID/revision, or null), and optional explicit `fixture_action_profile`.

If instruction_ref is supplied, require exact approved annotation revision/text from `annotations` and matching source/task context. If null, permit standalone mock planning but never claim demonstration approval.

Return: `schema_version`, `run_id`, `episode_key` (or null), `mode="mock"`, `instruction_ref`, `plan`, `action_validation`, `mock_action` (or null), `execution_allowed=false`, `blockers`.

`plan` follows `rebot.task-plan/0.1`; no scene grounding means `needs_grounding`, no generated coordinates. First release supports a small **declared deterministic template adapter**, not general LLM inference.

Set plan request_id to request.run_id, plan_id to `<run_id>-plan`, plan_revision to 1, and producer_ref to `{kind:"deterministic_template",revision:"template-v1"}`. Preserve original_prompt. Plan instruction_ref contains the semantic instruction_id/instruction_revision or null; the run's full instruction_ref additionally preserves the annotation record ID/revision.

Explicit fixture_action_profile may define names, units, bounds, values, and separate gripper. It is only for rejection tests/mock output; absent means no mock action, not an invented zero vector. Mock output can never become expert supervision or authorize execution.

Exact profile keys: `fixture=true`, `representation="joint_position"`, `names`, `units` (`rad` or `deg` per joint), `bounds` (list of `[lower,upper]`), `values`, and `gripper` (`kind="gap"`, `unit="m"`, `value`, `bounds=[lower,upper]`). The profile example in the shared fixture is an opt-in test input, not attached to the default harness request.

`action_validation` is `{state:"skipped"|"valid"|"rejected", reasons:[{code,message},...]}`. Well-formed requests with invalid scientific action values return a rejected mock run, not a guessed/corrected action. Malformed envelopes use the domain error shape.

For a valid explicitly supplied profile, mock_action is a deep copy of that fixture profile. For skipped/rejected profiles it is null. Never include NaN/inf in output evidence to explain an invalid action; name its field and reason instead.

Use the same ValueError error shape for malformed envelopes. Unsupported/ambiguous prompt or absent grounding yields a valid blocked run rather than an exception or guessed motion.

## Milestone 2: composition and HTTP boundary

Implement `episode_review.app.create_app(pipeline, validator=None, harness=None, fault_runner=None)` for dependency injection. Tests pass local fakes implementing the exact boundaries. Production imports real siblings only at composition time. Missing validator/harness/fault runner → explicit 503 for that feature; never silently substitute fakes.

Launcher `--demo` mode requires the actual pipeline, validator, fault runner, harness, selected pinned public source, and both registered camera files. Otherwise fail startup with an actionable error. This is not a substitute for real browser playback/microphone acceptance; partial development mode without --demo remains available.

Routes:

- `GET /api/episodes` → episode summaries.
- `GET /api/episodes/{key}` → EpisodeBundle.
- `GET /api/episodes/{key}/records` → latest records.
- `PUT /api/episodes/{key}/records/{kind}/{id}` with `{payload, expected_revision}` → saved record.
- `POST /api/episodes/{key}/audio` multipart `file` → stored audio reference.
- `GET /api/media/{media_id}` → registered media bytes, including seeking/range behavior verified on target browser.
- `POST /api/episodes/{key}/validate` with `{config}` → report; persist as immutable validation_report through the pipeline.
- `POST /api/episodes/{key}/fault-tests` with `{config}` → actual controlled experiment on deep copies. The UI labels/downloads this as injected-copy evidence, not cleaned or original data.
- `POST /api/episodes/{key}/export-preview` with `{purpose}` → preview.
- `POST /api/episodes/{key}/exports` with `{purpose}` → result.
- `GET /api/exports/{export_id}` → reopened `{manifest,records,assets}`; sanitize nested manifest_path.
- `POST /api/episodes/{key}/harness` with request dict → harness run, persisted as immutable harness_run.

Plain successful response = boundary result, no extra success envelope. Do not JSON-expose resolved filesystem paths: set export `manifest_path` to null in HTTP responses and use manifest_media_id for retrieval. Error response = `{error:{code,message,details}}`.

HTTP mapping: not_found 404; revision_conflict 409; payload_too_large 413; unsafe_path 403; unavailable 503; other malformed/unsupported inputs 422. Unexpected errors return sanitized 500 while logging details locally.

Serve UI and API same-origin on loopback, default `127.0.0.1:8765`. Reject unapproved Origin/Host on state-changing routes; do not enable wildcard CORS or arbitrary path browsing. Upload only audio within the size/type constraints.

## Parallel test and integration policy

- All workers read the same immutable fixture and protocol; only tests may generate modified copies.
- Each worker puts tests under its numbered root's `tests/`, imports no sibling to pass its independent suite, and runs `python <numbered-root>/run_tests.py`. The runner discovers `test_*.py`, propagates failures, and lists actual skips.
- Record actual passes/failures/skips, not just a successful exit string.
- Contract mocks are permitted in isolated tests, never in production by silent fallback.
- After merge, Milestone 2 completes its actual-service integration runner and visual checklist; the integrator reviews/runs these and resolves shared/root changes. Four green isolated suites do not establish end-to-end success.
- A presentation-ready release requires the actual public-data visual acceptance in Milestone 2. Synthetic-only, missing-service, or unplayed-video results remain blocked, not complete.
- Do not edit shared docs/fixtures, root requirements, or sibling files from a worker branch. Report needed changes in that worker's handoff.
