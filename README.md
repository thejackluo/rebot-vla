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

Use the [progress tracker](docs/progress.md) for implementation and evidence status. A checked-off plan item is not a substitute for a saved test result.

## Four connected components

1. **[Episode reviewer](docs/episode-reviewer.md):** video, state/action traces, findings, and human review decisions.
2. **[Validation harness](docs/validation-harness.md):** isolated recording defects, expected findings, controls, and regression tests.
3. **[Audio labeling](docs/audio-labeling.md):** record short spoken labels while viewing a video; review text and export timed annotations. Manual text is the minimum path; transcription is optional.
4. **[VLA harness foundation](docs/vla-harness.md):** explicit observation/action interfaces, mock-tested output validation, and reproducible logs. No autonomous rollout or hardware execution in the first version.

Proposed flow: public episode → inspect → validate → record/review labels → export evidence. A later policy adapter consumes only explicitly approved, compatible inputs.

## Existing checker: unverified smoke-test recipe

These commands use the existing scripts and run from the repository root. Python dependencies are declared in [`requirements.txt`](requirements.txt) and in the conda environment [`environment.yml`](environment.yml). A smoke run succeeded on one Windows machine with Python 3.13; installation on other platforms is still unverified. No application launcher exists yet.

```powershell
conda env create -f environment.yml   # or: python -m pip install -r requirements.txt
conda activate rebot-vla
```

```powershell
python data_checker/make_fake_dataset.py --out local_data/fake_dataset
python data_checker/check_episodes.py --root local_data/fake_dataset --urdf local_data/fake_dataset/fake_robot.urdf --labels local_data/fake_dataset/labels.csv --out local_results/fake_smoke
```

Expected output *files*, if execution succeeds: `report.csv`, `summary.md`, and optional plots. Expected detection counts must be measured, not copied from previous notes or slides.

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
- [Team repositories and ReBot integration](docs/repository-integration.md)
- [Execution plan and progress](docs/progress.md)
- [Spring 2027 roadmap](docs/roadmap.md)
- [Demo, evidence, and presentation checklist](docs/demo-and-evidence.md)

## Team boundaries and attribution

Achyut's background study supports the collection-method decision. Jack's proposed contribution is the review/annotation tooling, validation experiments, and reproducible handoff. The existing checker is a teammate-recommended starting point; its exact author and reuse permission still need confirmation.

The arm repository owns robot control/calibration; the team's `data-collect` repository is the intended recording handoff, pending inspection. This project should consume their exports rather than replace their control stacks. See [integration notes](docs/repository-integration.md) for verified versus supplied information.

Do not publish private team code, calibration captures, or third-party media without permission. No hardware commands are needed for the first demo. The supplied arm snapshot includes hazardous operations; do not treat a reviewer, model-output check, or mock harness as a hardware safety system.
