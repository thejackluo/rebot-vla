# Research direction: selective demonstrations, diffusion policies, and augmentation

This page captures the research question Jack refined during the Fall 2026
semester and the thinking that followed. It is a planning document, not a
statement of results. Nothing here has been trained, simulated, or run on the
physical arm; the current [mock harness](../../04_vla_harness/readme.md) returns
symbolic template plans and never moves the robot.

## The question

Working on the data pipeline changed the question. Earlier in the semester the
goal was "pick a VLA model for ReBot." Reviewing recordings made it concrete:

> A recording can have the right timestamps and show a successful grasp, but the
> policy still has to figure out which parts of the motion are worth copying.

So the next research question is: **can a policy finish a task more often by
being more selective about which demonstrations it trains on?** This sits one
step before model choice. It is about data, not architecture.

## The proposed experiment

A three-way comparison on one policy (ACT or Diffusion Policy) and one public
dataset, holding training setup and test scenes fixed:

1. Train on all eligible demonstrations.
2. Train on a filtered subset.
3. Train on a random subset of the same size as the filtered subset.

The comparison of interest is runs 2 and 3: at equal dataset size, does the way
demonstrations are selected matter? Keeping the training configuration and the
evaluation scenes identical is what makes the selection method the thing being
measured. This has not been run yet.

What "eligible" and "filtered" mean must be defined before the experiment, not
discovered after results look good. The [roadmap](vla-roadmap.md) stage 4 rules
still apply: fixed inputs, clear denominators, saved failures, and a held-out
evaluation split that keeps source episodes together.

## Diffusion VLA thinking

Jack's interest moved toward diffusion-style action generation, with Diffusion
Policy as the practical first choice and π₀ / π₀.₅ (Physical Intelligence) as
the flow-matching reference.

### The image-generation analogy

Diffusion Policy clicked because of image generation: start from noise and
iteratively turn it into something usable, except the output is a short sequence
of actions instead of an image. The relevant parts for manipulation:

- **Action chunks, not single steps.** The model predicts a horizon of actions
  together, which gives the sequence temporal coherence. A single next-action
  regressor can chatter or zig-zag; a chunk tends to produce a smoother, more
  consistent short trajectory.
- **Multimodality.** Denoising can represent several plausible continuations
  where a point estimate collapses them into one. For recovery motions, having
  more than one way to continue may matter.
- **Iterative refinement.** Noise is reduced over steps rather than a single
  forward pass producing the answer.

### Flow matching versus classic diffusion

π₀ and π₀.₅ use flow matching, which regresses a velocity field along a
straight-line interpolation between noise and data. Jack's reading: it is a
simpler path than the full DDPM schedule and may need fewer denoising steps at
inference time. That matters on limited hardware.

### Language conditioning

The attractive property for ReBot is giving the policy a language label for the
skill without spelling out the arm's position at every timestamp. That is
different from the SayCan observation Jack keeps returning to: "pick up the blue
block" can be the correct high-level step even when the low-level grasp fails.
Symbolic plan correctness and action-level execution are separate; a diffusion
policy producing actions does not by itself prove the symbolic step succeeded.

### Open questions before choosing a model

- What can actually run fast enough on the available setup? A policy that needs
  many denoising steps or a large model may not meet a realistic control rate.
- Joint targets versus end-effector-relative actions. UMI represents motion
  relative to the end effector, which connects to the transferability question
  in the report and to augmentation (below). This choice is not settled.
- Whether to condition on a single language label or a more structured task
  record. The harness already separates an instruction from grounded plan steps.

The working plan is to get ACT or Diffusion Policy running on one task before
spending more time choosing among VLA variants. No checkpoint has been installed
or run.

## Data augmentation thinking

Augmentation is the natural partner to the selective-demonstration question:
with few demonstrations, transforming the ones you have is cheaper than
collecting more, but only if the transforms stay physically and semantically
meaningful.

### MimicGen: pose-conditional transformation

MimicGen transforms a demonstration by moving the object and adjusting the part
of the trajectory that depends on that object's pose, while leaving the rest
(for example, the destination) unchanged. Two conditions make this trustworthy:

- The transform must be replayed in simulation to check the arm can actually
  reach and complete the grasp.
- The transformed observations must still match the transformed actions. If the
  actions are moved but the observations are not, the training example teaches
  the policy to act on a state it will never see.

### UMI: end-effector-relative representation and latency

UMI's handheld gripper is appealing, but the part Jack wants to use first is
representing motion relative to the end effector and accounting for latency. A
frame from before the grasp and a gripper command from after it can each look
correct alone and be inconsistent when paired. Relative-to-end-effector actions
make geometric augmentation more coherent than raw joint angles, because a
rigid transform of the scene maps cleanly to a transformed end-effector motion.

Those latency offsets have not been measured on the leader-follower setup yet.
Measuring them is a prerequisite to trusting any time-shifted or transformed
training pair.

### Diversity versus smoothness

A risk from [Is Diversity All You Need] is that the smoothest demonstrations may
all start from the same narrow initial condition. Keeping only those produces a
cleaner-looking dataset and a policy that cannot handle the object near an edge.
The same tension shows up in the checker: a "correction spike" that looks like
noise on a jerk score might be exactly the recovery the policy should learn.
Separating variation that teaches from variation that is just operator noise is
still open.

### What augmentation must preserve

Augmentation inherits the pipeline's existing rules:

- Keep original and augmented records distinct; do not relabel synthetic
  transforms as expert demonstrations.
- Preserve source identity, channel names, units, clocks, and a pointer back to
  the original episode.
- Record the transform parameters and the replay/validity check that was run.
- Never let a transformed action reach a controller without verification.

## Where this connects to the current code

- The [data pipeline](../../01_data_pipeline/readme.md) already preserves channel
  names, units, clocks, and source identity, which is the substrate augmentation
  and selection both need.
- The [validation harness](../../03_validation_harness/readme.md) can flag
  malformed or invalid samples, but it does not yet judge demonstration quality
  or produce a selection score. Setting a smoothness threshold is explicitly not
  settled; see [research-to-checks](../research-to-checks.md).
- The [VLA roadmap](vla-roadmap.md) stage 6 already reserves targeted collection
  and fine-tuning as a later, evidence-justified decision. Selection and
  augmentation are ways to justify or avoid that decision.

## Honest status

- No policy has been trained or evaluated.
- The selective-demonstration experiment is designed, not run.
- Diffusion Policy and flow matching are reading-level understanding, not
  implemented results.
- Augmentation is conceptual; no transform, simulation replay, or latency
  measurement exists yet.

The next concrete step remains the one the journal settled on in September:
reproduce one observation-action pair and save the log, then one manipulation
rollout, before assuming a model needs fine-tuning.

## Suggested report placement

- **Current research direction:** the selective-demonstration question and the
  three-way experiment.
- **Learning Point 1:** smoothness/diversity/covariate-shift concerns from the
  December journal entries.
- **Future Plans:** the diffusion-policy baseline, then the augmentation and
  selection comparison once real ReBot recordings exist.

[Is Diversity All You Need]: https://arxiv.org/abs/2411.17743
