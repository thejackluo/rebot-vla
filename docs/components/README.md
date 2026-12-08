# Component design reference index

The repository has four implementation areas. Their local SPEC.md files now only point to [the four authoritative milestones](../milestones/README.md):

- [`01_data_pipeline/SPEC.md`](../../01_data_pipeline/SPEC.md): ingestion, shared records/workspace storage, and export; includes the future `data-collect` handoff.
- [`02_episode_review/SPEC.md`](../../02_episode_review/SPEC.md): one review workbench combining video/traces, manual text, audio recording, and human error review.
- [`03_validation_harness/SPEC.md`](../../03_validation_harness/SPEC.md): existing checks plus isolated validation fixtures/reports.
- [`04_vla_harness/SPEC.md`](../../04_vla_harness/SPEC.md): offline/mock policy interfaces and future language-to-task/controller stages.

The folders currently contain specifications; only the pre-existing checker contains executable tools. They are not four working applications.

## Avoid duplicate designs

Milestone files define implementation scope/files/tests; the [frozen boundary](../data/parallel-contract.md) fixes public shapes/signatures. The documents in this folder retain optional detailed feature rationale, not six extra applications:

- [Reviewer](episode-reviewer.md), [audio/action labels](audio-labeling.md), and [error analysis](error-analysis.md) feed the single review workbench.
- [Validation design](validation-harness.md) belongs to `03_validation_harness/`.
- [Training export](training-export.md) belongs to `01_data_pipeline/`.
- [VLA design](vla-harness.md) belongs to `04_vla_harness/`.

Shared fields/time/ID semantics remain in the [shared contracts](../data/data-contract.md), not repeated in component-specific schemas. Planning remains under [`docs/planning/`](../planning/).
