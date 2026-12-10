# Team scope and handoffs

Status: context and proposed interfaces. Jack supplied notebook/October-plan summaries; those earlier slides and current individual implementations have not been independently inspected in this pass.

## Where this project fits

Autobots themes overlap; they are not exclusive engineering teams:

- F1 ArmBuild / ArmVLA: manipulation, teleoperation, demonstrations, and policy learning.
- F2 ManipuGlove: a potential wearable demonstration source.
- F3 EgoMap: scene/object context and spatial reasoning.
- F4 Mobile Autonomy: mapping/localization/navigation.

The immediate task is stationary tabletop manipulation infrastructure. Navigation, a full scene graph, and a mobile robot are not prerequisites for reviewing and labeling an episode.

## Assigned versus proposed work

Jack's supplied October-plan summary assigns him organizing/storing demonstrations, while the broader notebook includes natural-language/VLA exploration. Review, action labeling, validation, and export are a coherent extension of that data-pipeline direction.

The supplied context associates Janhavi with demonstrations and policy learning, Nishant with model research/ROS/planning, Tristan with teleoperation/interfaces, Aimee with the arm/API, Tatenda with collection, and Achyut with cameras/collection research/scene context. These are contextual descriptions, not proof of ownership, completed code, or new assignments.

Confirm current ownership before implementing training or task planning that may duplicate another person's work.

## Proposed handoffs

### Recording/teleoperation owners → review tools

Provide a small raw export, ordered channels, units, actual command meanings, camera segments, clock metadata, and available outcomes. Preserve raw leader measurements separately from mapped commands and measured follower state.

Jack confirms Janhavi already has a data collector. Treat it as an upstream module to integrate, not work to duplicate. Request its path/version and a minimal export; establish whether it is the locally inspected `data-collect` checkout or a separate producer before assigning its adapter.

Intended handoff: Janhavi's collector/recording team → [data pipeline](../../01_data_pipeline/readme.md) → [recording validation](../../03_validation_harness/readme.md) → [episode review](../../02_episode_review/readme.md) → approved export → policy owners. Source availability/capabilities remain explicit while public data supports the initial implementation.

### Achyut's research ↔ Jack's tools

Collection-method research informs which signals and annotation fields matter. The tooling supplies measurable recording/labeling limitations, examples, and review evidence for the research discussion. Preserve Achyut's authorship of the existing study.

### Review tools → policy owners

Provide versioned annotation/export manifests, approved instructions and action segments, compatible observation/action references where available, split groups, review coverage, exclusions, and an error-analysis packet. Agree on the target model before promising a training-ready format.

### Policy/planning owners → arm/control owners

Confirm action representation, frame/normalization, timing, gripper mapping, controller behavior, and execution gates. Joint-vector shape alone is not an interface agreement.

### Language decomposition → planning integration

Jack's future prompt decomposition can provide structured task steps, object references, and completion conditions. Coordinate that contract with Nishant's planning work and Janhavi's policy inputs. Grounding and controller mapping, not text alone, determine whether a step can lead to executable joint targets.

### Entire team → evaluation

Agree on task definitions, success conditions, attempt budgets, outcome labels, failure categories, held-out conditions, and what can be shared publicly.

## First coordination questions

- Which recorder/export currently works, and who owns a pilot sample?
- Which learning algorithm/checkpoint is actually being pursued, by whom?
- What are the measured versus proposed hardware/simulation capabilities?
- Which labels condition training: whole-task instructions, phases, or both?
- Who reviews failures and approves data inclusion?
- Who owns task decomposition versus motion/control mapping?

No answer is assumed by these documents. Keep these boundaries visible in the presentation: research plans, source-inspected code, and verified outcomes are different evidence levels.

## Contracts to review together

- Recording/teleoperation → Jack → policy team: [LeRobot and annotation handoff](../data/lerobot-interface-contract.md).
- Language/policy → planning → arm/control: [task-output and execution handoff](../data/task-interface-contract.md).
- Shared IDs, findings, outcomes, and review decisions: [application data contract](../data/data-contract.md).

The locally inspected recorder now provides source evidence beyond the earlier notebook summaries; see [repository integration](../data/repository-integration.md). That does not establish that its camera/mapping/training handoffs are complete.
