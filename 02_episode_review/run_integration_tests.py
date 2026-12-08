"""Real-service integration runner for the composed episode review demo.

This runner is intentionally separate from ``run_tests.py``.  It requires the
real Milestone 1 pipeline, Milestone 3 checker/fault suite, and Milestone 4
harness, plus a real registered source.  There is no fixture or fake fallback.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent

SIBLING_DIRS = {
    "pipeline": "01_data_pipeline",
    "validator": "03_validation_harness",
    "harness": "04_vla_harness",
}

REQUIRED_FILES = {
    "pipeline service": "01_data_pipeline/data_pipeline/service.py",
    "validation/fault suite": "03_validation_harness/data_checker/validation.py",
    "mock harness": "04_vla_harness/vla_harness/service.py",
}


def _add_root(path: Path) -> None:
    text = str(path.resolve())
    normalized = os.path.normcase(text)
    for existing in sys.path:
        try:
            candidate = os.path.normcase(os.path.abspath(existing or os.curdir))
        except (OSError, ValueError):
            continue
        if candidate == normalized:
            return
    sys.path.insert(0, text)


def _load_sources(path: Path) -> list[dict]:
    from run import StartupError, load_sources

    try:
        return load_sources(path)
    except StartupError as exc:
        raise SystemExit(f"integration error: {exc}") from exc


def _prepare_workspace(path: Path) -> Path:
    path = path.expanduser().resolve()
    if path.exists():
        if not path.is_dir():
            raise SystemExit(f"integration error: workspace '{path}' is not a directory")
        try:
            entries = list(path.iterdir())
        except OSError as exc:
            raise SystemExit(f"integration error: workspace '{path}' is unreadable: {exc}") from exc
        if entries:
            raise SystemExit(
                f"integration error: workspace '{path}' is not empty; "
                "use a new disposable directory so existing evidence is never overwritten"
            )
    else:
        try:
            path.mkdir(parents=True, exist_ok=False)
        except OSError as exc:
            raise SystemExit(f"integration error: could not create workspace '{path}': {exc}") from exc
    return path


def _require_real_services() -> None:
    missing = [
        f"{label} ({relative})"
        for label, relative in REQUIRED_FILES.items()
        if not (REPO_ROOT / relative).is_file()
    ]
    if missing:
        raise SystemExit(
            "integration error: the composed demo requires real sibling implementations; missing: "
            + "; ".join(missing)
            + ". Merge the completed milestone branches before running integration tests."
        )

    _add_root(ROOT)
    for directory in SIBLING_DIRS.values():
        _add_root(REPO_ROOT / directory)

    try:
        from data_pipeline.service import PipelineService  # noqa: F401
        from data_checker.validation import run_fault_suite, validate_episode  # noqa: F401
        from vla_harness.service import run_harness  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - startup must explain the failure
        raise SystemExit(f"integration error: could not import real services: {exc}") from exc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the real-service episode review integration suite."
    )
    parser.add_argument("--sources", required=True, help="Real source registration JSON.")
    parser.add_argument(
        "--workspace",
        required=True,
        help="New disposable workspace directory; must be empty or absent.",
    )
    parser.add_argument(
        "--evidence-dir",
        required=True,
        help="Directory for integration evidence JSON and logs.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sources_path = Path(args.sources).expanduser().resolve()
    if not sources_path.is_file():
        print(f"integration error: sources file not found: {sources_path}", file=sys.stderr)
        return 2
    sources = _load_sources(sources_path)
    if not sources:
        print("integration error: sources file contains no registrations", file=sys.stderr)
        return 2

    workspace = _prepare_workspace(Path(args.workspace))
    evidence = Path(args.evidence_dir).expanduser().resolve()
    try:
        evidence.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"integration error: could not create evidence directory '{evidence}': {exc}", file=sys.stderr)
        return 2

    _require_real_services()
    os.environ["REBOT_INTEGRATION_SOURCES"] = str(sources_path)
    os.environ["REBOT_INTEGRATION_WORKSPACE"] = str(workspace)
    os.environ["REBOT_INTEGRATION_EVIDENCE"] = str(evidence)

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(ROOT / "integration_tests"),
        pattern="test_*.py",
        top_level_dir=str(ROOT),
    )
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print()
    print(
        "Ran {ran} integration tests: {failures} failures, {errors} errors, {skipped} skipped".format(
            ran=result.testsRun,
            failures=len(result.failures),
            errors=len(result.errors),
            skipped=len(result.skipped),
        )
    )
    print(f"Evidence directory: {evidence}")
    ok = result.wasSuccessful() and result.testsRun > 0 and not result.skipped
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
