# Documentation

These documents define the implementation and handoff; they do not claim the proposed tools already run.

## Start here

1. [Four parallel milestones](milestones/README.md): authoritative worker assignments and copyable launch prompt.
2. [Frozen parallel boundary](data/parallel-contract.md) and [fixture](data/parallel-v1.fixture.json): exact signatures/JSON shared by all workers.
3. [Commit plan](planning/commit-plan.md): shared baseline, separate worker branches, integration order.
4. [Progress](planning/progress.md): actual completion/evidence.

Give each implementation agent its one milestone and required shared reading, not the entire historical design archive. The [architecture](architecture.md), conceptual contracts, and [story catalog](planning/roadmap.md) remain background.

## Layout

```text
docs/
  README.md
  architecture.md
  data/
    parallel-contract.md
    parallel-v1.fixture.json
    simulation-interface-contract.md
    data-contract.md
    task-interface-contract.md
    lerobot-interface-contract.md
    dataset-profile.md
    repository-integration.md
  components/
    README.md
    episode-reviewer.md
    validation-harness.md
    audio-labeling.md
    error-analysis.md
    training-export.md
    vla-harness.md
  milestones/
    README.md
    milestone-1-data-pipeline.md
    milestone-2-episode-review.md
    milestone-3-validation-harness.md
    milestone-4-vla-harness.md
  planning/
    progress.md
    roadmap.md
    demo-and-evidence.md
    design-decisions.md
    team-handoffs.md
    commit-plan.md
```

## Shared contracts and source context

- [Data contract](data/data-contract.md)
- [Natural-language task output contract](data/task-interface-contract.md)
- [LeRobot recording, video, and annotation contract](data/lerobot-interface-contract.md)
- [Simulation inputs and simulation-clock contract](data/simulation-interface-contract.md)
- [Architecture and scope](architecture.md)
- [Repository inspection and ReBot integration](data/repository-integration.md)
- [Selected public dataset and verified metadata](data/dataset-profile.md)

## Components

Exactly four authoritative implementation milestones:

- [Milestone 1 — Data pipeline](milestones/milestone-1-data-pipeline.md): adapters, workspace, export, collector handoff.
- [Milestone 2 — Episode review](milestones/milestone-2-episode-review.md): local API/UI, manual labels/audio/error review.
- [Milestone 3 — Validation harness](milestones/milestone-3-validation-harness.md): pure checks, fault tests, legacy bridge.
- [Milestone 4 — VLA harness](milestones/milestone-4-vla-harness.md): task templates, approved bindings, mock actions.

The following are detailed feature designs, not additional standalone applications:

- [Episode reviewer](components/episode-reviewer.md)
- [Recording validation harness](components/validation-harness.md)
- [Audio recording and action labels](components/audio-labeling.md)
- [Error analysis and collection feedback](components/error-analysis.md)
- [Training export and policy-team handoff](components/training-export.md)
- [VLA harness and future language-to-motion stages](components/vla-harness.md)

See the [ownership index](components/README.md). Component-local SPEC.md files are navigation-only pointers, not separate implementation assignments. First-release exact interfaces live in the parallel boundary; conceptual contracts explain semantics.

## Planning

- [Execution gates, blockers, and progress log](planning/progress.md)
- [Implementation stories and Spring 2027 roadmap](planning/roadmap.md)
- [Demo and presentation evidence](planning/demo-and-evidence.md)
- [Design choices to review with Jack](planning/design-decisions.md)
- [Team scope and handoffs](planning/team-handoffs.md)
- [Commit and merge plan](planning/commit-plan.md)

## Status vocabulary

- **Specified:** a written design exists; implementation is not claimed.
- **Implemented, unvalidated:** code exists but the acceptance test has not passed.
- **Validated:** a named test/run, input revision, configuration, and saved result support the claim.
- **Blocked:** record the exact unmet dependency and next action.
- **Deferred:** intentionally outside the current delivery.

For provenance, distinguish **locally inspected source**, **user-supplied description**, and **runtime observation**. Source comments and tests that exist are not the same as tests that were run.

## Maintenance

Update the progress tracker after each work session. Put measurements in a run-specific evidence folder, then link them from the tracker. Update component specifications when an interface changes. Do not quietly replace a failed run with a successful one or replace a proposed decision with an allegedly agreed team standard.
