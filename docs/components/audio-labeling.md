# Audio recording and action labels

Status: specified. Keep audio capture simple while supporting reviewed action segments and future training handoff. No audio, transcription, labeling, or training implementation is claimed.

Implementation owner: [`02_episode_review/readme.md`](../../02_episode_review/readme.md). Jack approved manual text plus optional recording for the first version; automatic transcription is deferred.

## First version

While reviewing a video, select an interval, record a short spoken label, type or edit its text, and save both against that interval.

The minimum path needs no model, cloud service, or automatic transcription. Optional transcription may fill an editable draft later; it must not block recording, manual labels, or export.

## General architecture

- **Timeline selection:** supplies episode/camera/time interval independently of the microphone clock.
- **Audio recorder:** explicit start/stop/cancel, visible activity, playable local clip.
- **Label editor:** task/phase/narration kind, intended/observed meaning, editable text, outcome/evidence fields.
- **Optional transcriber:** later converts a saved clip to a draft; records producer/configuration and never approves its own text.
- **Annotation store:** persists asset reference, selected interval, edits, provenance, and review revision.
- **Exporter:** consumes approved revisions and selected purpose, not unsaved editor state.

Recording state: idle → permission request → recording → stopped/draft → saved, with explicit denied/cancelled/error paths. Label review is a separate state: unreviewed → approved/rejected; edits invalidate approval.

Save a recording successfully before treating its reference as durable. If media storage fails, retain the draft/retry state rather than commit a label with a broken audio link. Text-only labels remain possible. All network transcription is opt-in, not assumed.

The [selected dataset](../data/dataset-profile.md) declares no source audio, so every recorded voice clip is new post-hoc annotation. Preserve the source task instruction separately.

## Interaction

1. Open an episode/video and select start/end on its timeline.
2. Choose label kind: task instruction, action segment, narration, or note.
3. Press **Record** and grant microphone access if requested.
4. Speak, then press **Stop**; show duration and allow playback.
5. Enter/review text, approve it, and save.
6. Reload the episode and verify the interval, text, and playable audio persist.
7. Export timed labels and referenced audio assets with provenance.

Microphone capture must be explicit, visibly active, and stopped on completion, cancellation, or leaving the recording view. Handle denied permission, no device, interrupted recording, and unsaved clips without losing existing annotations. No hidden background capture.

## Keep alignment simple and honest

Default to **post-hoc clip labeling**: the user deliberately associates one spoken clip with one selected video interval. The audio may be recorded while the video is paused. That association does not imply that audio seconds map one-to-one to video seconds.

Store the selected interval and `alignment_method = manual_interval`. Do not invent word timestamps.

Synchronized narration during playback is optional later. It needs playback event/time anchors and handling for seeks, pauses, and rate changes. A wall-clock recording start alone is not enough. Exclude this complexity from the first delivery.

## What a label means

- “Pick up the red cube” can be a reviewed task instruction.
- “The gripper missed the cube” is narration/observation, not an instruction to imitate.
- “This section is hard to see” is a reviewer note.

Speech does not establish task success. Automatic action recognition is out of scope for the first version. A human may inspect silent footage and add a text-only action label, but must preserve uncertainty when the action or object is not observable.

Use the annotation fields in the [shared contract](../data/data-contract.md). Preserve manual edits and original transcripts separately if transcription is added. Approved annotations may be exported for later dataset conversion; the export is not automatically a training-ready dataset.

## Label different actions, not just entire videos

Support a whole-episode task instruction plus zero or more timed action segments. The task instruction is what was requested; an action segment describes intended/observed behavior in a bounded interval. Do not replace the original task with whatever the narrator happens to say.

Initial editable phase vocabulary:

- `idle`, `approach`, `align`, `grasp`, `lift`, `transport`.
- `place`, `release`, `retract`, `recovery`, `other`, `unknown`.

These are proposed annotation tags, not a discovered robot action space or a mandatory decomposition of every task. Store a vocabulary version. Partial coverage is allowed; unlabeled time stays unlabeled, not implicitly idle. Multiple lanes may overlap (for example, arm motion and gripper behavior); contradictory labels in the same lane require review.

For each segment, store:

- Start/end on the episode timeline and the phase tag.
- Label meaning: intended behavior or observed behavior.
- Editable text and optional object/target identifiers, when grounded in evidence.
- Outcome: success/failure/unknown, its evidence, and any linked error event.
- Optional source audio and original transcript, with manual edit history.
- Review state, reviewer, and annotation revision.

An attempted grasp can be labeled `grasp` with `failure`; it must not become a demonstration of successful grasping. Unknown or occluded outcomes stay unknown.

## Example annotation workflow

Illustrative labels only, not measured results:

1. Episode instruction: “Move the red cube into the bowl.”
2. Mark an observed approach interval and record “approaching the red cube.”
3. Mark an attempted grasp interval; if the cube remains on the table, record a reviewed `missed_grasp` event with the visible evidence.
4. Mark a later recovery attempt separately. Do not rewrite the failed attempt as successful because the episode eventually succeeds.
5. Approve instruction text and observed segments independently.

The basic interaction is still select interval → record/stop → edit text/tags → save. Action tags and error fields extend the saved record; they do not require a speech model.

## From labels to future learning

Use [training export](training-export.md) for eligibility and model-specific mapping. Preserve episode-level instructions and segment annotations side by side; the eventual model owner decides which field conditions training.

Narration and error descriptions are not automatically positive commands. A selected video interval with spoken text does not create missing motor commands, recover hidden joint states, or establish an embodiment mapping. Video-only input can be labeled and studied without being declared suitable for supervised robot action prediction.

## Assets and privacy

- Keep raw video immutable and audio in a separate local annotation workspace.
- Assign stable annotation/audio IDs; retain the actual recording format and duration.
- Ask permission before recording another person or uploading media to any service.
- Default to no network transfer of audio/video.
- Do not commit personal audio, private lab footage, or licensed third-party videos without permission.
- Provide deletion of a user-selected annotation/clip only, with confirmation; never delete source video.

## Acceptance

- [ ] Record, stop, listen, discard, and re-record a short clip.
- [ ] Permission denial and unavailable microphone produce helpful messages.
- [ ] Select and validate an interval within the episode.
- [ ] Save audio and editable text without requiring transcription.
- [ ] Reload without losing media references or approval status.
- [ ] Export/re-import preserves interval, label kind, text, and provenance.
- [ ] Distinguish post-hoc labels from audio captured during collection.
- [ ] Recording stops when its view is closed.
- [ ] One episode can contain an instruction plus multiple action segments.
- [ ] Intended behavior, observed behavior, task outcome, and notes remain distinguishable.
- [ ] Failed attempts and later recovery have separate records and evidence links.
- [ ] Text-only labeling works without microphone access.
- [ ] Editing an approved label creates a new revision that requires reapproval.
- [ ] Unlabeled or occluded intervals do not acquire invented action labels.

## Presentation

Use a permitted public clip and Jack's own voice. Label this “post-hoc spoken annotation of third-party footage.” Show recording, interval association, editing, and export. This demonstrates labeling infrastructure, not improved VLA performance.
