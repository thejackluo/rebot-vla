# Episode review browser/device checklist

Run this against the composed workbench with a local fixture source and real
pipeline/checker/harness siblings. Record browser/OS versions and results in
`handoff.md`. Do not use personal audio or third-party footage as test data.

## Episode and media

- [ ] Open the fixture episode; verify source, revision, population, outcome,
      capabilities, duration, and unknown values are visible as declared.
- [ ] Select an episode that fails to load, then rapidly select another; confirm
      stale responses cannot replace the final selection and a failed load does
      not redirect edits to a different episode.
- [ ] Switch between episodes and verify instruction, label, audio, finding,
      and error forms reset; no previous-episode values remain in the editor.
- [ ] Switch episodes after an export/harness result and verify the old result
      panels are cleared.
- [ ] Play, pause, and seek at the start, middle, and final playable instant of
      a camera segment. Playback must stop at the exclusive segment end and at
      the episode duration if that is earlier.
- [ ] With missing/invalid segment bounds, verify playback is disabled; there
      must be no native video controls that can bypass the segment bound.
- [ ] Switch cameras with compatible mappings and confirm episode time is
      preserved. Switch when mapping is unknown and confirm time resets and the
      limitation is visible.
- [ ] Try a missing/unreadable media item and an episode with no cameras;
      playback from the previous episode must stop while annotations/traces stay usable.
- [ ] Inspect each named trace and unit. Confirm trace labels distinguish
      stream semantics and do not infer arm/joint meaning from channel names.

## Editing and review

- [ ] Save an instruction draft, reload it, and verify exact text/revision.
- [ ] Approve only after a separate unchanged save; verify the reviewer is
      retained and approval is visible.
- [ ] Click Save draft with no changes; it must be disabled/refused and must
      not create an unreviewed revision or revoke approval.
- [ ] Edit a label field, revert it to the exact saved value, and start/discard
      a new recording; verify Save stays disabled and the old approval remains.
- [ ] Edit approved text and verify the resulting revision is unreviewed.
- [ ] Save and reload multiple timed phase/narration/note annotations; verify
      intervals remain within `[0, duration_s]` and unknown outcomes stay
      unknown.
- [ ] Navigate away with dirty edits: cancel, save, and discard each behave as
      labeled. Drafts remain after failed saves.
- [ ] Simulate a stale revision (edit from another client); verify the 409
      message retains the draft and offers reload/review recovery.
- [ ] Review an automated finding, then separately create a human error event;
      verify the two decisions are not conflated.
- [ ] Edit a finding decision/note and navigate away; verify save/discard
      handling retains or explicitly discards the finding review.

## Microphone lifecycle

- [ ] Grant permission and verify explicit record, stop, listen, discard, and
      re-record actions.
- [ ] Check the actual MIME type is shown and matches the uploaded content
      type; verify the final recorder data is present and playable.
- [ ] Navigate while recording and confirm capture stops and all media tracks
      are released.
- [ ] Deny permission, interrupt capture, or simulate a recorder error; text
      labeling remains usable and no false saved/approved audio reference is
      shown.
- [ ] With an existing linked clip, start a new recording and deny permission
      or force a recorder failure; verify the old clip and its `audio_ref`
      remain intact.
- [ ] While recording, verify Save/approve and “Save all drafts” are refused
      with a clear stop/discard message; discarding the new capture restores the
      previous clip.
- [ ] Fail an audio upload; verify the text/draft and clip remain available
      for retry or discard without a saved approval claim.

## Export, faults, and optional features

- [ ] Preview export and verify included revisions, exclusions/reasons, asset
      references, and missing requirements before saving.
- [ ] Save and reopen the manifest through its registered media ID; verify no
      local filesystem path is exposed to the browser.
- [ ] Reopen the saved export by ID, then edit/approve or create another active
      annotation revision. Confirm the archived record/evidence revisions shown
      by reopen do not change, and download the manifest plus archived
      annotation/report JSON.
- [ ] With checker/fault runner/harness composed, run validation and a mock
      request; verify immutable evidence is visible, mode is `mock`, and
      execution is disabled.
- [ ] Run controlled fault tests. Verify expected-versus-observed codes,
      eligible/detected/missed/skipped/errors, the injected-copy badge, and the
      downloadable evidence JSON. Confirm the original media/source hashes are
      unchanged and the UI never calls public footage corrupt.
- [ ] Use an episode whose publisher `task_id` is null. Confirm the project
      task/instruction identity is prefilled/editable, the instruction can be
      saved and approved, and the harness binds that exact approved revision
      with `needs_grounding` and `execution_allowed=false`.
- [ ] Verify label validity is shown separately from recording checks: interval
      bounds, revision/approval, linked audio, and export eligibility.
- [ ] With a simulation export registered, confirm population and
      engine/seed/execution provenance are visible and adapter fixtures are not
      labeled physical.
- [ ] Start validation, fault tests, harness, or export and switch episodes
      before it returns; verify the result cannot appear under the new episode.
- [ ] Simulate a record-list refresh failure after a successful validation or
      harness run; verify the saved result is still displayed with a warning.
- [ ] Without checker/fault runner/harness composed, confirm the corresponding
      action returns a clear 503 while episode review remains usable.

API tests do not establish browser codec support, real microphone permission,
track release, target-machine media decoding, or playback timing. Leave those
checks pending until run on the intended target device.
