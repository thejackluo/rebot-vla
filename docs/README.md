# Documentation

These documents define the implementation and handoff; they do not claim the proposed tools already run.

## Start here

1. [Architecture](architecture.md): scope, four components, and team boundaries.
2. [Progress](planning/progress.md): immediate build order, acceptance gates, blockers, and run log.
3. [Data contract](data/data-contract.md): common episode, finding, annotation, and run records.
4. [Implementation stories](planning/roadmap.md): code-review findings, R00–R17 priorities/dependencies, acceptance tests, and release gates. Start here before assigning implementation work.

## Layout

```text
docs/
  README.md
  architecture.md
  data/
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
  planning/
    progress.md
    roadmap.md
    demo-and-evidence.md
    design-decisions.md
    team-handoffs.md
```

## Shared contracts and source context

- [Data contract](data/data-contract.md)
- [Natural-language task output contract](data/task-interface-contract.md)
- [LeRobot recording, video, and annotation contract](data/lerobot-interface-contract.md)
- [Architecture and scope](architecture.md)
- [Repository inspection and ReBot integration](data/repository-integration.md)
- [Selected public dataset and verified metadata](data/dataset-profile.md)

## Components

Implementation areas, each with a local specification:

- [Data pipeline](../01_data_pipeline/SPEC.md): adapters, record storage, and export; upstream collector handoff.
- [Episode review workbench](../02_episode_review/SPEC.md): video/traces, manual text/audio labels, and task-error review together.
- [Recording validation](../03_validation_harness/SPEC.md): preserve existing checker and extend its validation harness.
- [VLA/language harness](../04_vla_harness/SPEC.md): offline/mock testing and future task decomposition.

The following are detailed feature designs, not additional standalone applications:

- [Episode reviewer](components/episode-reviewer.md)
- [Recording validation harness](components/validation-harness.md)
- [Audio recording and action labels](components/audio-labeling.md)
- [Error analysis and collection feedback](components/error-analysis.md)
- [Training export and policy-team handoff](components/training-export.md)
- [VLA harness and future language-to-motion stages](components/vla-harness.md)

See the [ownership index](components/README.md). Local specs define implementation scope and acceptance; shared field semantics live only in the contracts. Framework-specific implementation is not claimed.

## Planning

- [Execution gates, blockers, and progress log](planning/progress.md)
- [Implementation stories and Spring 2027 roadmap](planning/roadmap.md)
- [Demo and presentation evidence](planning/demo-and-evidence.md)
- [Design choices to review with Jack](planning/design-decisions.md)
- [Team scope and handoffs](planning/team-handoffs.md)

## Status vocabulary

- **Specified:** a written design exists; implementation is not claimed.
- **Implemented, unvalidated:** code exists but the acceptance test has not passed.
- **Validated:** a named test/run, input revision, configuration, and saved result support the claim.
- **Blocked:** record the exact unmet dependency and next action.
- **Deferred:** intentionally outside the current delivery.

For provenance, distinguish **locally inspected source**, **user-supplied description**, and **runtime observation**. Source comments and tests that exist are not the same as tests that were run.

## Maintenance

Update the progress tracker after each work session. Put measurements in a run-specific evidence folder, then link them from the tracker. Update component specifications when an interface changes. Do not quietly replace a failed run with a successful one or replace a proposed decision with an allegedly agreed team standard.
