# Roadmap

Proposed milestones, not team commitments or completed work. Review responsibilities and dates with the group and Prof. Vela.

## Presentation delivery

**Minimum:** one public episode inspected, known recording defects tested, one spoken video label saved/exported, and a reproducible evidence packet.

**Target:** a connected reviewer with readable findings, trace inspection, audio recording, persisted review decisions, and tested exports.

**Stretch:** mock policy-interface harness or a second public dataset adapter, only after the integrated demo is stable.

No new training, physical deployment, or autonomous rollout is required for this delivery.

## January 2027 — Reproducible foundation

- Stabilize the public-data adapter and review/annotation workflow.
- Pin tested dependencies and source revisions.
- Agree on a proposed team data contract with recording/arm owners.
- Recover Andy's last runnable setup or record why it is unavailable.
- Review task/action vocabulary, annotation approval rules, and recording-versus-task error categories with dataset and policy owners.
- Test the structured task-plan contract on fixtures, including ambiguous prompts and missing-grounding rejection; coordinate planning ownership.

Acceptance: a teammate can reproduce the offline demo from documented inputs and inspect its provenance; unsupported checks are explicit.

## February — Team pilot and simulation decision

- Inspect one permitted export from the actual team recorder, when available.
- Resolve per-channel mapping/units, clocks, calibration references, and outcome labels.
- Tune checks against reviewed known-good/known-bad pilot recordings.
- Validate timed action labels and reviewed task-error evidence; export annotation-only data separately from action-supervised candidates.
- Choose a simulation path deliberately: mock-controller integration and physics-based manipulation answer different questions.

Acceptance: reviewer displays the pilot correctly and findings are reviewed with hardware owners. If no team data exists, continue public-data validation and record the blocker rather than invent pilot results.

## March — Supported policy baseline

- Reproduce one checkpoint in its documented supported environment.
- Record preprocessing, cameras, action normalization, timing, and model revision.
- Confirm a scripted controller and success predicate before adapting any policy to a fixed ReBot simulation task.
- If justified, propose targeted data collection for categorized failures.
- Connect observed trial errors to versioned inputs/instructions and a held-out evaluation protocol rather than train immediately on every flagged episode.
- If supported, connect task subgoals to observed object/target poses and a verified simulation/controller mapping. Demonstrate prompt-to-joint targets only with explicit grounding, conventions, timing, and feedback.

Acceptance: a supported baseline has saved evidence, or a precise reproducible blocker. Do not infer embodiment compatibility from a successful load or matching action size.

## April — Conditional research evaluation

If data, baseline, and evaluation readiness permit:

- Compare unfiltered, QA-curated, and size-matched randomly selected demonstrations.
- Freeze task splits, training budgets, model configuration, and evaluation protocol.
- Keep related episodes/scenes/operators from leaking across train/evaluation splits.
- Report task success with denominators, seeds/repeated runs where feasible, failure categories, and timing.
- Consider a controlled language-label comparison only with an appropriate baseline and budget.

Acceptance: documented evidence can distinguish effects of curation from dataset size and other changes. No performance improvement is assumed.

Physical trials require a separate team-approved safety and calibration gate; they are not a dependency for an honest simulation/offline result.

## Semester goal levels

- **Minimal:** reproducible review/validation/annotation tooling and one supported baseline or precise blocker.
- **Nominal:** accepted team recording interface, reviewed pilot export, and a fixed simulated task with a valid controller/evaluation contract.
- **Reach:** evidence-backed policy/curation or language-label study; approved hardware transfer only if readiness permits.

Webcam control, gloves, advanced audio alignment, and larger synthetic datasets remain separate pilots. Add them only when they answer a defined question and have an owner.

## Fine-tuning decision

Fix broken cameras, clocks, action conventions, simulation, or model loading first. Consider fine-tuning only after comparable baseline failures are categorized and a targeted recording pilot could plausibly address them. If the agreed task already works, retain the baseline and defer unnecessary training.

Update [progress](progress.md) with evidence and blockers at each milestone rather than treating the calendar as proof of completion.
