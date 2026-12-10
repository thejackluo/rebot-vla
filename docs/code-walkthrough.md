# A guided tour of the code

This guide follows common operations through the implementation. Read
[the architecture](architecture.md) first for the overall layout, or start with
the operation you want to change. Paths below are relative to the repository root.

## 1. Starting the application

The double-click and shell entry points in [`scripts/`](../scripts/readme.md)
forward to [`scripts/manage.py`](../scripts/manage.py). That orchestrator chooses
the local environment, prepares or verifies the dataset registration, launches
the server, and waits for HTTP readiness before opening the browser.

The server entry point is
[`02_episode_review/run.py`](../02_episode_review/run.py):

1. `load_sources` reads and validates the source registration list.
2. `resolve_sibling_roots` finds the numbered component directories relative to
   the checkout, rather than the current working directory.
3. `compose` imports the pipeline, validator, fault runner, and mock harness.
   `_import_from_root` checks the imported file's location so a stale module
   from another checkout cannot be used silently.
4. The pipeline indexes source summaries. In demo mode,
   `_validate_demo_source` checks for a physical episode with at least two
   available, nonempty registered camera files.
5. `create_app` receives the composed services and registers routes.

The optional-service behavior matters when developing one component: review can
remain available with an explicit 503 for a missing feature. Demo mode instead
requires the real services. Neither mode silently substitutes test doubles.

## 2. Opening an episode

In [`app.js`](../02_episode_review/episode_review/static/app.js), `loadEpisodes`
loads the navigation list, and `loadEpisode` requests the bundle and records for
the selected key.

The HTTP routes in
[`app.py`](../02_episode_review/episode_review/app.py) call
`PipelineService.list_episodes`, `get_episode`, and `get_records`. In
[`service.py`](../01_data_pipeline/data_pipeline/service.py), the service maps
the episode key to its adapter and calls `load_bundle`.

Each adapter has different source details but returns the same bundle shape:
task/source metadata, numeric streams, cameras, capabilities, and quality events.
For example, the native adapter reads the selected Parquet rows and preserves
episode offsets into shared video files. It does not assume one MP4 per episode.

Media is requested by registered ID. `resolve_media` finds a workspace asset or
an adapter-owned source descriptor. The HTTP layer serves bytes without letting
the browser choose an arbitrary path.

## 3. Mapping time and rendering traces

The frontend's playhead is episode-relative. `loadCamera`,
`syncVideoToEpisode`, and `seekEpisode` translate it into the selected camera's
segment using:

```text
video time = segment_start_s + episode time
```

Playback is bounded by the declared segment and episode duration. Unknown or
unsupported mapping is visible rather than being presented as precise
synchronization.

`drawTraces` draws the named stream channels using the units supplied by the
adapter. Each channel has its own vertical scale. A normalized gripper value
is not an arm angle, and similar-looking curves do not prove comparable
command/measurement semantics.

The browser's selected episode, camera, playhead, and unsaved drafts are local
UI state. Saved annotations and review decisions live in the workspace.
Request generation checks prevent late responses from an old episode from
overwriting the current selection.

## 4. Saving and approving a label

Follow this path:

```text
saveInstruction / saveLabel
  -> saveRecord
  -> PUT /api/episodes/{key}/records/{kind}/{record_id}
  -> PipelineService.save_record
  -> records.py payload validation
  -> WorkspaceStore.save
```

The save includes `expected_revision`: 0 for creation, otherwise the revision
the editor last read. Both the service and store reject stale revisions.
The API maps that conflict to 409; `handleSaveError` keeps the draft for review.

[`records.py`](../01_data_pipeline/data_pipeline/records.py) validates annotation
kind, intervals, review fields, semantic references, and JSON values.
`PipelineService._prepare_payload` handles approval invalidation and instruction
wording revisions. Approval is a separate save after editing, not a property
that can be carried silently onto new content.

[`workspace.py`](../01_data_pipeline/data_pipeline/workspace.py) appends the new
record to `records/<episode_key>.jsonl`, flushes it, and returns a copy.
Readers retain the previous readable history after an interrupted final append.
The lock protects operations within a process; the workspace does not support
multiple writer processes.

For voice notes, `saveLabel` uploads the audio first and links the returned media
ID. `put_audio` checks type/size and stores an asset before the annotation can
refer to it. Failed capture or upload must not masquerade as a saved clip.

## 5. Running recording checks

The frontend's `runValidation` calls the episode validation route. The API
loads the actual bundle and passes it to
[`validate_episode`](../03_validation_harness/data_checker/validation.py).

The validator:

1. Normalizes configuration and records unknown required checks.
2. Builds stream views and an index of source quality events.
3. Runs schema, finite-value, timing, and media-declaration checks; emits explicit
   skipped entries for the three deferred physical checks.
4. Converts check exceptions into error entries.
5. Aggregates integrity status and coverage while preserving the separate outcome.
6. Returns a finite-JSON report with training eligibility still undecided.

The API validates the report's shape and episode binding, then saves it as an
immutable `validation_report`. New runs need new IDs; existing evidence is not
updated in place.

`run_fault_suite` is a different operation. It records a baseline, deep-copies
the bundle for each injection, and compares expected code/sample pairs against
new findings. The endpoint returns that experiment; it does not rewrite source
files or persist the suite as an ordinary validation report.

## 6. Turning an instruction into a mock plan

`submitHarness` sends a request referencing the selected approved instruction.
The API loads the bundle and current records, then calls
[`run_harness`](../04_vla_harness/vla_harness/service.py).

The service validates the request/context and resolves the exact instruction
binding. It then uses
[`task_plans.py`](../04_vla_harness/vla_harness/task_plans.py) to build a supported
template, validates the graph, and checks an optional fixture action profile.

Binding uses exact prompt equality even though template lookup normalizes case
and punctuation. Otherwise the output could incorrectly appear linked to
reviewed text. Recognized plans still need scene grounding and remain
non-executable. The API checks that result and saves an immutable `harness_run`.

## 7. Exporting and reopening review work

[`exports.py`](../01_data_pipeline/data_pipeline/exports.py) contains the shared
selection path for preview and export:

1. `select_records` includes approved annotations and purpose-appropriate
   evidence, attaching reasons to exclusions.
2. `build_export` adds source identity, asset references, limitations, and
   eligibility. Preview stops without writing anything.
3. A saved export embeds copies of the selected record revisions in a JSON
   manifest registered as a workspace asset.
4. `reopen_export` finds that manifest by export ID and returns its archived
   records plus current asset availability.

Reopening does not replace old labels with the latest workspace revisions.
It also does not make unavailable source footage portable: an export is a
manifest with references, not a media archive. The HTTP layer removes local
manifest paths from browser-visible responses.

## Finding the right tests

- Adapter loading and selected rows: `01_data_pipeline/tests/test_adapter_*.py`.
- Revisions and interrupted writes: `01_data_pipeline/tests/test_workspace.py`
  and `test_service_records.py`.
- Export snapshots: `01_data_pipeline/tests/test_exports.py`.
- HTTP behavior: `02_episode_review/tests/test_api.py`.
- Startup and sibling imports: `02_episode_review/tests/test_composition.py`.
- Real-service round trips: `02_episode_review/integration_tests/test_demo_pipeline.py`.
- Integrity, malformed data, and timing: `03_validation_harness/tests/`.
- Instruction bindings and action rejection: `04_vla_harness/tests/`.
- Launcher behavior and optional frontend probes: `scripts/tests/`.

Run the commands in the [root test section](../readme.md#3-run-the-automated-tests).
Use temporary or new disposable workspaces for experiments. Do not run fault
injection or the synthetic generator against original recordings.
