# Simple audio recording and video labels

Status: specified. Jack requested a simple recording/labeling pipeline, not a complex speech system.

## First version

While reviewing a video, select an interval, record a short spoken label, type or edit its text, and save both against that interval.

The minimum path needs no model, cloud service, or automatic transcription. Optional transcription may fill an editable draft later; it must not block recording, manual labels, or export.

## Interaction

1. Open an episode/video and select start/end on its timeline.
2. Choose label kind: task instruction, narration, or note.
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

Speech does not establish task success. Do not infer completed actions or generate instructions from silent video as part of this feature.

Use the annotation fields in the [shared contract](data-contract.md). Preserve manual edits and original transcripts separately if transcription is added. Approved annotations may be exported for later dataset conversion; the export is not automatically a training-ready dataset.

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

## Presentation

Use a permitted public clip and Jack's own voice. Label this “post-hoc spoken annotation of third-party footage.” Show recording, interval association, editing, and export. This demonstrates labeling infrastructure, not improved VLA performance.
