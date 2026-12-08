# Component ownership and local specs

The repository has four implementation areas:

- [`data_pipeline/SPEC.md`](../../data_pipeline/SPEC.md): ingestion, shared records/workspace storage, and export; includes the future `data-collect` handoff.
- [`episode_review/SPEC.md`](../../episode_review/SPEC.md): one review workbench combining video/traces, manual text, audio recording, and human error review.
- [`data_checker/SPEC.md`](../../data_checker/SPEC.md): existing checks plus isolated validation fixtures/reports.
- [`vla_harness/SPEC.md`](../../vla_harness/SPEC.md): offline/mock policy interfaces and future language-to-task/controller stages.

The folders currently contain specifications; only the pre-existing checker contains executable tools. They are not four working applications.

## Avoid duplicate designs

Local `SPEC.md` files define implementation scope, operations, milestones, and acceptance evidence. The documents in this folder retain the detailed feature designs:

- [Reviewer](episode-reviewer.md), [audio/action labels](audio-labeling.md), and [error analysis](error-analysis.md) feed the single review workbench.
- [Validation design](validation-harness.md) belongs to `data_checker/`.
- [Training export](training-export.md) belongs to `data_pipeline/`.
- [VLA design](vla-harness.md) belongs to `vla_harness/`.

Shared fields/time/ID semantics remain in the [shared contracts](../data/data-contract.md), not repeated in component-specific schemas. Planning remains under [`docs/planning/`](../planning/).
