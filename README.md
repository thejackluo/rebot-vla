# ReBot VLA

**Demonstration review, recording validation, audio labels, and a foundation for policy evaluation.**

Georgia Tech VIP Autobots · F1 ArmBuild / ArmVLA

The long-term goal is language-conditioned tabletop manipulation with ReBot. The immediate goal is a hardware-independent workflow: inspect a public robot episode, validate its recording, record spoken labels against its video, and export a reviewable evidence packet.

## Current status

This repository is **not a working ReBot VLA policy**. No tested checkpoint or model environment is available, and no team demonstration dataset has been supplied for this workflow.

- **Existing, unvalidated starting point:** [`03_validation_harness/`](03_validation_harness/) contains a teammate-recommended checker and synthetic fixture generator. Their behavior has not been independently verified in this documentation pass.
- **Reference material, not our new implementation:** [`reBot-main/`](reBot-main/) is a user-supplied snapshot of the team's arm/control/calibration repository. Its code was inspected, not executed. It is currently untracked in this checkout; its availability in a remote clone must not be assumed.
- **Scaffolded/specification only:** data pipeline, episode review workbench (including manual text/audio/error review), validation harness, and offline VLA harness.
- **Existing team research:** [`data-collection-background.md`](data-collection-background.md), authored by Achyut Venkatesh.

Use the [progress tracker](docs/planning/progress.md) for implementation and evidence status. A checked-off plan item is not a substitute for a saved test result.

## Four connected components

Implementation agents should start at [docs/milestones/README.md](docs/milestones/README.md). There are exactly four parallel milestone files with fixed boundaries/tests; the local SPEC.md files below are pointers only. See the [proposed commit plan](docs/planning/commit-plan.md) before launching four worktrees.

1. **[`01_data_pipeline/`](01_data_pipeline/SPEC.md):** public-data adapters, future collector integration, shared records, persistence, and exports.
2. **[`02_episode_review/`](02_episode_review/SPEC.md):** one workbench combining video/traces, manual text labels, audio recording, and human error review.
3. **[`03_validation_harness/`](03_validation_harness/SPEC.md):** existing checks plus the proposed isolated-defect validation harness and reports.
4. **[`04_vla_harness/`](04_vla_harness/SPEC.md):** mock/offline policy interfaces and future prompt-to-task-to-controller mapping. No autonomous rollout or hardware execution in the first version.

Proposed flow: public data now, Janhavi's collector/team `data-collect` exports when available → pipeline → validation → episode/text/audio/error review → approved export → future policy experiments. Exact identity/interface of Janhavi's collector still needs confirmation against the locally inspected source; do not build a duplicate collector. Video-only labels do not supply missing robot actions, and fine-tuning remains conditional on compatibility.

The four-milestone completion target is a **working local visual demo on the pinned public dataset**, not merely four isolated modules. Milestone 2 owns real-service wiring, controlled fault results, saved/reopened labels/exports, and a visibly mock task plan. The pipeline also accepts [simulation exports](docs/data/simulation-interface-contract.md); actual simulator execution and real VLA training remain separate future work.

## Setup (one command)

Requires [Miniconda](https://docs.conda.io/projects/conda/en/latest/user-guide/install/index.html) (or Python 3.13 with pip). From the repository root, this one command creates the `rebot-vla` environment with every dependency for the committed tooling — Python 3.13, numpy, pandas, pyarrow (Parquet), matplotlib, PyYAML, and OpenCV:

```powershell
conda env create -f environment.yml
```

Activate it before running anything (a shell setting, not another install):

```powershell
conda activate rebot-vla
```

**Prefer pip?** `python -m pip install -r requirements.txt` installs the same packages. Use `python -m pip` so `python` and `pip` cannot point at different interpreters.

**What the command does not install:** `00_data-collect/leader-follower/` is team ROS 2 code for the robot computer (ROS 2 Jazzy + Dynamixel hardware) and is intentionally ignored in this repository. The optional video-sync check also needs `ffprobe` on `PATH` (`winget install Gyan.FFmpeg`, `brew install ffmpeg`, or `sudo apt install ffmpeg`).

> A smoke run succeeded on one Windows machine with Python 3.13. Installation on other platforms is still unverified, and no application launcher exists yet.

## Smoke test (unverified recipe)

These commands exercise the existing checker and run from the repository root:

```powershell
python 03_validation_harness/make_fake_dataset.py --out local_data/fake_dataset
python 03_validation_harness/check_episodes.py --root local_data/fake_dataset --urdf local_data/fake_dataset/fake_robot.urdf --labels local_data/fake_dataset/labels.csv --out local_results/fake_smoke
```

The measured smoke run reported `12 episodes: 3 pass, 6 warn, 3 fail` and wrote `local_results/fake_smoke/summary.md` plus CSV and PNG reports. Reproduce it rather than copying counts into slides; expected detection counts must be measured, not copied from previous notes or slides.

The generated data is **synthetic joint signals**, not a physics-based pick-and-place rollout. Generated videos, if available, are random imagery rather than robot footage. Keep generated data and personal audio local; do not stage these output folders for publication.

### Before using a public dataset

- Select a small accessible sample and record its source, revision, license, and selected episodes.
- Inspect channel meanings, per-channel units, camera segmentation, and timing before enabling physical thresholds or tracking comparisons.
- Keep raw recordings unchanged. Store annotations and reports separately.
- Treat unavailable checks as unavailable, not passing.
- A clean recording does not establish task success, training suitability, ReBot compatibility, or policy performance.

## Documentation

- [Four parallel implementation milestones](docs/milestones/README.md)
- [Frozen shared interface and fixture](docs/data/parallel-contract.md)
- [Commit and integration plan](docs/planning/commit-plan.md)
- [Documentation index](docs/README.md)
- [Architecture and scope](docs/architecture.md)
- [Shared data contract](docs/data/data-contract.md)
- [Natural-language task output contract](docs/data/task-interface-contract.md)
- [LeRobot recording, video, and label handoff](docs/data/lerobot-interface-contract.md)
- [Simulation input contract](docs/data/simulation-interface-contract.md)
- [First public dataset: SO-101 real manual](docs/data/dataset-profile.md)
- [Team repositories and ReBot integration](docs/data/repository-integration.md)
- [Team scope and handoffs](docs/planning/team-handoffs.md)
- [Execution plan and progress](docs/planning/progress.md)
- [Implementation stories, tests, and Spring 2027 roadmap](docs/planning/roadmap.md)
- [Demo, evidence, and presentation checklist](docs/planning/demo-and-evidence.md)
- [Open design decisions](docs/planning/design-decisions.md)

## Team boundaries and attribution

Achyut's background study supports the collection-method decision. Jack's proposed contribution is the review/annotation tooling, validation experiments, and reproducible handoff. The existing checker is a teammate-recommended starting point; its exact author and reuse permission still need confirmation.

The arm repository owns robot control/calibration. Jack also identifies Janhavi's collector as an existing upstream producer. The locally inspected `data-collect` source provides a CSV recording handoff; whether it is that same collector, and its camera/mapping/runtime readiness, need confirmation. Consume existing exports rather than replace recording/control stacks. See [integration notes](docs/data/repository-integration.md).

Do not publish private team code, calibration captures, or third-party media without permission. No hardware commands are needed for the first demo. The supplied arm snapshot includes hazardous operations; do not treat a reviewer, model-output check, or mock harness as a hardware safety system.
