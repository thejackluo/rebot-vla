"""Production launcher for the local episode review workbench.

Run from the repository root::

    python 02_episode_review/run.py --sources sources.json --workspace workspace --port 8765

Only this launcher composes sibling implementations.  The independent test
suite imports ``episode_review.create_app`` with local fakes instead.
"""

from __future__ import annotations

import argparse
import importlib
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent

SIBLING_DIRS = {
    "pipeline": "01_data_pipeline",
    "validator": "03_validation_harness",
    "harness": "04_vla_harness",
}

SOURCE_KINDS = {"lerobot", "collector_csv", "simulation_export", "video_only", "fixture"}
SOURCE_POPULATIONS = {"physical", "simulation", "synthetic_fixture", "mixed", "unknown"}
SOURCE_PERMISSIONS = {"unverified", "permitted", "restricted"}

LOGGER = logging.getLogger("episode_review.launcher")


class StartupError(RuntimeError):
    """Raised when the composition root cannot build a usable application."""


def load_sources(path: str | Path) -> list[dict[str, Any]]:
    """Load a source registration list from JSON.

    Accepts either a bare list or ``{"sources": [...]}`` so the launcher can
    consume the same startup configuration the pipeline documents.
    """
    source_path = Path(path)
    try:
        raw = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise StartupError(f"Could not read sources file '{source_path}': {exc}") from exc
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise StartupError(f"Sources file '{source_path}' is not valid JSON: {exc}") from exc

    if isinstance(data, dict):
        data = data.get("sources")
    if not isinstance(data, list):
        raise StartupError(
            f"Sources file '{source_path}' must contain a list or an object with a 'sources' list."
        )

    sources: list[dict[str, Any]] = []
    required = ("source_id", "kind", "root", "revision", "population", "permissions")
    seen_ids: set[str] = set()
    for index, entry in enumerate(data):
        if not isinstance(entry, dict):
            raise StartupError(f"Source entry {index} must be a JSON object.")
        missing = [key for key in required if key not in entry]
        if missing:
            raise StartupError(f"Source entry {index} is missing required keys: {', '.join(missing)}")

        for field in ("source_id", "root", "revision"):
            value = entry[field]
            if not isinstance(value, str) or not value.strip():
                raise StartupError(
                    f"Source entry {index} field '{field}' must be a non-empty string."
                )
        if not isinstance(entry["kind"], str) or entry["kind"] not in SOURCE_KINDS:
            raise StartupError(
                f"Source entry {index} field 'kind' must be one of: {', '.join(sorted(SOURCE_KINDS))}."
            )
        if not isinstance(entry["population"], str) or entry["population"] not in SOURCE_POPULATIONS:
            raise StartupError(
                "Source entry {index} field 'population' must be one of: {values}.".format(
                    index=index, values=", ".join(sorted(SOURCE_POPULATIONS))
                )
            )
        if not isinstance(entry["permissions"], str) or entry["permissions"] not in SOURCE_PERMISSIONS:
            raise StartupError(
                "Source entry {index} field 'permissions' must be one of: {values}.".format(
                    index=index, values=", ".join(sorted(SOURCE_PERMISSIONS))
                )
            )
        profile = entry.get("profile")
        if profile is not None and not isinstance(profile, str):
            raise StartupError(
                f"Source entry {index} field 'profile' must be a string or null."
            )
        if entry["source_id"] in seen_ids:
            raise StartupError(f"Source entry {index} duplicates source_id '{entry['source_id']}'.")
        seen_ids.add(entry["source_id"])
        sources.append(entry)
    if not sources:
        raise StartupError("Sources file contains no source registrations.")
    return sources


def resolve_sibling_roots(repo_root: str | Path | None = None) -> dict[str, Path]:
    """Return the expected sibling roots without importing them."""
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    return {name: root / directory for name, directory in SIBLING_DIRS.items()}


def _add_root(path: Path) -> None:
    if not path.is_dir():
        return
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


def _module_file(root: Path, module_name: str) -> Path:
    """Resolve a module's expected source path under its assigned milestone."""
    return root.joinpath(*module_name.split(".")).with_suffix(".py")


def _import_from_root(root: Path, module_name: str, attribute: str) -> Any:
    """Import an attribute and verify it came from the assigned milestone root.

    ``sys.modules`` can retain a module from another worktree or a previous
    composition test.  Verifying the resolved source path prevents silently
    composing the wrong sibling.
    """
    module = importlib.import_module(module_name)
    module_file = getattr(module, "__file__", None)
    if module_file is None:
        raise ImportError(f"{module_name} has no source file")
    resolved = Path(module_file).resolve()
    expected_root = root.resolve()
    if not resolved.is_relative_to(expected_root):
        raise ImportError(
            f"{module_name} resolved to {resolved}, outside its assigned root {expected_root}"
        )
    return getattr(module, attribute)


def _import_pipeline(root: Path) -> Any:
    expected = _module_file(root, "data_pipeline.service")
    if not expected.is_file():
        raise StartupError(
            "Data pipeline is unavailable. Expected "
            "'01_data_pipeline/data_pipeline/service.py' with PipelineService. "
            f"File not found: {expected}"
        )
    try:
        return _import_from_root(root, "data_pipeline.service", "PipelineService")
    except Exception as exc:  # noqa: BLE001 - startup must explain composition failure
        raise StartupError(
            "Data pipeline is unavailable. Expected "
            "'01_data_pipeline/data_pipeline/service.py' with PipelineService. "
            f"Import error: {exc}"
        ) from exc


def _import_optional(root: Path, module_name: str, attribute: str, feature: str) -> Any:
    expected = _module_file(root, module_name)
    if not expected.is_file():
        LOGGER.warning(
            "%s is unavailable (expected %s). The corresponding API feature will return 503.",
            feature,
            expected,
        )
        return None
    try:
        return _import_from_root(root, module_name, attribute)
    except Exception as exc:  # noqa: BLE001 - optional sibling must degrade to 503
        LOGGER.warning(
            "%s is unavailable (%s: %s). The corresponding API feature will return 503.",
            feature,
            type(exc).__name__,
            exc,
        )
        return None


def _demo_media_summary(media_id: str, resolved: Any) -> str | None:
    if not isinstance(resolved, dict):
        return f"{media_id}: resolver did not return an object"
    path = resolved.get("path")
    if not path:
        return f"{media_id}: resolver did not return a path"
    try:
        candidate = Path(path)
        if not candidate.is_file():
            return f"{media_id}: resolved file does not exist"
        if candidate.stat().st_size <= 0:
            return f"{media_id}: resolved file is empty"
    except OSError as exc:
        return f"{media_id}: resolved file is unreadable ({exc})"
    return None


def _validate_demo_source(pipeline: Any) -> None:
    """Require a physical public episode with two usable registered cameras."""
    try:
        episodes = pipeline.list_episodes()
    except Exception as exc:  # noqa: BLE001 - startup must explain the failure
        raise StartupError(f"Could not list episodes for --demo: {exc}") from exc
    if not isinstance(episodes, list) or not episodes:
        raise StartupError(
            "--demo requires a registered source with at least one episode. "
            "Prepare the pinned public source with: "
            "python 01_data_pipeline/run.py prepare-demo "
            "--data-root local_data/so101_real_manual --sources-out local_data/demo-sources.json"
        )

    problems: list[str] = []
    for summary in episodes:
        episode_key = summary.get("episode_key") if isinstance(summary, dict) else None
        if not isinstance(episode_key, str) or not episode_key:
            continue
        try:
            bundle = pipeline.get_episode(episode_key)
        except Exception as exc:  # noqa: BLE001 - report actionable source failure
            problems.append(f"{episode_key}: could not load episode ({exc})")
            continue
        source = bundle.get("source") if isinstance(bundle, dict) else None
        population = source.get("population") if isinstance(source, dict) else None
        if population != "physical":
            problems.append(f"{episode_key}: population is {population!r}, not 'physical'")
            continue
        cameras = bundle.get("cameras") if isinstance(bundle, dict) else None
        media_ids = sorted(
            {
                camera["media_id"]
                for camera in (cameras or [])
                if isinstance(camera, dict)
                and camera.get("availability") == "available"
                and isinstance(camera.get("media_id"), str)
                and camera["media_id"]
            }
        )
        if len(media_ids) < 2:
            problems.append(f"{episode_key}: fewer than two available camera media IDs")
            continue
        media_problems = []
        for media_id in media_ids:
            try:
                media_problems.append(_demo_media_summary(media_id, pipeline.resolve_media(media_id)))
            except Exception as exc:  # noqa: BLE001 - report actionable media failure
                media_problems.append(f"{media_id}: could not resolve ({exc})")
        media_problems = [problem for problem in media_problems if problem]
        if media_problems:
            problems.extend(f"{episode_key}: {problem}" for problem in media_problems)
            continue
        return

    detail = f" Problems found: {'; '.join(problems[:6])}." if problems else ""
    raise StartupError(
        "--demo requires a physical public source whose episodes expose at least two "
        "available, non-empty registered camera media files. "
        "Prepare the pinned public source with: "
        "python 01_data_pipeline/run.py prepare-demo "
        "--data-root local_data/so101_real_manual --sources-out local_data/demo-sources.json."
        + detail
    )


def compose(
    sources: list[dict[str, Any]],
    workspace: str | Path,
    repo_root: str | Path | None = None,
    demo: bool = False,
) -> tuple[Any, Any, Any, Any]:
    """Resolve siblings, construct the pipeline, and return injected services."""
    roots = resolve_sibling_roots(repo_root)
    for path in roots.values():
        _add_root(path)

    PipelineService = _import_pipeline(roots["pipeline"])
    validator = _import_optional(
        roots["validator"], "data_checker.validation", "validate_episode", "Validation checker"
    )
    fault_runner = _import_optional(
        roots["validator"], "data_checker.validation", "run_fault_suite", "Controlled fault runner"
    )
    harness = _import_optional(
        roots["harness"], "vla_harness.service", "run_harness", "Mock harness"
    )

    if demo:
        missing = [
            name
            for name, service in (
                ("validation checker (data_checker.validation.validate_episode)", validator),
                ("controlled fault runner (data_checker.validation.run_fault_suite)", fault_runner),
                ("mock harness (vla_harness.service.run_harness)", harness),
            )
            if service is None
        ]
        if missing:
            raise StartupError(
                "--demo requires the real composed services; missing: "
                + "; ".join(missing)
                + ". Ensure 03_validation_harness and 04_vla_harness are present, "
                "or run without --demo for partial development mode."
            )

    workspace_path = Path(workspace)
    try:
        workspace_path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StartupError(f"Could not create workspace '{workspace_path}': {exc}") from exc

    try:
        pipeline = PipelineService(workspace_path, sources)
    except Exception as exc:  # noqa: BLE001 - startup must explain composition failure
        raise StartupError(f"Could not initialize PipelineService: {exc}") from exc

    if demo:
        _validate_demo_source(pipeline)
    return pipeline, validator, harness, fault_runner


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local reBot episode review workbench.")
    parser.add_argument("--sources", required=True, help="JSON source-registration file.")
    parser.add_argument("--workspace", required=True, help="Local writable workspace directory.")
    parser.add_argument("--port", type=int, default=8765, help="Loopback HTTP port (default: 8765).")
    parser.add_argument("--host", default="127.0.0.1", help="Loopback host (default: 127.0.0.1).")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Require the real pipeline, checker, fault runner, harness, and public camera media.",
    )
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("--host must be a loopback address (127.0.0.1, localhost, or ::1).")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535.")
    return args


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    try:
        sources = load_sources(args.sources)
        pipeline, validator, harness, fault_runner = compose(
            sources, args.workspace, demo=args.demo
        )
    except StartupError as exc:
        print(f"episode-review startup error: {exc}", file=sys.stderr)
        return 2

    try:
        from episode_review import create_app

        app = create_app(
            pipeline, validator=validator, harness=harness, fault_runner=fault_runner
        )

        import uvicorn
    except Exception as exc:  # noqa: BLE001 - startup must fail clearly
        print(f"episode-review startup error: {exc}", file=sys.stderr)
        return 2

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
