# ReBot VLA

**Local robot-recording inspection, annotation storage/export, and mock task planning.**

Georgia Tech VIP Autobots · F1 ArmBuild / ArmVLA

## What can I run now?

As checked on **December 8, 2026** (snapshot `d3cf002`), `main` contains runnable:

- **M1 — Data pipeline:** source adapters, versioned annotation storage, export/reopen, and public-dataset preparation.
- **M3 — Validation:** recording-integrity checks, synthetic fixtures, and CSV/Markdown/PNG/JSON reports.
- **M4 — Mock harness:** two deterministic task templates, approved-instruction binding, action rejection tests, and saved run evidence.

**The M2 browser workbench is still on `impl/m2-episode-review`, not in this checkout.** On `main`, `02_episode_review/` contains its specification, not `run.py`. Start with the command-line walkthrough below; there is no integrated browser app to launch from `main` yet.

This is **not a trained VLA policy or robot controller**. Nothing below needs a robot, GPU, ROS, private team checkout, or model download. Mock plans never authorize execution.

## 1. Get the project and set up Python

Install [Git](https://git-scm.com/downloads) and [Miniconda](https://docs.conda.io/projects/conda/en/latest/user-guide/install/index.html), then open a terminal. On Windows, use **Miniconda PowerShell Prompt** so `conda` is available.

```powershell
git clone https://github.com/thejackluo/rebot-vla.git
cd rebot-vla
conda env create -f environment.yml
conda activate rebot-vla
python --version
```

If you already have the repository, open its existing folder instead of cloning another copy. Run **all subsequent commands from the repository root**: the folder containing this README and `environment.yml`. Python should report **3.13.x**.

Activate `rebot-vla` again whenever you open a new terminal. If the environment already exists, use `conda activate rebot-vla` rather than creating it again. To pick up newly added dependencies in an older environment, run `conda env update -f environment.yml`.

<details>
<summary>Alternative: Python 3.13 + pip, without conda</summary>

From the repository root, using your Python 3.13 interpreter:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS/Linux, activate with `source .venv/bin/activate` instead. If PowerShell blocks activation, call `.\.venv\Scripts\python.exe` in place of `python`; no execution-policy change is required.

</details>

The root dependencies cover the command-line components and now include the public-data downloader and browser-service dependencies. Installing those dependencies does **not** bring the unmerged UI source into this checkout. The walkthrough was exercised in an existing Windows environment with Python 3.13.5; a completely fresh environment installation and other operating systems remain unverified.

## 2. First run: generate data and inspect the reports

This is the easiest offline demonstration after setup. It creates **synthetic signals with planted defects**, not real robot footage.

```powershell
python 03_validation_harness/make_fake_dataset.py --out local_data/getting_started
python 03_validation_harness/check_episodes.py --root local_data/getting_started --urdf local_data/getting_started/fake_robot.urdf --labels local_data/getting_started/labels.csv --units rad --out local_results/getting_started --validation-json local_results/getting_started/validation.json
```

Open these files in your editor or file browser:

- `local_results/getting_started/summary.md` — human-readable report.
- `local_results/getting_started/report.csv` — per-episode legacy findings.
- `local_results/getting_started/episode_lengths.png`, `tracking_error.png`, `jerk_spikes.png` — plots.
- `local_results/getting_started/validation.json` — structured integrity checks, coverage, and undecided training eligibility.

The default synthetic smoke run measured **12 episodes: 3 pass, 6 warn, 3 fail** in the legacy report. Warnings/failures are expected: this dataset deliberately contains problems. Missing optional video tools can change video-related findings.

**Interpret the two reports separately.** Legacy CSV/plots include heuristic physical/task checks; structured validation reports a narrower integrity scope. Neither proves task success or training readiness. In particular, legacy `keep_for_training` is **not approval to train**.

`local_data/` and `local_results/` are git-ignored. Use these only for generated/local material. The generator can overwrite its output files when rerun; choose a new `--out` directory if you want to preserve an earlier run. Do not point it at real recordings.

## 3. Run the automated tests

These suites do not need public-data access or robot hardware:

```powershell
python 01_data_pipeline/run_tests.py
python 03_validation_harness/run_tests.py
python 04_vla_harness/run_tests.py
```

Measured on the checked snapshot: **63 pipeline tests passed; 53 validation tests passed with 1 skipped; 100 harness tests passed.** The validation skip checks for a previously generated `local_results/fake_smoke/validation.json`; its absence on a fresh clone is expected. The walkthrough above deliberately uses a different output directory.

Success ends with `OK` (possibly with a reported skip). Some negative tests deliberately print errors; judge the final test summary and exit status, not individual logged messages.

## 4. Try the pipeline and mock planner without downloading footage

The shared protocol fixture has a tiny episode and an example approved instruction. The approval is **synthetic test content**, not a human review of real footage.

In PowerShell, paste this whole block to create local input files:

```powershell
@'
import json
from pathlib import Path

fixture = json.loads(Path("docs/data/parallel-v1.fixture.json").read_text(encoding="utf-8"))
root = Path("local_data/quickstart").resolve()
root.mkdir(parents=True, exist_ok=True)
bundle = fixture["episode_bundle"]
source = {key: bundle["source"][key] for key in
          ("source_id", "kind", "revision", "population", "permissions")}
source.update(root=str(root), profile=None)
for name, value in {
    "episode.json": bundle,
    "sources.json": {"sources": [source]},
    "request.json": fixture["harness_request"],
    "annotations.json": [fixture["approved_annotation"]],
}.items():
    (root / name).write_text(json.dumps(value, indent=2), encoding="utf-8")
print("Prepared local_data/quickstart (synthetic fixture; no playable footage).")
'@ | python -
```

On another shell, save the Python lines between `@'` and `'@` to a local `.py` file and run it with `python`.

Inspect the registered episode:

```powershell
python 01_data_pipeline/run.py inspect --sources local_data/quickstart/sources.json --workspace local_results/quickstart-workspace
```

Expect JSON with `ok: true`, `episode_count: 1`, and episode key `ep-fixture-000`.

Run the mock planner against the exact fixture instruction:

```powershell
python 04_vla_harness/run.py --request local_data/quickstart/request.json --episode local_data/quickstart/episode.json --annotations local_data/quickstart/annotations.json --out local_results/quickstart-harness
```

On success the command may print nothing. Open:

```text
local_results/quickstart-harness/harness-fixture-1/result.json
local_results/quickstart-harness/harness-fixture-1/run.log
```

Expect a six-step symbolic plan with `status: "needs_grounding"`, `mock_action: null`, and `execution_allowed: false`. Request/context/config files are saved beside the result.

The harness **refuses to overwrite an existing run directory**. To repeat the example, change `--out` to a new directory such as `local_results/quickstart-harness-2`.

### Optional: save, approve, export, and reopen an annotation

After preparing the fixture above, this PowerShell block exercises actual pipeline storage. Each invocation uses a new record ID, so it does not overwrite an earlier label.

```powershell
@'
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path("01_data_pipeline").resolve()))
from data_pipeline.service import PipelineService

sources = json.loads(Path("local_data/quickstart/sources.json").read_text(encoding="utf-8"))["sources"]
fixture = json.loads(Path("docs/data/parallel-v1.fixture.json").read_text(encoding="utf-8"))
pipeline = PipelineService("local_results/quickstart-workspace", sources)
key = fixture["episode_bundle"]["episode_key"]
record_id = "readme-" + uuid.uuid4().hex
draft = pipeline.save_record("annotation", record_id, key, fixture["phase_draft_payload"], 0)
approved = dict(draft["payload"], review_state="approved", reviewer="quickstart-tester")
saved = pipeline.save_record("annotation", record_id, key, approved, draft["revision"])
export = pipeline.export_episode(key, "annotation_only")
reopened = pipeline.reopen_export(export["export_id"])
print("Saved annotation revision:", saved["revision"])
print("Export ID:", export["export_id"])
print("Archived records:", len(reopened["records"]))
print("Manifest:", export["manifest_path"])
'@ | python -
```

Expect saved revision **2** and a registered manifest containing the approved annotation. Repeating adds another test annotation. The fixture's camera assets are unavailable; inspect the export's limitations rather than treating this as a playable or training-ready dataset.

## 5. Optional: inspect the actual public robot dataset

Do this **after the offline walkthrough works**. Network access is needed only to obtain data; keep the downloaded files local.

- Dataset: [`sreetz-nv/so101_real_manual`](https://huggingface.co/datasets/sreetz-nv/so101_real_manual).
- Pinned revision: `975f14991f6d944f8ae418512998a66a0151e40a`.
- Ten episodes, wrist/external cameras, five degree-valued arm channels and a normalized gripper channel.
- Redistribution permission is **unverified**. Check access/use conditions before downloading; do not commit or redistribute footage.

The setup above includes the downloader. Request that exact revision:

```powershell
python 01_data_pipeline/run.py prepare-demo --data-root local_data/so101_real_manual --sources-out local_data/so101-sources.json --download
```

**Known downloader limitation:** an earlier run on this machine failed inside `huggingface_hub`/`httpx2` with `Decompressor.decompress() got an unexpected keyword argument 'output_buffer_limit'`. The download path is not claimed verified here. Do not repeatedly retry that error; use a clean environment or an already-downloaded copy of the same pinned revision.

For an existing copy, omit `--download` and point `--data-root` at the folder containing `meta/`, `data/`, and `videos/`:

```powershell
python 01_data_pipeline/run.py prepare-demo --data-root local_data/so101_real_manual --sources-out local_data/so101-sources.json
python 01_data_pipeline/run.py inspect --sources local_data/so101-sources.json --workspace local_results/so101-workspace
```

Check **`ready: true`**, ten episodes, and both cameras marked available before proceeding. A sources file can still be written when preparation reports `ready: false`; file existence alone is not success. The existing-copy preparation and inspection paths were rerun successfully on all ten locally downloaded episodes.

This verifies metadata/source access, **not browser video decoding, camera synchronization, or microphone operation**. Do not run the legacy checker with one angular unit across this mixed-unit dataset. See [the public-input handoff](01_data_pipeline/DEMO_INPUT.md) for provenance and limitations; its M2 launch recipe is not available on the current `main`.

## Where is the browser UI?

The implementation is on **`impl/m2-episode-review`**. Its isolated suite was rerun with **26/26 tests passing**, but that is branch evidence, not a browser/device acceptance pass.

A first-time clone of `main` cannot yet launch the reviewer, record audio in it, or complete the composed visual demo. Checking out M2 alone is also insufficient: its launcher needs the real sibling components in the same repository layout.

Once M2 is integrated with the current main components, its current development launcher is:

```powershell
python -m pip install -r 02_episode_review/requirements.txt
python 02_episode_review/run.py --sources local_data/so101-sources.json --workspace local_results/review-workspace --port 8765
```

Then open **http://127.0.0.1:8765** and keep the terminal running; stop with **Ctrl+C**. These are **conditional instructions**, not commands to run while `02_episode_review/run.py` is absent. The branch launcher currently does not accept `--demo`; that flag and final public-data composition are still requirements, not completed features.

## Troubleshooting

- **`conda` not found:** open the Miniconda prompt, or use the pip setup above.
- **Missing `pandas`, `pyarrow`, or another dependency:** activate the environment and run `python -c "import sys; print(sys.executable)"` to confirm which interpreter is executing. Install with `python -m pip install -r requirements.txt` in that environment, not a different `pip`.
- **Cannot open a numbered script path:** return to the repository root. Do not run the root-relative commands from inside a component folder.
- **No synthetic video / no `ffprobe`:** core tests and non-video reports remain usable. `ffprobe` is an optional system dependency; absent probing is not successful sync validation.
- **A harness run already exists:** choose a new `--out`; existing evidence is intentionally not overwritten.
- **No browser launcher or missing `--demo`:** see the branch-status explanation above, not an installation fix.
- **Public media cannot play:** AV1 decoding and actual playback remain target-browser checks; metadata availability does not establish them.

## Components, limits, and further reading

1. [`01_data_pipeline/`](01_data_pipeline/HANDOFF.md) — adapters, shared records, local persistence, and annotation/evidence exports.
2. [`02_episode_review/`](02_episode_review/SPEC.md) — review workbench specification; implementation awaiting integration.
3. [`03_validation_harness/`](03_validation_harness/HANDOFF.md) — pure validator plus legacy report tooling. Physical checks are explicitly skipped in the pure validator; legacy heuristics are not calibrated robot diagnoses.
4. [`04_vla_harness/`](04_vla_harness/HANDOFF.md) — deterministic mock plans and fixture-action validation, not model inference.

An accepted [simulation export](docs/data/simulation-interface-contract.md) does not mean a simulator has been run. Team collector compatibility still needs a representative real export. A clean recording, approved text label, or mock plan does not establish task success, expert action supervision, model compatibility, or hardware safety.

- [Documentation index](docs/README.md) and [architecture](docs/architecture.md).
- [Milestone requirements](docs/milestones/README.md), [integration plan](docs/planning/commit-plan.md), and [demo acceptance checklist](docs/planning/demo-and-evidence.md). Planning documents describe targets; they are not proof that a command exists.
- [Frozen service contract](docs/data/parallel-contract.md), [data contract](docs/data/data-contract.md), and [task-plan semantics](docs/data/task-interface-contract.md).
- [Public dataset profile](docs/data/dataset-profile.md), [LeRobot handoff](docs/data/lerobot-interface-contract.md), and [team integration](docs/data/repository-integration.md).
- [Progress tracker](docs/planning/progress.md), [roadmap](docs/planning/roadmap.md), [team handoffs](docs/planning/team-handoffs.md), and [design decisions](docs/planning/design-decisions.md).

## Team boundaries and attribution

Achyut Venkatesh authored [the collection background study](data-collection-background.md). The original checker is a teammate-recommended starting point; its exact author and reuse permission still need confirmation. The new local tooling builds on that starting point.

The arm repository owns robot control/calibration; Janhavi's collector is an upstream producer, not something this project replaces. `reBot-main/` and `00_data-collect/` are ignored local references, not prerequisites included in a fresh clone.

Keep personal audio, private team code, calibration captures, and third-party footage out of commits unless permission is established. No hardware commands are needed for this walkthrough. This project is not a hardware safety system.
