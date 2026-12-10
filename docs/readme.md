# Documentation

Start with the [project readme](../readme.md) to install the tools and open the
workbench. This directory explains the implementation, data formats, and work
that remains.

## Understand the code

- [Architecture](architecture.md): component responsibilities and data flow.
- [Code walkthrough](code-walkthrough.md): follow startup, label saves, validation,
  mock plans, and exports through the actual functions.
- [Development guide](development.md): package-level references, test-file map,
  launchers, and a workflow for reproducing small bugs.
- [Research-to-check connections](research-to-checks.md): how the supplied semester
  report's learning points relate to integrity checks and visual evidence.
- [Data pipeline](../01_data_pipeline/readme.md): adapters, storage, and exports.
- [Episode review](../02_episode_review/readme.md): the local API and browser code.
- [Recording validation](../03_validation_harness/readme.md): integrity checks,
  controlled faults, and the original reporting tools.
- [Mock task harness](../04_vla_harness/readme.md): instruction binding and
  deterministic plans.
- [Launch scripts](../scripts/readme.md): setup, dataset preparation, and startup.

## Run and check the workflow

- [Review demo](../02_episode_review/demo.md)
- [Public dataset preparation](../01_data_pipeline/demo-input.md)
- [Browser and microphone checklist](../02_episode_review/tests/browser-checklist.md)
- [Milestones](milestones/readme.md): goals, working features, and acceptance checks.
- [Current progress](planning/progress.md): recorded results and open checks.
- [Demo evidence checklist](planning/demo-and-evidence.md)

## Look up a format

The [service and JSON contract](data/parallel-contract.md) describes the exact
interfaces used by the four components. The
[shared fixture](data/parallel-v1.fixture.json) is a small synthetic example.
The filename `parallel-contract.md` reflects the original development layout;
it is still the current interface reference.

More detailed references:

- [Data and annotation concepts](data/data-contract.md)
- [Task plans and grounding](data/task-interface-contract.md)
- [LeRobot and collector inputs](data/lerobot-interface-contract.md)
- [Simulation exports](data/simulation-interface-contract.md)
- [Public dataset profile](data/dataset-profile.md)
- [Team repository integration](data/repository-integration.md)

These distinguish implemented interfaces from proposed future formats. They
are project conventions, not official dataset standards or training approval.

## Design and planning notes

[Feature design notes](components/readme.md) explain the rationale behind the
reviewer, audio labels, error review, and export decisions.
[Design decisions](planning/design-decisions.md),
[team handoffs](planning/team-handoffs.md), and the
[roadmap](planning/roadmap.md) cover unresolved interfaces and future work.
For model work specifically, read the [VLA roadmap](planning/vla-roadmap.md):
offline baseline first, then evaluation, simulation, and any justified tuning.
The [research direction](planning/research-direction.md) captures the refined
"what makes a good demonstration" question, the diffusion-policy baseline, and
data-augmentation thinking that came out of the Fall 2026 research journal.

Component `handoff.md` files retain earlier test reports. They describe the
checkout and environment at the time of those runs, so some pending items were
resolved by later integration. Use the current readmes and progress page first.

## Keeping these docs useful

Markdown filenames are lowercase. Each component's `readme.md` is its starting
page; detailed formats stay in `docs/data/` rather than being copied into every
guide.

When behavior changes, update the relevant guide and tests together. Record
which command, input revision, and environment supported a test claim. Keep
unrun browser/device checks and unknown permissions explicit.
