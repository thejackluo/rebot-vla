# Project status and open checks

The four components are implemented and connected in the local workbench.
This page separates earlier recorded runtime results from checks that still
need a person, a different machine, or a real team export.

## What works in the current code

- The pipeline reads supported sources and stores revisioned annotations/audio
  outside the recordings.
- The browser displays camera segments and traces, saves labels/reviews, runs
  checks and controlled faults, requests mock plans, and exports/reopens evidence.
- The reusable validator checks schema, finite values, timing, and declared
  media availability. Physical checks remain explicitly skipped.
- The mock harness binds approved instructions and builds two deterministic
  plans. No result enables execution.
- Setup, dataset, and browser launch scripts are included.

Start with the [component guides](../readme.md) or
[code walkthrough](../code-walkthrough.md).

## Recorded verification before this documentation update

The December 8 integration notes report:

- Pipeline suite: 63 tests.
- Review suite: 41 tests at the composed-integration stage.
- Validation suite: 54 tests, with one local-evidence skip in the fresh setup.
- Mock harness suite: 100 tests.
- Launcher suite: 29 tests.
- Real public-source integration: six passing tests using the actual sibling
  services and pinned ten-episode source.

These are historical run counts, not a promise that every later checkout has
the same number of tests. Later source-level design tests are also present.
Rerun the [documented test commands](../../readme.md#3-run-the-automated-tests)
for the checkout you are changing.

The real-service run covered both camera files/ranges, label revisions and
conflicts, controlled-copy defects, exact instruction binding, unchanged source
hashes, and export reopening after an edit. A separate launcher browser check
played selected public video and persisted a test note.

References:

- [Review demo results](../../02_episode_review/demo.md#6-actual-acceptance-results)
- [Launcher verification](../../scripts/readme.md#verification-on-december-8-2026)
- [Sanitized integration evidence](../../02_episode_review/demo-evidence/readme.md)
- [Pipeline test notes](../../01_data_pipeline/handoff.md)
- [Validation test notes](../../03_validation_harness/handoff.md)
- [Mock harness test notes](../../04_vla_harness/handoff.md)

## Still needs verification

- Complete target-browser playback/seek/camera-switch testing, beyond the
  selected playback already recorded.
- Actual microphone permission, record/stop/listen/discard/re-record, and track
  release on the target device.
- Native macOS/Linux setup, download, and launch. POSIX wrappers were exercised
  using a shell on Windows, not a native installation.
- Confirmed public-data use/redistribution conditions and original-checker
  attribution/reuse permission.
- A representative permitted export from Janhavi's actual collector, including
  channel mapping, clocks, calibration, task labels, and any camera alignment.
- An actual simulator-produced export if simulation interoperability is claimed.

Use the [browser checklist](../../02_episode_review/tests/browser-checklist.md)
and keep private audio, source footage, and team code out of commits.

## Deliberately not implemented

Real-model inference, training, calibrated physical integrity checks, precise
sensor synchronization, native action-dataset conversion, and hardware
execution are not current capabilities. Unknown outcomes and undecided
training eligibility must remain visible.

The [milestones](../milestones/readme.md) describe the tooling goals; the
[roadmap](roadmap.md) covers later research. Earlier plans, failed probes, and
development observations remain in [the development log](development-log.md).

## Documentation maintenance

The documentation cleanup replaces navigation-only specs with component
readmes, lowercases Markdown filenames, explains the code paths, and keeps
milestone goals separate from historical test reports. It does not by itself
verify playback, microphone behavior, or new model/hardware capabilities.

December 9 verification used the local Windows `.venv` and all five
`run_tests.py` commands after the follow-up fixes: pipeline 66 passed, review
47 passed, validation 53 passed plus one expected skip, mock harness 100 passed,
and launchers 30 passed. Total: **296 passed, one skipped, no failures**. The public-data
integration suite and browser/device checks were not rerun in this pass.

Documentation checks covered lowercase filenames, local link targets,
case-sensitive path spelling, heading links, and whitespace across 51 Markdown
files. Optional links into ignored arm/collector reference checkouts were
excluded from portable-link validation.

The follow-up adds package-level code references and a
[development/test guide](../development.md). Its bounded bug review reproduced
and fixed:

- Loss of a complete final JSON record without a newline on the next save.
- Unreadable earlier history when an interrupted append ended inside a UTF-8
  character; invalid UTF-8 before the final line now remains an explicit error.
- A launcher traceback for valid JSON that was not a preparation-report object.
  The old configuration stays intact and pending registration files are cleaned up.

Regression tests failed before the fixes and pass with them. This is not a
complete audit or a guarantee that no other bugs remain.
The [VLA roadmap](vla-roadmap.md) documents the proposed model baseline,
evaluation, simulation, and later tuning decisions; no model was installed or run.

When recording a new result, include the command, checkout/input revision,
environment, passes/failures/skips, and evidence location. Do not infer work
sessions or experiment dates from reconstructed Git timestamps.
