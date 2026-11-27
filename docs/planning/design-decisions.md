# Design decisions to make with Jack

Status: decision record. Jack accepted the simple manual-text/audio, phase-list, camera-switching, and human task-error review defaults in the current conversation. Open questions below remain separate from accepted choices; target frameworks/model adapters are not selected.

## 1. How should labels be entered?

Recommended: both typed text and optional recorded speech. Select interval → record/listen if useful → enter or review text → choose action phase → approve.

Reason: recording audio alone does not produce training text. Manual text keeps the first version usable without a speech model. Optional transcription can later propose drafts without changing approval rules.

Accepted: manual editable text plus optional recording for the first demo. Automatic transcription is deferred and must not be a dependency.

## 2. Whole-task or action-by-action language?

Recommended: preserve both in separate records. The source task remains “Pick up the vial and place it in the rack”; phase annotations describe approach/grasp/lift/place intervals.

The future policy adapter explicitly chooses its conditioning granularity. Segment labels do not automatically become native task IDs or change what a checkpoint expects.

Accepted: one episode instruction plus a simple phase list first. Richer structured fields can follow without changing the separation between requested task and observed behavior.

## 3. What counts as a task error?

Recommended: automated recording flags plus manual evidence-based task events. Separate missed grasp/drop/wrong placement from frame gaps and incompatible units.

A confirmed visual failure can still have an unknown cause. Do not promise automatic failure recognition or infer a motor fault from a trace.

Accepted: automate recording flags and manually review task-error events. Exact initial task-event categories still need selection; avoid asserting that a selected public episode contains a failure.

## 4. Which camera experience?

Recommended: switch between wrist and external views initially; preserve both camera references in annotations. The same episode time only synchronizes views if verified mappings support it.

Accepted: camera switching first. Simultaneous synchronized playback is deferred.

## 5. What should “export for training” mean?

Recommended: annotation-only export first, plus a transparent eligibility report. Add model-specific robot-action export only once policy owners confirm the action/observation/text requirements.

Keep failures/recoveries in a separate analysis export unless a declared learning objective uses them. Do not invent missing robot actions from labeled videos.

Decision pending: who will confirm the first target-model/loader contract with Jack?

## 6. How much prompt decomposition now?

Recommended: a structured task-plan fixture and a missing-grounding rejection demo inside the VLA harness. Later connect verified scene observations and controller mappings to simulation.

This makes the intended architecture concrete without pretending that text already produces executable ReBot joints. See the [task contract](../data/task-interface-contract.md).

Decision pending: does Jack want the first visible task-plan panel in the presentation, or should the integrated episode/audio/error workflow take priority?

## Accepted consolidation

Jack requested component folders with local specs and consolidation where useful. Four implementation areas now own the work: pipeline (ingestion/storage/export), review workbench (video/text/audio/error decisions), existing checker (checks/validation harness), and VLA harness (offline interfaces/task decomposition). Detailed feature docs are references, not additional apps.

Jack also confirmed an existing collector from Janhavi. Integrate its exports through a source adapter rather than implement a second recorder. Exact repository identity and output sample remain to be confirmed.

## Future decision entries

For each accepted choice append date, participants, decision, rationale, rejected alternative, affected contract/spec revision, and acceptance test. Record changes explicitly rather than silently treating proposals as agreed team architecture.
