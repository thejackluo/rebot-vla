# Episode reviewer

Design notes for the implemented review workbench, including some future ideas.
See the component guide for current behavior and device-check limitations.

Implementation: [episode review](../../02_episode_review/readme.md), shared with manual text/audio labels and task-error review.

## Purpose

An independent artifact for inspecting public robot demonstrations and explaining automated findings. It also provides the video timeline used by the audio-labeling workflow.

## Minimum user journey

1. Open a supported dataset/sample and see its source, robot, revision, and source population.
2. Select an episode; view available video and task instruction.
3. Choose state/action channels to inspect.
4. Select a finding and navigate to its affected time, when alignment supports it.
5. Mark the finding accepted, disputed, or needing review, with a note.
6. Select a video interval and record or edit a spoken label.
7. Export decisions/labels without editing raw recordings.

## Interface

- **Episode list:** IDs, durations, integrity status, check coverage, outcome, and review state.
- **Video:** play/pause, seek, current episode time, camera selection if available.
- **Signals:** named channels with units; state and command overlays only when comparable.
- **Findings:** reason, measured value, threshold, affected interval, and missing prerequisites.
- **Annotation panel:** mark start/end, record/stop, listen, text, kind, approve/export.
- **Provenance:** source link, selected subset, format/adapter version, timing caveats.

A missing camera is a visible state, not an empty success screen. Missing traces should not prevent standalone video annotation. Separate plot scales where units differ.

## General architecture

- **Source catalog:** lists pinned datasets/episodes, available streams, schema, and permissions.
- **Episode loader:** resolves metadata-backed file slices and channel/time mappings.
- **Presentation state:** selected episode/camera/channel, playhead, selected interval, and unsaved edits. Changing this state does not rewrite a dataset.
- **Finding/review service:** loads structured results and appends versioned review decisions.
- **Annotation service:** owns segment/audio/text records and edit history.
- **Export preview:** reads approved revisions and explains inclusion/exclusion; it is separate from the live UI.

Flow: select episode → load a bounded bundle → render video/traces/coverage → inspect or annotate → save sidecars → preview export. Keep media decoding and data loading failures visible separately from annotation-save failures.

Use a saved source revision plus episode ID as the reload key. Unsaved edits need an explicit save/discard decision when switching episodes. Recording stops before navigation. Store results as references, not copies of giant video buffers in every annotation.

## Record boundary

Consume the [episode bundle and finding records](../data/data-contract.md), not the checker's Markdown summary. A bridge from the existing CSV is permitted temporarily, but must explicitly mark fields that cannot be recovered.

Save review decisions and annotations outside the source dataset. Opening an episode must not trigger microphone access or any robot connection.

## Timing behavior

- UI time is episode-relative.
- Convert shared video-file times through the declared episode segment.
- Show a cursor on traces only where a mapping is available.
- When precise alignment is unavailable, allow independent playback and state inspection with an explicit limitation.
- An annotation can describe a manually selected interval without pretending to provide measured speech/video synchronization.

Precise bidirectional playback/plot synchronization is stretch scope, not a reason to block the basic viewer.

## Acceptance

- [ ] One public episode loads with provenance and correct segment boundaries.
- [ ] Available video plays and available channels display with correct names/units.
- [ ] Missing video, missing units, and unreadable input produce actionable messages.
- [ ] A localizable finding can be related to its source samples.
- [ ] Review decisions survive save/reload.
- [ ] A selected interval can receive a recorded audio clip and approved text.
- [ ] Out-of-range annotation intervals are rejected.
- [ ] Original input file hashes remain unchanged.
- [ ] The demo works locally without a robot or checkpoint.

## Action labels and error review

The annotation panel also supports manually defining task phases, such as approach, grasp, lift, transport, and release. Show intended instruction separately from observed behavior. An attempted grasp and a successful grasp must not have indistinguishable labels.

Follow the [audio/action-labeling specification](audio-labeling.md) for segments, provenance, and approval. Allow text-only labels when no narration exists; microphone use is optional for each label.

Display two separate issue lanes:

- Recording findings from automated checks: missing frames, bad timestamps, incompatible channels.
- Reviewed task events: missed grasp, dropped object, wrong target, recovery, or unknown outcome.

An automated finding may propose a task-error review, but must not silently become an approved task-error label. Reviewers can mark evidence inconclusive or dispute a proposed error.

Show error evidence at the relevant interval and allow linking it to a task phase. Store recovery attempts separately from the original failure. Follow [error analysis](error-analysis.md) and keep outcomes, annotations, and training eligibility separate.

## Export preview

Before export, show the selected purpose, included segments, unresolved labels, missing action streams, and exclusion reasons. A video-only annotation export must remain available without suggesting that it supplies robot action targets. See [training handoff](training-export.md).

## Scope cuts

First support one adapter, one camera at a time, and local files. Defer account management, cloud uploads, model training, automatic object/action recognition, and hardware controls.

## Demo

Show one sourced episode, one trace, one finding, and one approved spoken label. Record a backup walkthrough. A reviewer screenshot is usability evidence, not proof of policy effectiveness.
