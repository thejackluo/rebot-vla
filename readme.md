# ReBot VLA

**Local robot-recording inspection, annotation storage/export, and mock task planning.**

Georgia Tech VIP Autobots · F1 ArmBuild / ArmVLA

## What can I run now?

The project has four connected parts:

- **Data pipeline:** reads recordings, stores annotation revisions, and exports/reopens review snapshots.
- **Browser workbench:** plays camera segments, plots traces, and lets you save text/audio labels and review findings.
- **Recording validation:** checks data integrity and tests those checks using synthetic defects.
- **Mock task harness:** turns two supported instructions into symbolic plans, checks approval bindings, and records why execution is blocked.

**Start with the three launchers below.** All four components are included in this checkout. Microphone behavior and the full target-device playback checklist still need manual checks.

This is **not a trained VLA policy or robot controller**. Nothing below needs a robot, GPU, ROS, private team checkout, or model download. Mock plans never authorize execution.

## 1. One-click setup → dataset → browser

Install **[Python 3.13](https://www.python.org/downloads/)** once, then obtain this repository. On Windows, enable the Python launcher / add Python to PATH. An existing conda Python 3.13 also works. No robot, GPU, Node/npm, or conda installation is needed.

```powershell
git clone https://github.com/thejackluo/rebot-vla.git
cd rebot-vla
```

If you already have it, use your existing folder rather than cloning again.

**Windows:** open `scripts/` in File Explorer and double-click, in order:

1. **[`setup.cmd`](scripts/setup.cmd)** — creates `.venv` and installs dependencies.
2. **[`download_dataset.cmd`](scripts/download_dataset.cmd)** — downloads/reuses the pinned ten-episode public dataset.
3. **[`run_browser.cmd`](scripts/run_browser.cmd)** — starts the real services and opens the browser.

**macOS/Linux/Unix:** run:

```sh
sh scripts/setup.sh
sh scripts/download_dataset.sh
sh scripts/run_browser.sh
```

macOS also has matching **`.command`** files for Finder double-click launching. If executable permissions were lost in a ZIP/Windows checkout, run the setup shell command once first; it makes the Unix launchers executable.

Wait for each step to succeed before the next. Initial setup/download needs internet. The browser opens at **http://127.0.0.1:8765**; keep the terminal open and stop with **Ctrl+C**. The three launchers select `.venv` automatically, work from other directories, and handle paths with spaces.

See the [launcher guide](scripts/readme.md) for existing-download reuse, different ports, headless mode, tests, and troubleshooting. The scripts install Python dependencies, not Python itself or OS codecs, and do not modify system/conda packages.

### Optional manual command-line walkthrough

Sections 2–5 below are additional experiments, not prerequisites for the three buttons. Their commands run from the repository root and use the environment you created:

- Windows: activate with `.\.venv\Scripts\Activate.ps1`, or replace `python` with `.\.venv\Scripts\python.exe` if activation is blocked.
- Unix: activate with `source .venv/bin/activate`, or use `.venv/bin/python`.
- Prefer conda? `conda env create -f environment.yml` then `conda activate rebot-vla` remains an alternative for manual commands. The one-click scripts deliberately use their own `.venv`.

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
python 02_episode_review/run_tests.py
python 03_validation_harness/run_tests.py
python 04_vla_harness/run_tests.py
python scripts/run_tests.py
```

The documentation verification run on December 9 used the local Windows `.venv`:
**66 pipeline, 47 review, 53 validation, 100 harness, and 30 launcher tests passed**,
with **1 additional validation test skipped**. That skip checks for a previously
generated `local_results/fake_smoke/validation.json`; its absence on a fresh
clone is expected. The walkthrough above deliberately uses a different output directory.

The review workbench also has a real-service integration suite that needs the prepared public dataset (not run on a fresh clone):

```powershell
python 02_episode_review/run_integration_tests.py --sources local_data/so101-sources.json --workspace local_results/integration-workspace --evidence-dir local_results/integration-evidence
```

The earlier run against the pinned ten-episode source recorded **6/6 integration
tests passed** (both camera bytes, real checker/fault suite, record
approval/reapproval, exact instruction binding, export/reopen, invalid-path
failures). That public-data suite was not rerun for the documentation cleanup.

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

**Earlier environment limitation:** a globally installed `huggingface_hub`/`httpx2` combination failed with `Decompressor.decompress() got an unexpected keyword argument 'output_buffer_limit'`. The new isolated one-click setup and actual pinned download both succeeded on Windows. If that error occurs in another environment, use the isolated setup or an existing pinned copy; do not repeatedly retry it.

For an existing copy, omit `--download` and point `--data-root` at the folder containing `meta/`, `data/`, and `videos/`:

```powershell
python 01_data_pipeline/run.py prepare-demo --data-root local_data/so101_real_manual --sources-out local_data/so101-sources.json
python 01_data_pipeline/run.py inspect --sources local_data/so101-sources.json --workspace local_results/so101-workspace
```

Check **`ready: true`**, ten episodes, and both cameras marked available before proceeding. A sources file can still be written when preparation reports `ready: false`; file existence alone is not success. The existing-copy preparation and inspection paths were rerun successfully on all ten locally downloaded episodes.

This verifies metadata/source access, **not browser video decoding, camera synchronization, or microphone operation**. Do not run the legacy checker with one angular unit across this mixed-unit dataset. See [the public-input guide](01_data_pipeline/demo-input.md) for provenance and limitations.

## Browser UI and remaining limits

Run [`scripts/run_browser.cmd`](scripts/run_browser.cmd) or `sh scripts/run_browser.sh` after the setup/dataset steps. The workbench uses the real pipeline, validator, and mock task harness.

For manual launching inside an activated environment:

```powershell
python 02_episode_review/run.py --sources local_data/so101-sources.json --workspace local_results/review-workspace --demo --port 8765
```

The scripts open **http://127.0.0.1:8765** only after HTTP readiness; manual launching requires you to open it yourself. Keep the terminal running; stop with **Ctrl+C**. `--demo` requires the real pipeline, checker, fault runner, harness, a physical source, and two available camera files; without it the app runs in partial development mode with explicit 503s. See the [review demo guide](02_episode_review/demo.md) for the walkthrough and the controlled-fault/export-reopen panels.

Earlier recorded checks include fresh Windows setup, the pinned download, Windows/POSIX-wrapper HTTP startup, and selected Chromium video playback, test-note persistence, and repeated validation. Native macOS/Linux execution and microphone recording/listening are not yet verified; see [script test evidence](scripts/readme.md#verification-on-december-8-2026).

## Troubleshooting

- **`conda` not found:** open the Miniconda prompt, or use the pip setup above.
- **Missing `pandas`, `pyarrow`, or another dependency:** activate the environment and run `python -c "import sys; print(sys.executable)"` to confirm which interpreter is executing. Install with `python -m pip install -r requirements.txt` in that environment, not a different `pip`.
- **Cannot open a numbered script path:** return to the repository root. Do not run the root-relative commands from inside a component folder.
- **No synthetic video / no `ffprobe`:** core tests and non-video reports remain usable. `ffprobe` is an optional system dependency; absent probing is not successful sync validation.
- **A harness run already exists:** choose a new `--out`; existing evidence is intentionally not overwritten.
- **Missing `--demo`:** use the launcher command above; `--demo` fails with an actionable message if a real service or camera file is missing.
- **`--demo` startup error:** prepare the dataset and registration first; run without `--demo` only when deliberately using partial development mode.
- **Public media cannot play:** AV1 decoding and actual playback remain target-browser checks; metadata availability does not establish them.

## Components, limits, and further reading

1. [Data pipeline](01_data_pipeline/readme.md) — adapters, shared records, local persistence, and annotation/evidence exports.
2. [Episode review](02_episode_review/readme.md) — browser workbench, API routes, playback, and draft/audio state.
3. [Recording validation](03_validation_harness/readme.md) — reusable integrity checks, controlled faults, and legacy reports.
4. [Mock task harness](04_vla_harness/readme.md) — deterministic plans and fixture-action validation, not model inference.

New to the code? Read [how the application fits together](docs/architecture.md),
then follow [the code walkthrough](docs/code-walkthrough.md) from startup through
label saves, checks, mock plans, and export reopening. Each component readme
includes a code map and its test command.
The [development guide](docs/development.md) links the detailed package internals
and test files. The [VLA roadmap](docs/planning/vla-roadmap.md) explains how the
mock harness could grow into a reproducible model experiment.

An accepted [simulation export](docs/data/simulation-interface-contract.md) does not mean a simulator has been run. Team collector compatibility still needs a representative real export. A clean recording, approved text label, or mock plan does not establish task success, expert action supervision, model compatibility, or hardware safety.

- [Documentation index](docs/readme.md) and [architecture](docs/architecture.md).
- [Project milestones](docs/milestones/readme.md) and the [demo acceptance checklist](docs/planning/demo-and-evidence.md).
- [Frozen service contract](docs/data/parallel-contract.md), [data contract](docs/data/data-contract.md), and [task-plan semantics](docs/data/task-interface-contract.md).
- [Public dataset profile](docs/data/dataset-profile.md), [LeRobot handoff](docs/data/lerobot-interface-contract.md), and [team integration](docs/data/repository-integration.md).
- [Progress tracker](docs/planning/progress.md), [roadmap](docs/planning/roadmap.md), [team handoffs](docs/planning/team-handoffs.md), and [design decisions](docs/planning/design-decisions.md).

## Team boundaries and attribution

Achyut Venkatesh authored [the collection background study](data-collection-background.md). The original checker is a teammate-recommended starting point; its exact author and reuse permission still need confirmation. The new local tooling builds on that starting point.

The arm repository owns robot control/calibration; Janhavi's collector is an upstream producer, not something this project replaces. `reBot-main/` and `00_data-collect/` are ignored local references, not prerequisites included in a fresh clone.

Keep personal audio, private team code, calibration captures, and third-party footage out of commits unless permission is established. No hardware commands are needed for this walkthrough. This project is not a hardware safety system.
