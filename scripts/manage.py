#!/usr/bin/env python3
"""Shared, standard-library-only implementation of the cross-platform launchers."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
import uuid
import venv
import webbrowser

ROOT = Path(__file__).resolve().parents[1]


class LauncherError(Exception):
    """An actionable failure safe to show without a traceback."""


def environment_python(root: Path, windows: bool | None = None) -> Path:
    """Locate the checkout's interpreter without requiring shell activation."""
    windows = os.name == "nt" if windows is None else windows
    return root / ".venv" / ("Scripts/python.exe" if windows else "bin/python")


def run_command(command: list[str], root: Path) -> None:
    """Run a visible setup command and translate a failed exit into a launcher error."""
    print("> " + subprocess.list2cmdline(command), flush=True)
    result = subprocess.run(command, cwd=root)
    if result.returncode:
        raise LauncherError(f"Command failed (exit {result.returncode}). See the output above.")


def require_environment(root: Path) -> Path:
    """Require the local interpreter; never silently install into system Python."""
    python = environment_python(root)
    if not python.is_file():
        raise LauncherError("Environment missing. Run scripts/setup.cmd or sh scripts/setup.sh first.")
    return python


def setup(root: Path) -> None:
    """Create/check the isolated environment without deleting an existing directory."""
    if sys.version_info[:2] != (3, 13):
        raise LauncherError("Python 3.13 is required. Install it from https://www.python.org/downloads/.")
    target = root / ".venv"
    python = environment_python(root)
    if target.exists() and not python.is_file():
        raise LauncherError(
            f"{target} exists but is not a usable environment for this OS. "
            "Move it aside yourself before setup; it will not be deleted."
        )
    if not target.exists():
        print(f"Creating isolated Python environment: {target}", flush=True)
        venv.EnvBuilder(with_pip=True).create(target)
    version = subprocess.run(
        [str(python), "-c", "import sys; print('.'.join(map(str, sys.version_info[:2])))"],
        cwd=root, capture_output=True, text=True,
    )
    if version.returncode or version.stdout.strip() != "3.13":
        raise LauncherError("The existing .venv is not Python 3.13. Move it aside before retrying.")
    run_command([str(python), "-m", "pip", "install", "--upgrade", "pip"], root)
    requirements = [str(root / "requirements.txt")]
    review_requirements = root / "02_episode_review" / "requirements.txt"
    if review_requirements.is_file():
        requirements.append(str(review_requirements))
    command = [str(python), "-m", "pip", "install"]
    for path in requirements:
        command.extend(["-r", path])
    run_command(command, root)
    run_command([str(python), "-m", "pip", "check"], root)
    run_command(
        [str(python), "-c",
         "import pandas, pyarrow, fastapi, uvicorn, httpx, multipart, huggingface_hub; "
         "print('Data, browser, and download dependencies are ready.')"], root,
    )
    if os.name != "nt":
        for suffix in ("*.sh", "*.command"):
            for script in (root / "scripts").glob(suffix):
                script.chmod(script.stat().st_mode | 0o111)
    print("\nSetup complete. Next: download_dataset, then run_browser. No activation needed.")


def local_path(root: Path, value: str) -> Path:
    """Resolve launcher-relative options from the checkout, not the caller's directory."""
    path = Path(value).expanduser()
    return (root / path).resolve() if not path.is_absolute() else path.resolve()


def prepare_dataset(root: Path, data_root: Path, sources: Path, local_only: bool) -> None:
    """Verify local data first and publish a registration only after successful checks.

    The pipeline writes a temporary sources file. Any invalid report or failed
    attempt leaves an earlier working configuration intact and removes the
    pending file. Failed local verification may trigger a download only when
    local_only is False; local-only verification never downloads.
    """
    python = require_environment(root)
    cli = root / "01_data_pipeline" / "run.py"
    if not cli.is_file():
        raise LauncherError("Data pipeline missing from this checkout.")
    sources.parent.mkdir(parents=True, exist_ok=True)
    # Only publish a successful registration. Never replace a working config
    # with the prepare-demo command's ready:false result.
    pending = sources.with_name(f".{sources.name}.{uuid.uuid4().hex}.pending.json")
    base = [
        str(python), str(cli), "prepare-demo", "--data-root", str(data_root),
        "--sources-out", str(pending),
    ]

    def attempt(download: bool) -> tuple[subprocess.CompletedProcess, dict]:
        command = base + (["--download"] if download else [])
        result = subprocess.run(command, cwd=root, capture_output=True, text=True)
        try:
            report = json.loads(result.stdout)
        except json.JSONDecodeError:
            raise LauncherError(
                "Dataset preparation did not return JSON. "
                f"{result.stderr.strip() or result.stdout.strip()}\nRerun setup to check dependencies."
            )
        if not isinstance(report, dict):
            raise LauncherError(
                "Dataset preparation must return a JSON object with readiness checks. "
                "Rerun setup and check the pipeline command's output. "
                "No replacement sources configuration was published."
            )
        return result, report

    try:
        result, report = attempt(False)
        if result.returncode or report.get("ready") is not True:
            if local_only:
                raise LauncherError("Local dataset verification failed:\n" + json.dumps(report, indent=2))
            print(
                "Downloading the pinned SO-101 public dataset (network access required).\n"
                "Footage stays local; redistribution permission is unverified.", flush=True,
            )
            result, report = attempt(True)
        if result.returncode or report.get("ready") is not True or report.get("ok") is not True:
            raise LauncherError(
                "Dataset is not ready:\n" + json.dumps(report, indent=2)
                + "\nNo replacement sources configuration was published. "
                "Check access/network conditions. For an existing download use "
                "--local-only --data-root PATH. See scripts/readme.md for downloader troubleshooting."
            )
        if not pending.is_file():
            raise LauncherError("Preparation reported success but did not write its source registration.")
        os.replace(pending, sources)
        report["sources_out"] = str(sources)
        evidence = root / "local_results" / "launcher"
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "dataset-preparation.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8",
        )
        print(f"Dataset ready: {report['episode_count']} episodes.\nSources: {sources}")
    finally:
        pending.unlink(missing_ok=True)


def assert_port_available(port: int) -> None:
    """Refuse a busy loopback port without stopping any existing process."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", port))
    except OSError as exc:
        raise LauncherError(
            f"Port {port} is unavailable. Stop your earlier server or use --port {port + 1}. "
            "No existing process was stopped."
        ) from exc


def preflight_browser(root: Path, sources: Path, workspace: Path) -> int:
    """Check actual sibling services and registered episode/media paths before launch."""
    launcher_path = root / "02_episode_review" / "run.py"
    if not launcher_path.is_file():
        raise LauncherError("Browser component missing: 02_episode_review/run.py is required.")
    if not sources.is_file():
        raise LauncherError("Dataset configuration missing. Run download_dataset first.")
    spec = importlib.util.spec_from_file_location("rebot_review_launcher", launcher_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        registrations = module.load_sources(sources)
        pipeline, validator, harness, fault_runner = module.compose(
            registrations, workspace, repo_root=root
        )
        if validator is None or harness is None or fault_runner is None:
            raise LauncherError(
                "A real validator, fault runner, or harness is missing. "
                "Rerun setup; no fakes are used."
            )
        episodes = pipeline.list_episodes()
        if not episodes:
            raise LauncherError("No episodes were registered. Rerun download_dataset.")
        # Check all registered episode/media paths before opening a browser.
        for summary in episodes:
            bundle = pipeline.get_episode(summary["episode_key"])
            for camera in bundle.get("cameras", []):
                media = pipeline.resolve_media(camera["media_id"])
                if camera.get("availability") != "available" or not Path(media["path"]).is_file():
                    raise LauncherError(f"Missing camera media for {summary['episode_key']}. Rerun download_dataset.")
        return len(episodes)
    except LauncherError:
        raise
    except Exception as exc:
        raise LauncherError(f"Browser prerequisites failed: {exc}") from exc


def wait_for_server(process, url: str, timeout: float = 45.0) -> None:
    """Wait for a nonempty episode response while detecting early child-process exit."""
    opener = build_opener(ProxyHandler({}))  # Never send loopback probes to an HTTP proxy.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise LauncherError(f"The server exited during startup (exit {process.returncode}).")
        try:
            with opener.open(url + "api/episodes", timeout=1) as response:
                episodes = json.load(response)
                if response.status == 200 and isinstance(episodes, list) and episodes:
                    if process.poll() is None:
                        return
        except (OSError, URLError, ValueError):
            pass
        time.sleep(0.2)
    raise LauncherError("Server did not become ready within 45 seconds. See its output above.")


def stop_server(process) -> None:
    """Stop only the child process this launcher owns, escalating after its timeout."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run_browser(root: Path, sources: Path, workspace: Path, port: int,
                no_browser: bool, smoke_test: bool) -> None:
    """Start the real app, optionally open a browser, and always clean up the child."""
    python = require_environment(root)
    assert_port_available(port)
    count = preflight_browser(root, sources, workspace)
    url = f"http://127.0.0.1:{port}/"
    command = [
        str(python), str(root / "02_episode_review" / "run.py"),
        "--sources", str(sources), "--workspace", str(workspace),
        "--host", "127.0.0.1", "--port", str(port), "--demo",
    ]
    print(f"Starting real review services for {count} episodes. Workspace: {workspace}", flush=True)
    process = subprocess.Popen(command, cwd=root)
    try:
        wait_for_server(process, url)
        print(f"\nBrowser app ready: {url}\nKeep this terminal open. Stop with Ctrl+C.", flush=True)
        if smoke_test:
            print("HTTP smoke test passed; stopping the test server.")
            return
        if not no_browser:
            try:
                if not webbrowser.open(url):
                    print("Could not open a browser automatically. Open the URL above yourself.")
            except webbrowser.Error:
                print("Could not open a browser automatically. Open the URL above yourself.")
        code = process.wait()
        if code:
            raise LauncherError(f"Server exited with code {code}.")
    finally:
        stop_server(process)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="action", required=True)
    commands.add_parser("setup", help="Create .venv and install all project dependencies.")
    dataset = commands.add_parser("dataset", help="Download/reuse and verify the pinned public data.")
    dataset.add_argument("--data-root", default="local_data/so101_real_manual")
    dataset.add_argument("--sources", default="local_data/so101-sources.json")
    dataset.add_argument("--local-only", action="store_true", help="Verify an existing copy; never download.")
    browser = commands.add_parser("run", help="Start the loopback app and open the browser.")
    browser.add_argument("--sources", default="local_data/so101-sources.json")
    browser.add_argument("--workspace", default="local_results/review-workspace")
    browser.add_argument("--port", type=int, default=8765)
    browser.add_argument("--no-browser", action="store_true")
    browser.add_argument("--smoke-test", action="store_true", help="Verify HTTP startup, then stop; no browser opened.")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.action != "setup":
            python = require_environment(ROOT)
            if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
                # Re-enter with the local interpreter even when called from a
                # terminal with a different active conda/venv environment.
                return subprocess.call([str(python), str(Path(__file__).resolve()), *(argv or sys.argv[1:])], cwd=ROOT)
        if args.action == "setup":
            setup(ROOT)
        elif args.action == "dataset":
            prepare_dataset(ROOT, local_path(ROOT, args.data_root), local_path(ROOT, args.sources), args.local_only)
        elif args.action == "run":
            if not 1 <= args.port <= 65535:
                raise LauncherError("--port must be between 1 and 65535.")
            run_browser(ROOT, local_path(ROOT, args.sources), local_path(ROOT, args.workspace),
                        args.port, args.no_browser, args.smoke_test)
        return 0
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
    except (LauncherError, OSError, subprocess.SubprocessError) as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
