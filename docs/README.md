# Documentation

These documents define the implementation and handoff; they do not claim the proposed tools already run.

## Start here

1. [Architecture](architecture.md): scope, four components, and team boundaries.
2. [Progress](planning/progress.md): immediate build order, acceptance gates, blockers, and run log.
3. [Data contract](data-contract.md): common episode, finding, annotation, and run records.

## Layout

```text
docs/
  README.md
  architecture.md
  data-contract.md
  task-interface-contract.md
  lerobot-interface-contract.md
  repository-integration.md
  team-handoffs.md
  components/
    episode-reviewer.md
    validation-harness.md
    audio-labeling.md
    error-analysis.md
    training-export.md
    vla-harness.md
  planning/
    progress.md
    roadmap.md
    demo-and-evidence.md
```

## Shared contracts and context (docs root)

- [Data contract](data-contract.md)
- [Natural-language task output contract](task-interface-contract.md)
- [LeRobot recording, video, and annotation contract](lerobot-interface-contract.md)
- [Architecture and scope](architecture.md)
- [Repository inspection and ReBot integration](repository-integration.md)
- [Team scope and handoffs](team-handoffs.md)

## Components

- [Episode reviewer](components/episode-reviewer.md)
- [Recording validation harness](components/validation-harness.md)
- [Audio recording and action labels](components/audio-labeling.md)
- [Error analysis and collection feedback](components/error-analysis.md)
- [Training export and policy-team handoff](components/training-export.md)
- [VLA harness and future language-to-motion stages](components/vla-harness.md)

Error analysis and training export are shared capabilities of the four core tools, not two extra standalone applications.

## Planning

- [Execution gates, blockers, and progress log](planning/progress.md)
- [Spring 2027 roadmap](planning/roadmap.md)
- [Demo and presentation evidence](planning/demo-and-evidence.md)

## Status vocabulary

- **Specified:** a written design exists; implementation is not claimed.
- **Implemented, unvalidated:** code exists but the acceptance test has not passed.
- **Validated:** a named test/run, input revision, configuration, and saved result support the claim.
- **Blocked:** record the exact unmet dependency and next action.
- **Deferred:** intentionally outside the current delivery.

For provenance, distinguish **locally inspected source**, **user-supplied description**, and **runtime observation**. Source comments and tests that exist are not the same as tests that were run.

## Maintenance

Update the progress tracker after each work session. Put measurements in a run-specific evidence folder, then link them from the tracker. Update component specifications when an interface changes. Do not quietly replace a failed run with a successful one or replace a proposed decision with an allegedly agreed team standard.
