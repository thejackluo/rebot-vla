# Four parallel implementation milestones

These are the **only four authoritative implementation assignments** for the first release:

1. [milestone-1-data-pipeline.md](milestone-1-data-pipeline.md) → `01_data_pipeline/**`
2. [milestone-2-episode-review.md](milestone-2-episode-review.md) → `02_episode_review/**`
3. [milestone-3-validation-harness.md](milestone-3-validation-harness.md) → `03_validation_harness/**`
4. [milestone-4-vla-harness.md](milestone-4-vla-harness.md) → `04_vla_harness/**`

Numbers identify ownership, not a requirement to finish one before starting the next. All four workers can begin from the same frozen baseline using the [shared protocol](../data/parallel-contract.md) and [synthetic protocol fixture](../data/parallel-v1.fixture.json).

## Before starting four DeepSeek sessions

1. Review/freeze the protocol, fixture, four assignments, and numbered-folder reorganization in one common baseline. See the [commit plan](../planning/commit-plan.md).
2. Give each worker a separate branch/worktree based on that exact commit. Do not let four agents edit the same checkout.
3. Assign one milestone file and its allowed numbered root to each worker.
4. Keep shared docs, root dependencies, and integration tests under a single integrator.
5. Workers test with local doubles/fixture copies; they do not wait for sibling code or silently substitute production fakes.

No agents are launched by preparing these files. The repository is still at specification stage except for the existing checker.

## Copyable worker prompt

Use once per worker, replacing N and the filename:

> Implement only docs/milestones/milestone-N-component-name.md. Read that file, docs/data/parallel-contract.md, and docs/data/parallel-v1.fixture.json first. Follow the exact public signatures and wire fields. Edit only your assigned numbered component root. Do not edit shared/root/sibling/private files, do not launch other agents, and do not invent unseen integration behavior. Start against the frozen fixture and local test doubles. Run your component's run_tests.py, save actual results/skips in HANDOFF.md, and make small scoped commits. If a contract is insufficient, report the exact proposed change instead of silently changing it. Do not claim model, microphone, video, hardware, or end-to-end tests that were not run.

Required additional source reading is listed in the relevant milestone; do not send the entire historical spec archive as another backlog.

## Common done rule

Each worker provides implementation, independent passing tests, explicit unresolved checks, and a HANDOFF.md. Its isolated tests must not need another worker's implementation.

The integrated release additionally needs:

- Real pipeline + checker + UI + mock harness composed at exact public boundaries.
- One real pinned episode displayed with honest media/check limitations.
- Manual label save/reload/approval and annotation export/reopen.
- Optional microphone capture checked on the actual machine, not just API mocks.
- A mock task plan linked to a reviewed instruction, visibly blocked on grounding.
- No source modification, private-data publication, fake training eligibility, or robot motion.

Integration is a release gate, **not a fifth milestone** and not a reason to launch a fifth feature implementation agent.

## Scope discipline

First-release native robot-action conversion, real-model inference, fine-tuning, advanced physical metrics, and prompt-to-joint execution are deferred. Their interface/eligibility/blocker paths are included; their research implementations are not.

The old [R-story catalog](../planning/roadmap.md) records rationale and future work. If it conflicts with the frozen first-release assignment, the milestone/protocol wins. Amend the protocol only through the integrator and rerun affected suites.
