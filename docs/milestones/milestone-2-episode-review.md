# Milestone 2 — Episode review, labels, audio, and error UI

## Parallel assignment: read this first

Implement this milestone only. Required reading: this file, the [frozen boundary](../data/parallel-contract.md), and [shared fixture](../data/parallel-v1.fixture.json).

Edit only `02_episode_review/**`. No sibling/shared/root/private edits; no other agents. Begin immediately against injected test doubles; do not wait for other workers or implement duplicate stores/checkers/harnesses.

This is one of exactly four parallel deliverables. First-release assignment/frozen boundary supersede broader rationale retained below.

## Files, stack, and exact interface

FastAPI + Uvicorn local application; vanilla HTML/CSS/JavaScript. No React/npm build, accounts, database, cloud upload, or speech model.

```text
02_episode_review/
  episode_review/
    __init__.py
    app.py
    static/index.html
    static/app.js
    static/styles.css
  run.py
  run_tests.py
  requirements.txt
  tests/
    test_api.py
    test_composition.py
    browser-checklist.md
  HANDOFF.md
```

Implement `episode_review.app.create_app(pipeline, validator=None, harness=None)` and every frozen route/error shape. Test doubles belong only under tests; production never silently substitutes them.

`run.py --sources <json> --workspace <dir> --port 8765` resolves known numbered sibling roots at composition time. Missing pipeline is a clear startup error. Missing validator/harness keeps review usable but returns 503 for those features. Do not import siblings just to run create_app's independent tests.

Serve same-origin loopback. Check Host/Origin on writes, bound uploads, and resolve media IDs through pipeline rather than arbitrary browser filesystem paths.

### Screen/playback

Provide episode/source/revision/population, one camera at a time, task text, named unit-aware traces, check coverage/findings, phase editor, optional recorder, reviewed errors, export preview, and a small optional mock-harness panel.

Video media time = segment_start_s + episode time. Bound seeking/playback to this segment and stop at its end. Preserve episode time on camera switch only when mappings support it. Unknown precision is visible. Simple Canvas/SVG traces suffice; no extra plotting framework.

### Editing/save

Whole-task instruction plus timed phase/narration/note records. Create unreviewed, approve in a separate save, and invalidate approval on semantic edits. Send expected_revision on every save.

409 retains draft and offers reload/review. Unsaved navigation requires save/discard. Unknown outcomes/unlabeled intervals stay unknown/unlabeled.

### Microphone

Explicit permission, record/stop/listen/discard/re-record. Pick supported MediaRecorder MIME, preserve actual MIME, collect final data, and release tracks on stop/cancel/navigation.

Manual text is the label; speech is post-hoc contextual media. No transcription/word-sync assumptions. Persist audio first, then link it; failed upload retains text/draft without false saved approval.

### Boundary composition

- Validation calls injected checker with bundle/config, stores report as immutable record.
- Human error annotation is separate from finding disposition. Minimal missed_grasp/drop/incorrect_placement/other codes, evidence, uncertainty, recovery.
- Export preview shows revisions/exclusions/missing training requirements before saving.
- Harness panel chooses an approved instruction revision, submits mock request, displays plan/blockers and mock mode. No robot controls.
- Report/run record IDs derive from evidence IDs at expected revision 0; retries never overwrite prior evidence.

## Independent acceptance and handoff

Pin tested service/test dependencies in this component's requirements only. Run `python 02_episode_review/run_tests.py` using unittest and FastAPI TestClient.

Endpoint tests: every route/result shape; 404/409/413/422/503; invalid intervals, stale edits, wrong purpose/mode, immutable evidence, registered media reads/seeking, traversal/Origin rejection, injected sibling errors, and no sibling imports needed by test doubles.

Browser checklist: exact episode bounds, camera switching, mixed-unit traces, text save/reload/approval, unsaved/409 recovery, missing media/data, denied/interrupted microphone, actual record/listen/release, export/reopen, available/unavailable mock panel.

Use browser automation if available. API mocks do not establish target-machine decoding/microphone success; mark unrun browser/device checks pending. Do not commit personal audio or third-party footage.

Deliver `02_episode_review/HANDOFF.md`: actual tests/skips, dependency versions, startup/config example, browser/device results, and limits.

## Original component requirements and rationale

Status: component folder/specification created; no UI, recorder, or launcher is implemented.

Historical story mapping: R07–R11 and R17. Implement independently with injected boundaries; do not wait for sibling implementations.

## Responsibility and consolidation

One workbench owns video/trace inspection, manual action labels, optional recorded audio, review decisions, and human task-error annotation. Do not build separate audio-labeling or error-review applications.

Jack accepted these first-version defaults:

- Manual editable text plus optional audio recording; no automatic transcription requirement.
- One episode task instruction plus a simple phase list.
- Camera switching before simultaneous synchronized playback.
- Automated recording findings, human-reviewed task errors.

## Design references

- [Reviewer](../components/episode-reviewer.md)
- [Audio/action labels](../components/audio-labeling.md)
- [Error analysis](../components/error-analysis.md)
- [Pipeline assignment](milestone-1-data-pipeline.md)

Use root contracts for fields, IDs, time semantics, and task-plan bindings. This workbench does not invent a second dataset format.

## Inputs and outputs

Input: episode bundle, media references/time mapping, structured findings, and saved annotations/reviews/errors.

Output: versioned edits and optional local audio assets submitted through the pipeline store. Source video/state/action files are never edited.

No microphone, model, ROS node, or hardware connection starts when opening a dataset.

## General architecture

- **Episode navigator:** available episodes, coverage/outcome/review status.
- **Media panel:** play/pause/seek and camera switching with visible timing limitations.
- **Trace panel:** named channels, per-channel units, available time mapping.
- **Annotation editor:** interval, text, phase, intended/observed meaning, outcome, and approval.
- **Audio recorder:** explicit record/stop/listen/discard attached to a draft.
- **Finding/error panel:** inspect automated recording flags and separately annotate observed task failures/recoveries.
- **Workspace client:** durable saves/reloads and export preview through `data_pipeline`.

UI navigation/playhead state is distinct from persisted annotation state. A selected video interval is not automatically a measured speech/video alignment.

## Core user journey

1. Open the pinned source and select one episode.
2. Inspect the publisher's task and available video/traces.
3. Select a half-open episode interval.
4. Enter text, choose an action phase, and optionally record a voice clip.
5. Choose intended versus observed meaning; leave unknown outcomes unknown.
6. Save a draft, review, approve, and reload the saved revision.
7. Inspect or create an error event with evidence; link a recovery if visible.
8. Preview/export approved annotation references without claiming training readiness.

The minimum useful path supports text-only annotations; denied microphone permission must not block it.

## Audio behavior

Recording is short, user-initiated, local, and manually associated with an interval. The video may be paused. Persist the actual audio format/duration and clear post-hoc provenance.

Manual text is the label. The audio asset preserves spoken context; it is not automatically transcribed or interpreted as ground truth. Stop capture on stop/cancel/navigation/closing the recording view.

After permission denial or recording failure, retain text edits. Save audio before committing a durable annotation reference. Discarding a draft must not delete any source media or unrelated saved clip.

## Labels and errors

Keep whole-task instruction, phase tag, narration, and note separate. Initial phase tags come from the design vocabulary; partial coverage is fine.

An attempted grasp can fail even if the episode later succeeds. Preserve failed attempt and recovery as distinct records. Automated flags can propose human review but cannot confirm a visually inferred cause.

Show missing check coverage, camera alignment, and unknown outcomes rather than a universal “clean” or “training-ready” badge. Edits invalidate approval of the old content/interval.

## Failure and navigation behavior

- Unreadable video: show a media error while preserving annotations and available traces.
- No robot streams: keep annotation-only mode usable.
- Approximate time mapping: show the limitation; do not display a falsely precise shared cursor.
- Unsaved edits: require save/discard before switching episodes.
- Failed save: retain draft/retry state and do not display a success indication.
- Stale saved revision: surface conflict rather than overwrite it.

## Planned code organization

When implementation begins, separate media/trace presentation, editor/recorder, finding/error review, and workspace access. Keep framework selection explicit; the repository does not yet contain a tested UI stack.

## Acceptance tests

- [ ] Play one actual episode segment and switch between its available cameras.
- [ ] Display trace channel names/units without interpreting the gripper as an arm angle.
- [ ] Save/reload a whole-task instruction and multiple timed action labels.
- [ ] Record, stop, listen, discard, and save a voice clip with manual text.
- [ ] Denied microphone access leaves text-only labeling operational.
- [ ] Navigate safely with unsaved edits and stop active capture.
- [ ] Review one finding and persist a separate task-error decision.
- [ ] Preserve unknown/occluded outcomes and separate failures/recoveries.
- [ ] Approve, edit, and require reapproval of a new revision.
- [ ] Export/reopen an annotation-only packet with intact media/audio references.

## Scope cuts

No speech model, automated action recognition, full-video auto-labeling, cloud upload, simultaneous multi-camera playback, training job, or robot controls in the first workbench.
