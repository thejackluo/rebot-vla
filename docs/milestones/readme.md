# Project milestones

The first release is organized around four parts of one workflow: load a
recording, review it, check its integrity, and try its instruction in a mock
planner. The numbers match the component folders; they are not a required
order for every future change.

1. [Data pipeline](milestone-1-data-pipeline.md): read recordings, store labels,
   and export reproducible snapshots.
2. [Episode review](milestone-2-episode-review.md): watch footage, label intervals,
   inspect findings, and connect the real services.
3. [Recording validation](milestone-3-validation-harness.md): check data integrity
   and test the checker with controlled defects.
4. [Mock task planning](milestone-4-vla-harness.md): bind approved instructions
   and produce clearly non-executable plans.

All four have implementations in this checkout. These pages explain what each
milestone is for, where its code lives, how to check it, and what remains outside
its scope. Current results and device limitations are recorded in
[progress](../planning/progress.md).

## What a useful end-to-end demo shows

1. Prepare the pinned public source and select an actual episode.
2. Play footage, switch cameras, and inspect named, unit-aware traces.
3. Run real recording checks and distinguish findings from skipped checks.
4. Save, approve, reload, and edit a label without losing its revision history.
5. Run controlled faults on copies and explain the measured detections/skips.
6. Submit an approved instruction to the mock planner and show its grounding blocker.
7. Export and reopen the exact saved annotations and evidence.

Microphone recording/listening needs a separate target-device check. The
text-only path should remain usable when permission is denied. Automated
integration tests do not replace playback and device testing.

## Making changes across components

Start with the relevant [component readme](../readme.md#understand-the-code) and
the [service contract](../data/parallel-contract.md). Keep storage in the
pipeline, recording checks in validation, and browser behavior in review.
If a public shape changes, update its contract, fixture, callers, and affected
tests together.

The [roadmap](../planning/roadmap.md) preserves the larger research backlog.
Training, real-model inference, simulator construction, and robot control are
not implied by completion of these tooling milestones.
