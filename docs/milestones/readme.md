# Four parallel implementation milestones

These are the **only four authoritative implementation assignments** for the first release:

1. [milestone-1-data-pipeline.md](milestone-1-data-pipeline.md) → `01_data_pipeline/**`
2. [milestone-2-episode-review.md](milestone-2-episode-review.md) → `02_episode_review/**`
3. [milestone-3-validation-harness.md](milestone-3-validation-harness.md) → `03_validation_harness/**`
4. [milestone-4-vla-harness.md](milestone-4-vla-harness.md) → `04_vla_harness/**`

Numbers identify ownership, not a requirement to finish one before starting the next. All four workers can begin from the same frozen baseline using the [shared protocol](../data/parallel-contract.md) and [synthetic protocol fixture](../data/parallel-v1.fixture.json).

## Before starting four DeepSeek sessions

1. Review/freeze the protocol, fixture, four assignments, and numbered-folder reorganization in one common baseline. The common baseline and the four implementation branches were completed; see [progress](../planning/progress.md).
2. Give each worker a separate branch/worktree based on that exact commit. Do not let four agents edit the same checkout.
3. Assign one milestone file and its allowed numbered root to each worker.
4. Keep shared docs/root dependencies under a single integrator. Milestone 2 owns final real-service integration tests in its own folder after merge.
5. Workers test with local doubles/fixture copies; they do not wait for sibling code or silently substitute production fakes.

The four milestones are implemented and integrated on `main`; this file remains the assignment template for future work. Actual evidence lives in the component `handoff.md`/`demo.md` files and [progress](../planning/progress.md).

## Copyable worker prompt

Use once per worker, replacing N and the filename:

> Implement only docs/milestones/milestone-N-component-name.md. Read that file, docs/data/parallel-contract.md, and docs/data/parallel-v1.fixture.json first. Follow the exact public signatures and wire fields. Edit only your assigned numbered component root. Do not edit shared/root/sibling/private files, do not launch other agents, and do not invent unseen integration behavior. Start against the frozen fixture and local test doubles. Run your component's run_tests.py, save actual results/skips in handoff.md, and make small scoped commits. If a contract is insufficient, report the exact proposed change instead of silently changing it. Do not claim model, microphone, video, hardware, or end-to-end tests that were not run.

For the Milestone 2 worker, append: “Your first handoff is component-ready only. After sibling merge, resume this same assignment for its real-service integration runner, actual public-data browser demo, demo.md, and backup evidence. Do not declare completion using injected doubles.”

Required additional source reading is listed in the relevant milestone; do not send the entire historical spec archive as another backlog.

## Common done rule

Each worker first provides independently tested implementation and a handoff.md. Milestone 2 then resumes against the merged real siblings to finish the visual-demo stage; four independent suites alone are not completion.

The integrated release additionally needs:

- Real pipeline + checker + UI + mock harness composed at exact public boundaries.
- All ten pinned public episodes selectable; one actual episode visibly played with both camera choices and unit-aware traces.
- Manual label save/reload/approval and annotation export/reopen.
- Audio recording/listening capability checked on the actual machine; live capture is optional during the talk, not optional implementation.
- Real checker results plus controlled injected-copy fault results shown in the UI.
- A mock task plan linked to a reviewed instruction, visibly blocked on grounding.
- No source modification, private-data publication, fake training eligibility, or robot motion.

The final wiring/demo is explicitly part of **Milestone 2**, not a fifth milestone. Development remains parallel; the same Milestone 2 worker completes this stage after actual sibling interfaces are available. No completed-demo claim while actual public playback or composition is pending.

## Exact intended result after all four are complete

One local application: public footage → real recording checks → manual action/text/audio labels → saved/reloaded review → controlled fault experiment → bound mock task plan → exported/reopened evidence.

Source adapters also accept the collector and [simulation export contract](../data/simulation-interface-contract.md). Their partial/missing capabilities are visible. A simulation adapter fixture is not an actual physics demonstration, and a mock plan is not a trained VLA.

Use Milestone 1's `prepare-demo`, then Milestone 2's launcher with --demo and its real-service integration runner. Exact future commands and required screens are in those assignments. Prefetch data before presenting.

## Scope discipline

First-release native robot-action conversion, real-model inference, fine-tuning, advanced physical metrics, and prompt-to-joint execution are deferred. Their interface/eligibility/blocker paths are included; their research implementations are not.

The old [R-story catalog](../planning/roadmap.md) records rationale and future work. If it conflicts with the frozen first-release assignment, the milestone/protocol wins. Amend the protocol only through the integrator and rerun affected suites.
