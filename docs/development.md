# Working on the code

Use this guide when changing a module or checking a bug. Installation and the
first run are covered by the [root readme](../readme.md).

## Find the relevant code

- [Pipeline internals](../01_data_pipeline/data_pipeline/readme.md): records,
  service methods, workspace recovery, and export snapshots.
- [Adapter internals](../01_data_pipeline/data_pipeline/adapters/readme.md):
  source formats, profiles, clocks, and media registration.
- [Review internals](../02_episode_review/episode_review/readme.md): routes,
  request checks, frontend state, playback, and audio.
- [Validation internals](../03_validation_harness/data_checker/readme.md):
  checks, controlled faults, fixture audit, and the legacy bridge.
- [Mock harness internals](../04_vla_harness/vla_harness/readme.md): templates,
  approval binding, plan/action checks, and extension boundaries.
- [End-to-end walkthrough](code-walkthrough.md): follow one user operation
  across components.

These cover first-party application code. Ignored arm/collector snapshots are
reference material, not application dependencies or code maintained here.

## Launchers and command-line entry points

The small `setup`, `download_dataset`, and `run_browser` scripts in
[`scripts/`](../scripts/readme.md) select a shared bootstrap:
[`_launcher.cmd`](../scripts/_launcher.cmd) on Windows or
[`_launcher.sh`](../scripts/_launcher.sh) on Unix. The `.command` files provide
macOS entry points to the same shell path.

[`manage.py`](../scripts/manage.py) holds the actual logic:

- `environment_python`, `require_environment`, and `setup` select/create the
  isolated interpreter and install/check dependencies.
- `local_path` resolves launcher options relative to the repository.
- `prepare_dataset` first checks a local copy, optionally downloads, and publishes
  a pending registration only when the returned readiness report succeeds.
  Invalid JSON or a non-object report is an actionable error; it does not
  replace a working configuration.
- `assert_port_available` refuses to take over another process's port.
- `preflight_browser` checks services and registered episode/media paths.
- `wait_for_server` probes loopback HTTP readiness without proxying it.
- `run_browser` starts the child, opens the browser when requested, and cleans up
  its own process through `stop_server`.
- `parser`/`main` handle arguments, environment re-entry, and user-facing errors.

Component entry points are [`pipeline/run.py`](../01_data_pipeline/run.py),
[`review/run.py`](../02_episode_review/run.py), the
[legacy checker](../03_validation_harness/check_episodes.py), and
[`harness/run.py`](../04_vla_harness/run.py). Each owns command-line I/O;
reusable services should not start servers or download data on import.

## Run the independent suites

From the repository root in the project environment:

```sh
python 01_data_pipeline/run_tests.py
python 02_episode_review/run_tests.py
python 03_validation_harness/run_tests.py
python 04_vla_harness/run_tests.py
python scripts/run_tests.py
```

On Windows without activation, replace `python` with
`.\.venv\Scripts\python.exe`; on Unix use `.venv/bin/python`.

Each runner discovers `test_*.py` within its own component. Run components in
separate processes: their test packages have the same `tests` name and are not
intended to be merged into one root-level discovery session.

For a focused pipeline test, run from `01_data_pipeline/` with the project
interpreter:

```sh
python -m unittest tests.test_workspace -v
```

Negative tests intentionally produce some errors/logs. The final summary and
exit status distinguish a tested rejection from a suite failure.

## What each test file covers

### Pipeline

- `test_adapter_collector.py`: independent rates, clocks, partial capabilities,
  and malformed CSV values.
- `test_adapter_fixture_video.py`: explicit fixtures and video-only descriptors.
- `test_adapter_lerobot.py`: selected rows, shared shards, metadata, and units.
- `test_adapter_simulation.py`: simulation provenance, population, and clocks.
- `test_workspace.py`: revisions, immutability, assets, and interrupted tails.
- `test_service_records.py`: payload rules, approval lifecycle, and stale writes.
- `test_exports.py`: selection, exclusion reasons, archived revisions, and binding.
- `test_cli.py`: commands, errors, preparation, and import isolation.
- `support.py`: generated inputs and domain-error assertions.

### Review

- `test_api.py`: routes, result shapes, error mapping, uploads, media, and guards.
- `test_composition.py`: configuration, sibling imports, and startup behavior.
- `test_design.py`: HTML structure, theme consistency, and required controls.
- `fakes.py`: local service doubles, not a production fallback.
- `integration_tests/test_demo_pipeline.py`: actual public-source/service round trips.
- Empty package `__init__.py` files support discovery; the application
  `__init__.py` exposes its public factory.

### Validation

- `test_validation.py`: normal reports, invalid samples, fixture audit, and
  an optional previously generated CLI report.
- `test_validation_edges.py`: malformed configuration/bundles and JSON stability.
- `test_legacy_bridge_edges.py`: selectors, missing/null cells, and source order.
- `test_timing_rates.py`: heterogeneous rates, unknown rates, and clock resets.
- `test_fault_suite.py`: detection matching, skips, determinism, and unchanged input.

The optional local-report check may skip on a fresh checkout. A skip is not a
claim that the report-generation command ran.

### Mock harness and launchers

Harness `test_templates.py` tests exact bindings and supported prompts;
`test_validation.py` checks request/plan graphs; `test_mock_actions.py` checks
fixture profiles; `test_cli.py` checks saved evidence and overwrite protection.
`support.py` builds test input.

Launcher `test_manage.py` mocks installation/download/startup and checks failure
handling. Its optional `browser_handlers.js` probe exercises frontend handlers;
`browser_signals.js` checks strict numeric plotting, name/unit/clock grouping,
gap handling, nearest-sample readouts, and unchanged source semantics.
These run when Node is already available; Node is not an application prerequisite.

## Integration and device checks

After preparing the real dataset, use a new disposable workspace:

```sh
python 02_episode_review/run_integration_tests.py --sources local_data/so101-sources.json --workspace local_results/new-integration-workspace --evidence-dir local_results/new-integration-evidence
```

[`run_integration_tests.py`](../02_episode_review/run_integration_tests.py)
configures the real services and checks input/workspace prerequisites. It is
not an excuse to overwrite an existing review workspace.

Use the [browser checklist](../02_episode_review/tests/browser-checklist.md) for
actual decoding, bounded seeking, camera switching, and microphone behavior.
API bytes and mock recording callbacks cannot establish those device results.

## A small-bug workflow

1. Reproduce the issue with a tiny temporary fixture, not original recordings.
2. Add a regression that fails for the observed reason.
3. Make the smallest fix consistent with the public interface.
4. Run the component suite and affected integrations; record skips and checks not run.
5. Update the guide where a caller needs to understand changed behavior.

Examples from the documentation review: record-tail repair must not discard
complete JSON, partial UTF-8 at EOF must not hide earlier records, and dataset
preparation must reject a non-object report without a traceback or config loss.
Those fixes have regression tests; this pass is not a claim of a complete audit.

## Documenting changes

Use lowercase Markdown filenames. Explain the operation, why a surprising check
exists, input/output meaning, and failure recovery. Link to the exact interface
instead of copying a second schema. Keep current behavior separate from
proposals and historical run notes.

Commit bug fixes and their tests together; keep unrelated documentation changes
in separate commits. Never infer experiment dates from reconstructed Git dates.
