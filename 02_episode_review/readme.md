# Episode review workbench

This is the local browser application for watching recordings, inspecting robot
traces, writing labels, and reviewing recording problems. It uses the pipeline
for storage, the validator for checks, and the mock harness for task plans.
It never controls a robot.

## Start the workbench

Complete the [setup and dataset steps](../readme.md) first. From the repository root:

```sh
python 02_episode_review/run.py --sources local_data/so101-sources.json --workspace local_results/review-workspace --demo --port 8765
```

Open `http://127.0.0.1:8765` and keep the terminal running. Stop with `Ctrl+C`.
The [launch scripts](../scripts/readme.md) perform the same startup checks and
open the browser for you.

`--demo` requires the real pipeline, validator, fault runner, mock harness, and a
physical episode with at least two available, nonempty camera files. Without
`--demo`, missing optional services remain visible as unavailable features.
The pipeline is always required; there is no production fallback to fake data.

## A typical review

1. Select an episode and camera. Check the source identity, time mapping, and
   channel units before interpreting the traces.
2. Run recording checks and inspect both findings and skipped checks.
3. Save a whole-task instruction or select an interval and write an action label.
   Voice notes are optional; text-only labeling works without a microphone.
4. Save the draft, then approve its unchanged content. Editing it requires review again.
5. Preview an export to see included revisions and exclusion reasons. Save and
   reopen the export when you need a fixed snapshot.

The controlled-fault panel deliberately changes copies of the episode bundle.
Its detections are test results, not evidence that the original recording is
corrupt. The mock-plan panel uses the exact approved instruction revision and
returns a non-executable symbolic plan.

The [demo guide](demo.md) provides a longer walkthrough and recorded limitations.

## Code map

- [`run.py`](run.py) is the composition root: it loads source configuration,
  locates the sibling services, and starts the local server.
- [`app.py`](episode_review/app.py) creates HTTP routes through
  `create_app(pipeline, validator=None, harness=None, fault_runner=None)`.
  Dependencies are passed in so API tests can use small local doubles.
- [`index.html`](episode_review/static/index.html) defines the workbench controls.
- [`app.js`](episode_review/static/app.js) manages episode selection, playback,
  drafts, audio capture, API calls, and rendering.
- [`styles.css`](episode_review/static/styles.css) supplies layout and shared
  chart colors. The visual rules live in [`design.md`](../design.md).

## Following a save through the code

In `app.js`, `saveInstruction` and `saveLabel` build payloads and call
`saveRecord`. The request includes `expected_revision`. The record route checks
the request shape and calls `pipeline.save_record`; the browser then replaces
its local saved record with the returned revision.

A 409 response means the saved record has changed since the draft was loaded.
The browser keeps the draft and offers reload/review instead of silently
overwriting the newer revision. Episode loads and long-running requests use
generation checks so an old response cannot replace a newer episode selection.

Playback uses episode-relative time. `loadCamera`, `seekEpisode`, and
`syncVideoToEpisode` map that time into the camera's declared video segment and
keep playback inside its bounds. Metadata-based mapping is not proof that the
camera and robot clocks are synchronized.

The signal panel explains unverified source semantics instead of repeating
`unknown` beside every channel. Select one channel or compare all channels;
solid observation and dashed action curves share an axis only when name, unit,
and declared clock agree. Numeric axes, a shared playhead, editor-interval
shading, click-to-seek, and exact nearby-sample readouts support inspection.
Missing values, index/rate gaps, and backwards time break the line rather than
being visually repaired.

**One data contract** shows source provenance, stream counts/rates/units, and
all registered episode summaries, and downloads the normalized bundle JSON.
**Why these checks?** connects the supplied report's learning points to checks;
the [research cross-reference](../docs/research-to-checks.md) explains the
distinction from exact journal citations and calibrated image overlays.

Audio follows a separate lifecycle: start, stop, finalize, listen, and discard.
The browser releases microphone tracks when capture ends or navigation cancels
it. A clip is uploaded before an annotation links to its media ID. There is no
transcription or automatic speech-to-video alignment.

## API organization

All episode routes begin with `/api/episodes/{episode_key}`:

- `GET /api/episodes` lists episodes; `GET /api/episodes/{episode_key}` loads one.
- `GET /records` and `PUT /records/{kind}/{record_id}` read and save review work.
- `POST /audio` stores an optional voice clip.
- `POST /validate` creates an immutable validation report.
- `POST /fault-tests` runs the controlled-copy experiment.
- `POST /harness` creates an immutable mock run.
- `POST /export-preview` and `POST /exports` preview and save a manifest.

`GET /api/media/{media_id}` serves registered media, including byte-range reads.
`GET /api/exports/{export_id}` reopens an archived export. The browser sends IDs,
not arbitrary filesystem paths; local export paths are scrubbed from responses.

The server is loopback-only. Host checks protect reads, Origin checks protect
writes, and request/upload limits bound incoming data. These protections are not
a replacement for authentication on a public deployment: do not expose this
development application to the internet.

## Tests

```sh
python 02_episode_review/run_tests.py
```

The independent suite uses local doubles and does not need the downloaded dataset.
For the real-service suite, use a new disposable workspace:

```sh
python 02_episode_review/run_integration_tests.py --sources local_data/so101-sources.json --workspace local_results/integration-workspace --evidence-dir local_results/integration-evidence
```

Integration tests verify storage, checks, bindings, media bytes, and export round
trips. Browser decoding and microphone behavior still need device checks; see
the [browser checklist](tests/browser-checklist.md).

- [Code walkthrough](../docs/code-walkthrough.md)
- [HTTP and frontend internals](episode_review/readme.md)
- [Milestone goals and acceptance checks](../docs/milestones/milestone-2-episode-review.md)
- [Earlier test notes](handoff.md)
