# Error extraction and collection feedback

Design notes for finding review and human-entered task errors. Those records
are implemented; automatic task-failure recognition and model evaluation are not.

Implementation: human review in [episode review](../../02_episode_review/readme.md), findings in [validation](../../03_validation_harness/readme.md), and persistence/export in the [pipeline](../../01_data_pipeline/readme.md). This is not a separate application.

## Purpose

Turn recording findings and reviewed task events into a traceable error set. Use it to decide what needs repair, review, re-recording, or a targeted demonstration pilot before proposing training.

First delivery: extract recording findings from the checker and let a human annotate visible task failures on the reviewer timeline. Automatic recognition of missed grasps, wrong targets, or object drops is later research, not a promised video-analysis capability.

## General architecture

Finding/run/manual-event adapters → immutable evidence references → review queue → versioned error store → grouped summaries → disposition/collection handoff.

The review queue proposes interpretations; the error store preserves approved, rejected, and inconclusive decisions. Summaries consume a frozen record revision and count event/episode populations explicitly. A future model-evaluation adapter can reuse this boundary without inventing task outcomes from checker flags.

## Separate error families

- **Recording:** missing stream, invalid timestamp, non-finite sample, or unusable alignment.
- **Task:** wrong target, missed grasp, dropped object, incorrect placement, timeout, or other reviewed failure.
- **Interface:** wrong channel mapping, unsupported action type, invalid output, or missing frame/unit convention.
- **Environment:** missing checkpoint/dependency/device or failed startup.
- **Annotation:** incorrect interval, contradictory instruction, unsupported object identity, or disputed label.

Use versioned codes rather than only free-text descriptions. The initial vocabulary is a proposal; allow `other` and explicit uncertainty. A nearly stationary channel is not proof of a broken motor. A dropped object is not proof that training data is insufficient.

## Evidence and review

Use the [error-event contract](../data/data-contract.md). For each proposed event:

1. Preserve the original finding, source episode, and run/configuration.
2. Attach a visible time interval, frame/sample reference, or log evidence.
3. Record what was observed separately from the suspected cause.
4. Mark `proposed`, `confirmed`, `rejected`, or `inconclusive`.
5. Link related failures and later recoveries without deleting either.

“Gripper closed while the cube remained on the table” is an observation. “Calibration error caused it” is a hypothesis unless supported separately. Occlusion may make the event inconclusive even when narration sounds certain.

## Error extraction workflow

Automated recording finding → review candidate → human evidence review → confirmed/rejected/inconclusive event → disposition → collection/evaluation handoff.

A human can create a task event without any automated finding. Approval of an instruction does not approve the event, and confirmation of a failure does not approve that segment for positive imitation.

Do not require errors to exist in a public sample. A healthy control and a clearly labeled injected recording defect can demonstrate the workflow honestly.

## Summaries

Provide a review/re-record queue and summaries by reason, task phase, instruction/task, and source population when those fields are available. Report:

- Eligible and reviewed episodes/attempts.
- Event counts and distinct affected episodes separately.
- Proposed/confirmed/rejected/inconclusive counts.
- Recording availability and outcome-label coverage.
- Missing evidence and unresolved mapping problems.

Deduplicate or group multiple flags describing the same event before computing episode-level rates. Multi-label categories can overlap, so their percentages need not sum to 100%. A task-success rate requires defined attempts and known outcomes; do not compute it from a partial clip list.

## How this helps eventual learning

- Recording corruption → fix recorder/export/clock handling first.
- Invalid interface → repair mappings or adapters first.
- Environment failure → reproduce the setup before evaluating policy quality.
- Repeated confirmed task failure under a working interface → propose a small targeted demonstration set and held-out evaluation.
- Incorrect labels → revise/review labels rather than collect more of the same error.

For example, repeated misses at varied object positions could motivate an approved position-coverage pilot, not a claim that fine-tuning will fix the issue. Record the hypothesis, proposed data, independent evaluation conditions, and confounds such as calibration.

Failures/recoveries remain useful analysis data. They require an explicit learning objective before use in training; do not silently imitate failed actions.

## Acceptance

- [ ] A checker finding can be linked to a persistent error record.
- [ ] A human can annotate an observed task event with evidence and uncertainty.
- [ ] Suspected causes are separate from observations.
- [ ] Rejected events and old revisions remain traceable.
- [ ] Recovery links do not erase prior failed attempts.
- [ ] Summaries distinguish event counts, affected episodes, coverage, and review status.
- [ ] Export can keep failures for analysis without treating them as positive demonstrations.
