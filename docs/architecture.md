# Architecture and scope

Status: specified. The existing checker and supplied arm snapshot are source-inspected, not runtime-validated.

## Objective

Build a laptop workflow that helps a human inspect demonstrations, evaluate recording integrity, attach spoken language labels to video, and prepare reproducible offline policy experiments.

The first input is public data, not a presumed ReBot recording. The eventual research question is whether reviewed demonstrations improve manipulation-policy performance; the first delivery tests tooling and interfaces, not that hypothesis.

## One connected workflow

1. **Dataset adapter:** reads an explicitly supported dataset revision without altering it.
2. **Episode bundle:** provides source references, camera segments, ordered channels, timestamps, instruction, and available outcome.
3. **Validation harness/checker:** produces structured findings and per-check availability.
4. **Reviewer:** displays footage and traces with those findings and stores human decisions.
5. **Audio/action labels:** records short narration clips or text-only labels, anchors them to selected video intervals, and stores reviewed instructions, action phases, and outcomes.
6. **Error analysis:** links recording findings and separately reviewed task failures/recoveries to evidence, preserving uncertainty and reviewer decisions.
7. **Evidence/training handoff:** exports provenance, reports, annotations, exclusions, and compatible data references for a declared purpose.
8. **Offline policy harness:** later consumes declared compatible observations and instructions; validates and logs outputs without controlling a robot.

The viewer and checker share records rather than parsing each other's prose. Audio labels reference episode IDs and video time, not joint-array offsets. A policy adapter must explicitly declare its action semantics; matching vector lengths is insufficient.

The first selected source is [SO-101 real manual](data/dataset-profile.md), pinned by revision. Its metadata declares two video cameras, mixed arm/gripper units, and no audio; labeling is explicitly post-hoc.

Simulation feeds the same pipeline through native simulated LeRobot data or the [direct simulation-export contract](data/simulation-interface-contract.md). Preserve engine/model/seed, per-stream simulation clocks/rates, and outcome evidence. The first release needs adapter tests, not a new simulator or a claim of a physics rollout.

The future team source is the existing collector, including Janhavi's producer per Jack's update and the locally inspected `data-collect` CSV interface. Confirm whether they are the same implementation before fixing its adapter. Collection stays upstream; this project consumes exports rather than duplicates the recorder.

## Natural language to joint targets: future harness stage

Jack's language-to-motion goal belongs inside the [VLA harness](components/vla-harness.md), not in the audio recorder. The proposed hierarchical path is:

Prompt → structured task/subgoals → scene-grounded object/target references → skill or policy selection → verified controller/kinematic mapping → joint targets plus separate gripper command.

Grounding requires scene observations, calibration, frames, and robot/controller conventions. Text does not uniquely specify joint positions. Missing/ambiguous targets block planning; a language model's suggested coordinates are not measurements. Some future policies may predict low-level actions directly instead of using this hierarchy; record which execution path is under test.

The first delivery may define/test a task-plan record with fixtures but does not command a robot. Coordinate decomposition and execution interfaces with Nishant and policy inputs with Janhavi. See [team handoffs](planning/team-handoffs.md).

## First delivery

- One public dataset adapter and a small fixed sample.
- One episode displayed with available state/action traces.
- Structured findings with pass/warn/fail and explicit skipped/error states.
- Deterministic fault tests with controls.
- Microphone start/stop, a selected video interval, editable label text, and annotation export.
- Manual task/action segments and reviewed error evidence, with annotation-only export when action targets are unavailable.
- Mock-tested policy contract and run logs if the integrated review path is working.

## Not required for the first delivery

- Model training, a verified VLA checkpoint, or real-model inference.
- ReBot motion, live teleoperation, CAN access, or ROS bring-up.
- Physics-based grasping, simulation-data generation, or 50–100 new episodes.
- Automatic action recognition from silent video.
- Automatic training approval or deletion of recordings.
- Cloud accounts, multi-user collaboration, or a complex speech service.

## Team interfaces

- **Achyut's research:** source-backed comparison of collection methods. Link the study; do not relabel it as Jack's contribution.
- **Jack's proposed tools:** reviewer, annotation flow, validation experiments, and reproducible evidence.
- **Recording owners:** supply raw commands, observations, clocks, and task labels; proposed integration remains pending.
- **Arm/calibration owners:** own command conventions, robot models, operating constraints, and hardware approval.
- **Policy owners:** confirm checkpoint requirements and evaluation assumptions before any model result is claimed.

## Proposed implementation boundaries

Four component folders now carry local specifications:

- [`01_data_pipeline/`](../01_data_pipeline/readme.md): source adapters, shared record/workspace storage, and export.
- [`02_episode_review/`](../02_episode_review/readme.md): one workbench for video/traces, manual text/audio labels, and task-error review.
- [`03_validation_harness/`](../03_validation_harness/readme.md): existing prototype plus proposed isolated validation harness.
- [`04_vla_harness/`](../04_vla_harness/readme.md): offline/mock interfaces and future grounded task decomposition.

Audio/error review are consolidated into the workbench; export is consolidated into the pipeline. No separate recorder, audio app, error-review app, or training stack is needed. The new folders contain specs, not executable modules; keep the supplied arm/collector code unchanged.

Proposed deployment: a local browser interface for review/recording and a small local service for source indexing, validation jobs, and sidecar persistence. This is a design recommendation, not an installed stack or selected framework.

Keep dataset adapters, validation, annotation storage, and exports usable independently of UI state. The browser renders records and captures user actions; it must not modify raw files or directly control the robot. A single shared record layer prevents separate components from inventing incompatible IDs/time conventions.

The parallel release assignments now specify one local FastAPI/Uvicorn + vanilla-browser stack rather than leaving each worker to choose a framework. Verify/pin tested versions during implementation; changing this decision requires integrator review. Do not require the robot's software stack to open a recorded episode. See [open design decisions](planning/design-decisions.md).

Implementation authority is now [four parallel milestone files](milestones/readme.md) and the [frozen boundary](data/parallel-contract.md). Workers start independently against fixture dictionaries/doubles. Milestone 2 then owns final actual-service/public-data visual composition and its test runner after merge; it is not complete at the independent-test stage. This is not a fifth milestone. The old story roadmap remains supporting rationale.

The first-release application stack is fixed for these assignments: Python services and a FastAPI/Uvicorn local composition layer with vanilla browser UI. This is a specification choice, not a claim that dependencies or an application have been installed. Numbered ownership roots contain normal importable package names.

## Shared invariants

- Raw data is read-only; corruption tests use separate fixtures or copies.
- Unknown units and unavailable clocks stay unknown.
- Recording integrity, task outcome, label approval, and training eligibility are separate.
- Every measurement has units, a population/denominator, and input/config provenance.
- Synthetic, simulated, and physical sources remain distinguishable.
- Microphone capture is explicit, visible, local by default, and never starts on page load.
- No policy output reaches a robot in the initial implementation.
- Recording defects, failed tasks, and model/interface failures have different meanings and remain separate.
- Human video/audio annotations do not invent missing robot action supervision.
