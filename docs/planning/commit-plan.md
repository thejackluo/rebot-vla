# Proposed commit and integration plan

No git commits, staging, branches, or worktrees are created by this document. Review the currently modified/untracked files before applying any step. Do not discard user work or use broad staging that includes private collector data.

## Baseline preparation

### C0 — `chore: organize numbered component directories`

If the current folder moves are not committed yet, review them separately: preserve the existing checker/scripts/fixtures and move ownership to `01_`–`04_`; keep `00_data-collect` as external private upstream material, not a new public submodule by accident.

Stage only reviewed rename/configuration changes. Inspect `.gitignore`, generated reports, local audio/data, nested `.git`, and source permissions. Do not `git add .` or include `00_data-collect`, arm snapshots, personal recordings, or third-party media automatically.

This is an organizational checkpoint, not an implementation milestone.

### C1 — `docs: freeze four parallel milestone contracts`

Include the four files under `docs/milestones/`, their dispatch README, updated protocol/JSON fixture, simulation input contract, SPEC.md pointers, and reviewed indexes/plans. Freeze the final version containing public-demo integration, fault_runner, reopen_export, and per-stream rates; do not launch from the earlier incomplete boundary.

Checks before committing: relative links, JSON syntax, exactly four milestone-N files, valid public signatures, non-overlapping ownership, and numbered-directory/package distinction.

Record this commit SHA as the **common launch baseline**. Each of four worker branches/worktrees starts here. Do not start from different partially edited directories.

Suggested branch names: `impl/m1-data-pipeline`, `impl/m2-episode-review`, `impl/m3-validation`, `impl/m4-vla-harness`.

## Parallel component commits

These are suggested reviewable chunks, not rigid counts. Every commit touches only its assigned numbered root; actual tests/failures/skips accompany implementation.

### Milestone 1 branch

1. `feat(pipeline): add frozen records and source adapters` — native/collector/simulation/fixture/video boundaries plus offline fixtures.
2. `feat(pipeline): persist revisioned records and audio safely` — conflicts, approvals, interrupted saves, path checks.
3. `feat(pipeline): export reopen and prepare public demo inputs` — evidence/exclusions/CLI, actual pinned-source registration/media verification, DEMO_INPUT and HANDOFF.

### Milestone 2 branch

1. `feat(review): add injected local API and source viewer` — factory, frozen endpoints, test doubles, playback/trace state.
2. `feat(review): add revision-aware labels and audio capture` — editor, recording lifecycle, error review, endpoint/browser tests.
3. `feat(review): connect export and mock-run panels` — exact boundaries, graceful unavailable features, launcher/dependencies/HANDOFF.
4. After sibling merge: `test(review): complete actual public pipeline demo` — real-service runner, controlled-fault UI, export reopening, --demo readiness, browser/device acceptance, DEMO.md. This completes Milestone 2 rather than creating another milestone.

### Milestone 3 branch

1. `test(validation): characterize invalid and short input cases` — independent regression fixtures and failing expectations.
2. `fix(validation): add finite preflight and explicit coverage` — pure core, required-check aggregation, no inferred eligibility.
3. `feat(validation): bridge legacy CLI and expose controlled fault runs` — actual run_fault_suite boundary, heterogeneous-clock tests, reports/HANDOFF.

### Milestone 4 branch

1. `feat(harness): validate instruction bindings and task plans` — template adapter, graph/grounding rejection tests.
2. `feat(harness): validate explicit mock actions and log runs` — no silent zeros/execution, CLI, test runner/HANDOFF.

## Integration order after all can test independently

Prefer review/merge of component changes over arbitrary mixed cherry-picks. Choose one strategy; do not merge and then cherry-pick the same commits again.

1. Integrate Milestone 1 and Milestone 3 public boundaries; run both suites with each still independently importable.
2. Integrate Milestone 4; test approved instruction → blocked mock run using real pipeline records.
3. Integrate Milestone 2; compose actual services, install its reviewed local dependencies, and exercise the end-to-end workflow.

Merge order does not constrain parallel implementation start. Shared signatures/fixture already let workers proceed.

## Integrator-only final commits

### C2 — `build: reconcile component startup and dependencies`

Review test-proven local requirements, update root dependency/environment files coherently, and verify numbered-root composition. Do not silently change public interfaces to mask one worker's nonconformance.

### C3 — `test: verify composed review validation and mock pipeline`

Review/run Milestone 2's composed tests and actual browser/device evidence; add root CI only as needed. Run four independent suites plus real source → validate → annotate/approve/reload → controlled faults → bound mock plan → export/reopen. Milestone 2 writes component-local integration code; the integrator owns shared/root fixes.

Failures, skipped prerequisites, and source/media permissions stay visible. Do not test robot motion or publish private samples.

### C4 — `docs: publish verified demo and limitations`

Update README/commands, progress, actual results, and backup demo references. Remove placeholder claims only after their real checks pass. Record which first-release features remain blocked.

C2–C4 are finishing commits/release acceptance, not a fifth implementation milestone.

## Stop conditions

- A worker needs another root/shared contract changed → pause that change and request integrator review.
- A fixture passes but actual adapter/media fails → keep the incompatibility explicit; no fake demo substitution.
- Unexpected user changes appear → inspect/coordinate, never reset or overwrite them.
- Ownership collision or duplicated source registry/store → fix before merging.
- A checkpoint or hardware task starts consuming the release budget → defer it; it is outside the four first-release assignments.
