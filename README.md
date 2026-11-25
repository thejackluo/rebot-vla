# ReBot VLA

**Demonstration review, recording validation, audio labels, and a foundation for policy evaluation.**

Georgia Tech VIP Autobots · F1 ArmBuild / ArmVLA

The long-term goal is language-conditioned tabletop manipulation with ReBot. The immediate goal is a hardware-independent workflow: inspect a public robot episode, validate its recording, record spoken labels against its video, and export a reviewable evidence packet.

## Current status

This repository is **not a working ReBot VLA policy**. No tested checkpoint or model environment is available, and no team demonstration dataset has been supplied for this workflow.

- **Existing, unvalidated starting point:** [`data_checker/`](data_checker/) contains a teammate-recommended checker and synthetic fixture generator. Their behavior has not been independently verified in this documentation pass.
- **Reference material, not our new implementation:** [`reBot-main/`](reBot-main/) is a user-supplied snapshot of the team's arm/control/calibration repository. Its code was inspected, not executed. It is currently untracked in this checkout; its availability in a remote clone must not be assumed.
- **Specified, not implemented:** episode reviewer, validation harness, audio-labeling workflow, and offline VLA harness.
- **Existing team research:** [`data-collection-background.md`](data-collection-background.md), authored by Achyut Venkatesh.

Use the [progress tracker](docs/planning/progress.md) for implementation and evidence status. A checked-off plan item is not a substitute for a saved test result.

## Four connected components

1. **[Episode reviewer](docs/components/episode-reviewer.md):** video, state/action traces, findings, and human review decisions.
2. **[Validation harness](docs/components/validation-harness.md):** isolated recording defects, expected findings, controls, and regression tests.
3. **[Audio and action labeling](docs/components/audio-labeling.md):** record short spoken labels, define action segments, and review text/outcomes. Manual text is the minimum path; transcription is optional.
4. **[VLA harness foundation](docs/components/vla-harness.md):** explicit observation/action interfaces, mock-tested output validation, and reproducible logs. A future prompt-to-task-to-controller stage connects language to grounded motion targets; no autonomous rollout or hardware execution exists in the first version.

Proposed flow: public episode → inspect → validate → record/review action labels and errors → export evidence. [Error analysis](docs/components/error-analysis.md) and [training handoff](docs/components/training-export.md) connect these components to future data collection and learning. Video-only labels do not supply missing robot actions; fine-tuning remains conditional on data/model compatibility.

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

**What the command does not install:** `data-collect/leader-follower/` is team ROS 2 code for the robot computer (ROS 2 Jazzy + Dynamixel hardware) and is intentionally ignored in this repository. The optional video-sync check also needs `ffprobe` on `PATH` (`winget install Gyan.FFmpeg`, `brew install ffmpeg`, or `sudo apt install ffmpeg`).

> A smoke run succeeded on one Windows machine with Python 3.13. Installation on other platforms is still unverified, and no application launcher exists yet.

## Smoke test (unverified recipe)

These commands exercise the existing checker and run from the repository root:

```powershell
python data_checker/make_fake_dataset.py --out local_data/fake_dataset
python data_checker/check_episodes.py --root local_data/fake_dataset --urdf local_data/fake_dataset/fake_robot.urdf --labels local_data/fake_dataset/labels.csv --out local_results/fake_smoke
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

- [Documentation index](docs/README.md)
- [Architecture and scope](docs/architecture.md)
- [Shared data contract](docs/data-contract.md)
- [Natural-language task output contract](docs/task-interface-contract.md)
- [LeRobot recording, video, and label handoff](docs/lerobot-interface-contract.md)
- [First public dataset: SO-101 real manual](docs/dataset-profile.md)
- [Team repositories and ReBot integration](docs/repository-integration.md)
- [Team scope and handoffs](docs/team-handoffs.md)
- [Execution plan and progress](docs/planning/progress.md)
- [Spring 2027 roadmap](docs/planning/roadmap.md)
- [Demo, evidence, and presentation checklist](docs/planning/demo-and-evidence.md)
- [Open design decisions](docs/planning/design-decisions.md)

## Team boundaries and attribution

Achyut's background study supports the collection-method decision. Jack's proposed contribution is the review/annotation tooling, validation experiments, and reproducible handoff. The existing checker is a teammate-recommended starting point; its exact author and reuse permission still need confirmation.

The arm repository owns robot control/calibration. The locally inspected `data-collect` source provides a CSV recording handoff; camera export, action mapping, and runtime validation remain integration questions. This project should consume those exports rather than replace the control stacks. See [integration notes](docs/repository-integration.md) for verified versus supplied information.

Do not publish private team code, calibration captures, or third-party media without permission. No hardware commands are needed for the first demo. The supplied arm snapshot includes hazardous operations; do not treat a reviewer, model-output check, or mock harness as a hardware safety system.
