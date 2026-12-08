# Documentation

These documents define the implementation and handoff; they do not claim the proposed tools already run.

## Start here

1. [Architecture](architecture.md): scope, four components, and team boundaries.
2. [Progress](progress.md): immediate build order, acceptance gates, blockers, and run log.
3. [Data contract](data-contract.md): common episode, finding, annotation, and run records.

## Component specifications

- [Episode reviewer](episode-reviewer.md)
- [Validation harness](validation-harness.md)
- [Audio recording and video labels](audio-labeling.md)
- [Offline VLA harness foundation](vla-harness.md)

## Integration and delivery

- [Repository inspection and ReBot integration](repository-integration.md)
- [Demo and evidence packet](demo-and-evidence.md)
- [Spring 2027 roadmap](roadmap.md)

## Status vocabulary

- **Specified:** a written design exists; implementation is not claimed.
- **Implemented, unvalidated:** code exists but the acceptance test has not passed.
- **Validated:** a named test/run, input revision, configuration, and saved result support the claim.
- **Blocked:** record the exact unmet dependency and next action.
- **Deferred:** intentionally outside the current delivery.

For provenance, distinguish **locally inspected source**, **user-supplied description**, and **runtime observation**. Source comments and tests that exist are not the same as tests that were run.

## Maintenance

Update the progress tracker after each work session. Put measurements in a run-specific evidence folder, then link them from the tracker. Update component specifications when an interface changes. Do not quietly replace a failed run with a successful one or replace a proposed decision with an allegedly agreed team standard.
