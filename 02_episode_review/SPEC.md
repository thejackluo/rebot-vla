# Episode review workbench: component specification

Status: component folder/specification created; no UI, recorder, or launcher is implemented.

Implementation backlog: [R07–R11 and integrated R17](../docs/planning/roadmap.md). Begin against the actual normalized episode and durable store, not the legacy checker's prose report.

## Responsibility and consolidation

One workbench owns video/trace inspection, manual action labels, optional recorded audio, review decisions, and human task-error annotation. Do not build separate audio-labeling or error-review applications.

Jack accepted these first-version defaults:

- Manual editable text plus optional audio recording; no automatic transcription requirement.
- One episode task instruction plus a simple phase list.
- Camera switching before simultaneous synchronized playback.
- Automated recording findings, human-reviewed task errors.

## Design references

- [Reviewer](../docs/components/episode-reviewer.md)
- [Audio/action labels](../docs/components/audio-labeling.md)
- [Error analysis](../docs/components/error-analysis.md)
- [Data pipeline interface](../01_data_pipeline/SPEC.md)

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
