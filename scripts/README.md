# One-click launchers

Run these **in order**. All launcher source files are in this folder; environments, recordings, and results stay outside it.

## Prerequisites

- Install **Python 3.13** once from https://www.python.org/downloads/. On Windows enable the Python launcher / add Python to PATH. An existing conda environment with Python 3.13 also works as the bootstrap interpreter.
- Obtain the repository (Git clone or extracted ZIP). No conda installation, Node/npm build, GPU, model, robot, administrator privileges, or shell activation is required.
- Internet is needed for initial dependency installation and dataset download.

The scripts install project dependencies, **not Python itself**, OS packages, or video codecs. They never change your system/conda packages or execute downloaded installers.

## Windows

Double-click:

1. `setup.cmd` — creates/reuses the repository's `.venv` and installs dependencies.
2. `download_dataset.cmd` — downloads/reuses the pinned public dataset and verifies its registration.
3. `run_browser.cmd` — checks the data and real services, starts the loopback app, and opens your default browser.

Windows launcher windows pause at the end so errors remain visible. Keep the server terminal open while using the app; **Ctrl+C** stops the server. No PowerShell activation-policy change is needed.

From a terminal you can also run:

```powershell
.\scripts\setup.cmd
.\scripts\download_dataset.cmd
.\scripts\run_browser.cmd
```

For automation, set `$env:REBOT_NO_PAUSE = "1"` to disable the final pause. Each launcher propagates failure exit codes.

## macOS and Linux / Unix

```sh
sh scripts/setup.sh
sh scripts/download_dataset.sh
sh scripts/run_browser.sh
```

On macOS the matching `setup.command`, `download_dataset.command`, and `run_browser.command` files are Terminal/Finder double-click entry points. If a ZIP or Windows-created checkout lost executable permissions, run `sh scripts/setup.sh` once; successful setup marks the Unix launchers executable. Alternatively run `chmod +x scripts/*.command scripts/*.sh` yourself.

Linux desktops differ in how they execute shell files: terminal commands above are the portable option. `.sh` scripts use POSIX `sh`, not bash-specific syntax.

All entry points find the repository relative to their own location, including paths with spaces; they can be called from another working directory.

## What gets created?

- `.venv/` — isolated Python environment shared by all three steps.
- `local_data/so101_real_manual/` — original pinned public dataset.
- `local_data/so101-sources.json` — successful dataset registration.
- `local_results/launcher/dataset-preparation.json` — latest successful preparation report.
- `local_results/review-workspace/` — saved annotations, audio, and evidence.

These directories are already git-ignored. Setup can be rerun to update dependencies; it refuses to delete/replace an incompatible `.venv`. Dataset setup first verifies an existing local copy and skips downloading if ready. Failed verification/download never replaces a previous working sources configuration.

Dataset: `sreetz-nv/so101_real_manual`, revision `975f14991f6d944f8ae418512998a66a0151e40a`. Source media remains local, permissions stay **unverified**, and preparation does not establish decoding, synchronization, or training eligibility. Review the publisher's access/use conditions; do not redistribute footage.

## Options

The `.cmd`, `.sh`, and `.command` entry points accept the same options:

```sh
# Register an already-downloaded copy, with no network:
sh scripts/download_dataset.sh --local-only --data-root "/path with spaces/dataset"

# A different port, or a headless/remote desktop:
sh scripts/run_browser.sh --port 8766 --no-browser

# Separate workspace; relative paths are relative to this repository:
sh scripts/run_browser.sh --workspace local_results/my-review

# Start real services, check HTTP readiness, then stop without opening a browser:
sh scripts/run_browser.sh --smoke-test --port 18765
```

On Windows substitute `.\scripts\download_dataset.cmd` / `.\scripts\run_browser.cmd`. `--sources PATH` is supported by both steps; use the same file in each. `--help` lists all options.

For an unusual Python installation, set `REBOT_PYTHON` to its full executable path before first setup. After setup, the local `.venv` always takes precedence.

## Using the workbench

Open http://127.0.0.1:8765 if automatic opening fails. Select an episode and camera, play the segment, inspect traces, and run validation. Save a text instruction/label as a draft, then approve the unchanged content in a separate save. Optional voice notes need explicit browser microphone permission. Export previews explain inclusion/exclusion; mock plans remain non-executable.

This integrates the M2 development workbench with real M1/M3/M4 services. It does **not** claim the entire milestone acceptance checklist: controlled-fault/export-reopen UI additions and full target-device microphone/playback checks remain separate work. The scripts do not silently substitute synthetic footage, fake services, or model output.

## Troubleshooting and tests

- **No Python 3.13:** install it, or set `REBOT_PYTHON`. Windows `py -3.13` is tried before a system `python`.
- **Missing dependencies:** rerun setup. No activation is needed for the launchers. To run other tools directly use `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Unix.
- **Download/access/network error:** read the printed error. A prior globally installed `huggingface_hub`/`httpx2` combination failed with `output_buffer_limit`; try the isolated setup first, or use `--local-only` with an existing pinned download. Do not disable TLS verification or keep retrying an access denial.
- **Port in use:** choose `--port 8766`, or stop your earlier server yourself. The launcher never kills an unrelated process.
- **No media or app module:** startup fails before opening a browser. Check your checkout and run the dataset step.
- **Unsupported AV1 playback or denied microphone:** source availability is not proof of codec/device compatibility. Text review should still be usable; no synthetic substitution is made.
- **macOS blocks downloaded files:** follow your OS's normal trusted-file approval flow; these scripts do not bypass OS security.

Offline launcher tests (no installs or downloads):

```sh
python scripts/run_tests.py
```

One optional JS regression probe uses Node if already installed and skips otherwise; Node is not an app/setup prerequisite.

### Verification on December 8, 2026

- Fresh Windows `.venv` creation, dependency installation, and `pip check` succeeded through `setup.cmd`.
- `download_dataset.cmd` actually downloaded the pinned dataset and registered all ten episodes. A later local-only rerun reused it without a download.
- Windows `.cmd` and POSIX `.sh` launchers started the real app, received HTTP 200 episode lists, and cleaned up their own smoke-test server. Both were called from outside the repository, whose path contains spaces.
- All seven Unix entry points passed POSIX-shell syntax checks. Their `.sh`/`.command` forwarding was exercised using Git's POSIX shell on Windows.
- In-app Chromium displayed the ten public episodes, decoded/played the selected AV1 video, saved a clearly labeled test note through the real store, and created two separate validation reports. No console errors were recorded in those exercised interactions.
- Launcher suite: **29 passed**. Component suites: **63 pipeline, 26 review, 53 validation, 100 harness passed**, with **1 expected validation skip**.

The same Python orchestrator is used on both platforms, but full **native Linux/macOS setup/download/launch has not been run** here. Real microphone recording/listening and the full multi-camera/seek/device acceptance checklist remain unverified. Do not share a `.venv` between operating systems; create one per checkout/platform.
