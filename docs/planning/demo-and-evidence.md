# Demo and evidence packet

Status: delivery checklist. No measurements or output counts are asserted here.

## Presentation story

Long-term: language-conditioned ReBot manipulation.

Immediate contribution: hardware-independent tools to inspect demonstrations, test recording checks, and attach reviewed spoken language labels. These operationalize collection research without claiming a trained policy.

Credit Achyut's study, the existing checker's source once confirmed, and the arm team's work separately. Jack's new contribution must be described in terms of changes and experiments actually completed.

## Short demo

1. Open one public episode and identify source/robot.
2. Show the video, an available trace, and check coverage.
3. Explain a real measured finding or show a clearly labeled injected defect.
4. Select a video interval, record a spoken label, review text, and save/export.
   Show a task instruction separately from an observed action segment and, if available, a reviewed error/recovery annotation. An error on public footage is not evidence of a failure by our nonexistent policy.
5. Optionally show a mock policy record, explicitly labeled not model inference.

Use saved inputs so network access is unnecessary during the talk. Record a backup clip and screenshots. If a component is incomplete, show its design as proposed rather than simulating an apparently working result.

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
