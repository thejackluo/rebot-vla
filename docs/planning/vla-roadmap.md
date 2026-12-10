# From the mock harness to a real VLA experiment

The current project prepares and reviews recordings. Its task harness is a
deterministic template tool, not a vision-language-action model. This plan
describes the next research steps without treating future model or robot
capabilities as completed work.

The near-term goal is **one reproducible offline model baseline**, with inputs,
outputs, limitations, and failures that another teammate can inspect.
Fine-tuning and robot execution come later, if the baseline and data justify them.

The [research direction](research-direction.md) records the question behind this
plan — whether selective demonstrations improve task completion — plus the
diffusion-policy baseline and augmentation thinking from the journal.

## What we already have

- Read-only dataset adapters with source identity, channel units, clocks, and
  explicit missing capabilities.
- A workbench for text/audio labels, review decisions, recording findings,
  revisioned storage, and export snapshots.
- Integrity and controlled-fault tests.
- Exact approved-instruction binding and deterministic mock plans/actions.
- Run-specific CLI evidence and rejection paths.

These are useful foundations, but they do not establish a model-compatible
observation/action interface, scene grounding, task success, or hardware safety.
The public source's availability also does not resolve its reuse permissions.

## 1. Finish the review baseline

Before involving a model:

- Complete target-browser playback, camera switching, seeking, and microphone
  checks; keep text-only review usable.
- Confirm dataset/checker permissions and attribution.
- Inspect a representative permitted team collector export. Record actual
  joint order, units, command/state meanings, clocks, and any camera mapping.
- Save a small reviewed example with exact label and source revisions.
- Keep public, physical-team, simulated, and synthetic inputs distinguishable.

**Ready to continue when:** a teammate can reproduce the review/export workflow
and identify every unsupported check or missing input. No training-readiness
claim is needed at this stage.

## 2. Select one model and define its interface

Choose a baseline with the policy owners after checking current upstream
documentation and the available compute. This document intentionally does not
pick a model, SDK, or GPU budget before those constraints are known.

Record:

- Model/checkpoint identity, immutable revision, license, and source.
- Supported runtime and actual memory/compute needs.
- Required camera views, image preprocessing, history, and robot state.
- Instruction conditioning and whether a task/subgoal record is consumed.
- Output representation: ordered channels, units, normalization, action horizon,
  timing, and separate gripper meaning.
- Supported embodiment and differences from the selected recording source.
- Offline evaluation inputs, expected outputs, and known unsupported cases.

Do not assume that an action vector with the right length is compatible.
Likewise, a video label does not supply expert actions. If the current data
cannot meet the model's contract, keep it annotation-only or select a genuinely
compatible permitted source.

**Ready to continue when:** one reviewed input/output profile and a runnable,
versioned environment are documented. A framework installed successfully is not
yet a reproduced model result.

## 3. Add an isolated offline inference path

Keep the existing mock mode available for regression testing. Add a separate
adapter rather than changing template output to look like model inference.

The proposed adapter should:

- Load only the explicitly selected model/configuration.
- Build observations from declared source channels/camera segments.
- Preserve the exact instruction revision and preprocessing identity.
- Return actual model output or an explicit unsupported/error result.
- Validate dimensions, finite values, units, horizon, and declared bounds before
  downstream use. Never silently clamp an invalid output into a passing result.
- Save input references, model/config revisions, seed where relevant, outputs,
  rejected outputs, and measured timing.
- Keep execution disabled and avoid importing hardware interfaces.

Some VLA policies predict actions directly. They do not have to pass through the
current six-step symbolic template. If a hierarchical planner is used, document
which stage produced intent, grounding, and actions; do not claim decomposition
from an action tensor alone.

**Ready to continue when:** one fixed offline input runs reproducibly, malformed
inputs/outputs are rejected by tests, and no output can reach a controller.
Only then report actual inference timing for the measured environment.

## 4. Evaluate before fine-tuning

Keep source/episode groups together when splitting data, including shared media,
derived clips, repeated recordings, and related annotation revisions. Avoid
putting views of the same episode into both development and evaluation sets.
The publisher's `train` label is not an independent held-out experiment.

Agree on task and failure definitions before measuring results:

- Recording/input failure: unavailable media, bad timing, unknown mapping.
- Interface failure: missing observations, incompatible units, invalid output.
- Model/task failure: an eligible evaluated prediction or attempt fails the
  declared criterion.
- Environment/controller failure: execution setup fails independently of intent.

Report eligible cases, unsupported/skipped cases, execution errors, and actual
task outcomes separately. Offline action comparison is meaningful only with
compatible expert targets; it is not the same as closed-loop task success.
Where applicable, compare against the unchanged baseline and a simple declared
reference behavior rather than only a newly tuned system.

**Ready to continue when:** results have fixed inputs/configuration, clear
denominators, saved failures, and a held-out evaluation procedure. Mock plans and
synthetic action profiles must never enter expert-action training targets.

## 5. Try one controlled simulation task

Use one documented environment/robot/task with known resets and a concrete
success condition. Do not build a second general simulator stack as a side
effect of model integration.

First verify a non-model reference behavior and the observation/action mapping.
Then test the baseline policy with:

- Known joint/gripper conventions and explicit control timing.
- Verified scene/frame/calibration assumptions for any grounded plan.
- Rejection of invalid, stale, mismatched, or out-of-bounds actions.
- A bounded episode duration and explicit stop/error handling.
- Saved model, environment, reset, and seed identities.
- Original rollout evidence kept distinct from synthetic adapter fixtures.

**Ready to continue when:** actual closed-loop trials can be replayed and judged
against the declared success predicate. A simulation adapter parsing correctly
does not satisfy this stage.

## 6. Consider targeted data collection or fine-tuning

Use categorized baseline failures to decide what new data would help. A
checkpoint-load error is not evidence that more demonstrations are needed.
A task failure alone does not establish that fine-tuning is the right remedy.

If tuning is justified, agree on permission, compatible real action targets,
annotation quality, split groups, training configuration, and a fixed evaluation
set before running it. Compare with the unchanged baseline using the same
evaluation procedure, retaining negative results and failure categories.

The selective-demonstration comparison in the
[research direction](research-direction.md) is one way to test whether
collection or filtering is justified before committing to either: train on all
eligible demonstrations, a filtered subset, and a size-matched random subset,
holding training setup and evaluation scenes fixed. Augmentation (MimicGen-style
pose-conditional transforms, UMI end-effector-relative representation) is a
related option that needs simulation replay and observation/action consistency
before its outputs can be trusted as training data.

This is a later research decision, not a required feature of the review tool.

## Hardware is a separate decision

No step above authorizes motion on the physical arm. Hardware work needs the
arm/control owners' approval, verified mappings and calibration, appropriate
operating limits, and an independently reviewed stop/safety procedure.
Neither an approved label nor a passing model output validator supplies those.

The current repository remains a recording-review and offline/mock tool until
that separate work is explicitly scoped and implemented.

## Suggested next contributions

1. Finish the device checklist and document one permitted team export.
2. Write the baseline model/input/output profile with the policy owners.
3. Add the isolated inference adapter and output-rejection tests.
4. Record one reproducible offline run and a small held-out evaluation.
5. Decide whether simulation, new collection, or tuning is justified by results.

There are no calendar promises here: each step depends on evidence from the
previous one. The [current status](progress.md), [code walkthrough](../code-walkthrough.md),
and [task contract](../data/task-interface-contract.md) provide the starting point.
