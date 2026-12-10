# Inside the review application

The [component guide](../readme.md) covers running the workbench.
This package contains the HTTP app and browser assets; production dependency
loading lives one level up in [`run.py`](../run.py).

## HTTP layer: `app.py`

[`create_app`](app.py) accepts a pipeline plus optional validator, harness, and
fault-runner callables. The package
[`__init__.py`](__init__.py) re-exports it with `ApiError`.

The top-level helpers in `app.py` fall into a few groups:

- **Request protection:** Host/Origin checks, bounded JSON reads, safe IDs,
  upload type checks, and audio body limiting.
- **Error translation:** structured domain failures become the documented HTTP
  codes; unexpected exceptions are logged locally with sanitized responses.
- **Service-result checks:** `_validate_validation_report`,
  `_validate_fault_suite`, and `_validate_harness_run` check result structure
  and binding before the UI can treat it as valid evidence.
- **Media responses:** registered files use byte-range responses and safe
  response media types. Browser input cannot select a raw filesystem path.
- **Export responses:** `_scrub_export` removes local manifest paths, including
  paths nested in returned manifests.

Routes load bundles through the pipeline and pass them to the injected service.
Validation and harness routes persist immutable records; the controlled-fault
route returns its experiment without overwriting a saved recording report.
The generic record route cannot be used to forge a validation report or mock run.

## Frontend structure

[`static/index.html`](static/index.html) defines the controls and semantic page
sections. IDs connect the HTML to JavaScript and the source-level tests, so
renaming a control also needs caller/test changes.

[`static/styles.css`](static/styles.css) defines the responsive layout and theme
tokens. Trace rendering reads those tokens rather than maintaining a separate
palette. Visual requirements are in [`design.md`](../../design.md).

[`static/app.js`](static/app.js) is organized around one state object and named
operations:

- `requestJson` and `API` contain HTTP access.
- `loadEpisodes`/`loadEpisode` select data and reset episode-specific state.
- `renderAll` coordinates metadata, records, findings, and panel rendering.
- `loadCamera`, playback/seek handlers, and `drawTraces` share episode time.
- Instruction/label draft helpers compare editable content with saved records.
- Audio helpers capture, finalize, listen, restore a previous clip, and release
  tracks on cancellation or navigation.
- Save/conflict helpers publish revisions or retain drafts for recovery.
- Validation, fault, export, and harness handlers render actual service results.
- Navigation/event helpers coordinate unsaved changes and UI actions.

`window.createApp` starts the app once after DOM readiness. It does not request
microphone access merely because the page opened.

## State that is easy to get wrong

`episodeTime` is relative to the selected episode, not the beginning of a shared
video file. Camera segment offsets matter even when both cameras are available.

`loadGeneration` prevents responses for an earlier selection from replacing
current state. `audioGeneration` separately invalidates recorder callbacks.
When adding an asynchronous operation, check the selected episode/generation
before changing a panel or saved-record list.

Drafts and durable records are different. A conflict is not permission to
discard the draft, and an upload is not a saved annotation until its record save
succeeds. Re-recording/discarding must preserve an existing linked clip when
the replacement fails.

## Tests

API and startup tests live in [`tests/`](../tests/). Real-service assertions live
in [`integration_tests/test_demo_pipeline.py`](../integration_tests/test_demo_pipeline.py).
The optional frontend probe is
[`scripts/tests/browser_handlers.js`](../../scripts/tests/browser_handlers.js).

Use [the development guide](../../docs/development.md) for test commands and
the [browser checklist](../tests/browser-checklist.md) for actual playback and
microphone checks. Automated API tests cannot establish device behavior.
