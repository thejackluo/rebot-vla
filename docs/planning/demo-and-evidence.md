# Demo and evidence packet

Status: delivery checklist. No measurements or output counts are asserted here.

The mandatory completion owner is [Milestone 2](../milestones/milestone-2-episode-review.md), using actual implementations from the other three. Independent component tests do not satisfy presentation readiness. Exactly four milestones remain.

## Presentation story

Long-term: language-conditioned ReBot manipulation.

Immediate contribution: hardware-independent tools to inspect demonstrations, test recording checks, and attach reviewed spoken language labels. These operationalize collection research without claiming a trained policy.

Credit Achyut's study, the existing checker's source once confirmed, and the arm team's work separately. Jack's new contribution must be described in terms of changes and experiments actually completed.

## Required visual demo after the four milestones

1. Open the prefetched pinned SO-101 source; show its ten selectable episodes and source/revision badge.
2. Play actual wrist/external footage for one episode, show named traces/units, and run actual recording checks with coverage.
3. Select an observed action interval, enter manual text/phase, optionally record/listen to audio, save/approve, then refresh/restart and recover the same labels.
4. Show label validity separately: bounds, revision/approval, audio references, export eligibility—not automatic judgment of label meaning.
5. Run the real controlled-fault suite on memory copies. Show expected/observed detections and an injected-copy badge; original recordings stay unchanged.
6. Submit an approved instruction to the actual mock harness; show returned subgoals, bound revision, needs_grounding, and no execution.
7. Preview/export annotations plus checker/mock-run evidence; reopen exact saved manifest/revisions in the UI and download shareable JSON.

Check microphone capability on the presentation machine even if live capture is omitted during the talk. Unknown/occluded outcomes stay unknown. An error on public footage is not a failure by our nonexistent policy.

Use saved inputs so network access is unnecessary during the talk. Record a backup clip and screenshots. If a component is incomplete, show its design as proposed rather than simulating an apparently working result.

## Simulation and collector paths

The same UI supports [simulation exports](../data/simulation-interface-contract.md) and collector inputs when registered. Show source population and missing capabilities. Adapter fixtures are explicitly synthetic; do not claim an actual ReBot simulation/pilot without a supplied run.

Public physical footage is the mandatory first visual demo. A simulation adapter test or random-image fixture cannot substitute for it.

## Preparation and launch contract

After implementation, Milestone 1 prepares/verifies local input and writes a source config; Milestone 2 launches the complete application:

```text
python 01_data_pipeline/run.py prepare-demo --data-root local_data/so101_real_manual --sources-out local_data/demo-sources.json
python 02_episode_review/run.py --sources local_data/demo-sources.json --workspace local_results/demo_workspace --demo
```

These are specified future commands, not currently implemented features. Run Milestone 2's real-service integration runner against a new disposable workspace, then complete actual browser/device checks and save evidence. Missing media/modules or unrun playback checks mean blocked/pending, not ready.

## Evidence packet

For each run retain:

- Source URLs, revisions, license, selected episode IDs, and file/segment references.
- Source population: physical, simulation, or synthetic fixture.
- Code commit, dependency/environment details, exact command or UI actions, and configuration.
- Raw logs, structured findings, review decisions, annotations, and actual plots.
- Injected-defect manifest, expected/observed results, errors, and control findings.
- Known unavailable checks, unsupported conventions, and remaining blockers.
- Media-use permission/attribution and shareable versus local-only assets.

Suggested future layout: `results/<run-id>/` with a manifest, reports, test results, and screenshots. Store large/raw/private recordings elsewhere. The directory is created by actual runs, not by documentation.

## Claims to keep separate

- “Public dataset loaded” is integration evidence, not ReBot compatibility.
- “Fixture defect detected” is controlled validation, not prevalence in real data.
- “Video annotated” is labeling functionality, not improved policy performance.
- “Mock adapter validated” is contract testing, not VLA inference.
- “Scripted arm motion planned” is not a learned policy or proven contact grasp.
- “No issue detected” is not task success or training approval.

## Existing slide corrections

The deck read during planning was titled “ArmVLA Final Presentation” and contained 17 slides:

https://docs.google.com/presentation/d/1ltc2t1cuYXRDVqEkzADBRGTCGDXdpRqQKXV5JoJa10A/edit

Slides 15–17 previously asserted detection counts and a measured planted delay. Jack clarified that the checker had not been independently run successfully. Reproduce those claims with saved evidence or replace them. Do not reuse illustrative counts as results.

Suggested final-section sequence: collection research → tooling need → reviewer/validation/audio artifact → actual evidence → limitations and Spring 2027 handoff. Confirm slide allocation with teammates before changing their content.

## Submission readiness

- [ ] Every numerical claim links to a run and denominator.
- [ ] Individual versus team contributions are credited.
- [ ] Implemented, validated, and planned features are distinguished.
- [ ] Repository links work for the intended audience; private sources are identified.
- [ ] Presentation includes context, goal, approach, a challenge, outcomes, and future work.
- [ ] Research journal links the evidence packet and presentation.
- [ ] Individual report also covers modules, two learning points, original expectations, next-semester goals, and retrospective efficiency improvements.
- [ ] Final rehearsal and backup media complete.
- [ ] Annotation-only exports are not described as action-supervised training datasets.
- [ ] Any task-error claim identifies evidence and uncertainty, not just an automated flag.
