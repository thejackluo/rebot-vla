#!/usr/bin/env python3
"""Command-line entry points for the Milestone 1 data pipeline.

Usage:
  python 01_data_pipeline/run.py inspect --sources sources.json --workspace work
  python 01_data_pipeline/run.py export  --sources sources.json --workspace work ^
      --episode <episode_key> --purpose annotation_only

The file adds its own numbered root to ``sys.path`` so it works from any cwd.
Results are printed as one JSON document; failures print
``{"ok": false, "error": {code, message, details}}`` and exit 2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data_pipeline.service import PipelineService  # noqa: E402

CLI_SCHEMA_VERSION = "rebot.pipeline-cli/1"


def _fail(code: str, message: str, details: dict | None = None) -> int:
    payload = {
        "ok": False,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
    }
    print(json.dumps(payload, indent=2, allow_nan=False))
    return 2


def _print(payload: dict) -> int:
    print(json.dumps(payload, indent=2, allow_nan=False))
    return 0


def load_sources(path: str | Path) -> list[dict]:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(
            {
                "code": "not_found",
                "message": "sources file could not be read",
                "details": {"path": str(path), "error": str(exc)},
            }
        ) from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            {
                "code": "invalid_record",
                "message": "sources file is not valid JSON",
                "details": {"path": str(path), "error": str(exc)},
            }
        ) from exc
    if not isinstance(document, dict) or "sources" not in document:
        raise ValueError(
            {
                "code": "invalid_record",
                "message": "sources file must be an object with a 'sources' list",
                "details": {"path": str(path)},
            }
        )
    sources = document["sources"]
    if not isinstance(sources, list):
        raise ValueError(
            {
                "code": "invalid_record",
                "message": "'sources' must be a list of registrations",
                "details": {"path": str(path)},
            }
        )
    return sources


def _service(args) -> PipelineService:
    sources = load_sources(args.sources)
    return PipelineService(args.workspace, sources)


def command_inspect(args) -> int:
    service = _service(args)
    return _print(
        {
            "schema_version": CLI_SCHEMA_VERSION,
            "ok": True,
            "command": "inspect",
            "workspace_root": str(service.workspace_root),
            "sources": service.describe_sources(),
            "episode_count": len(service.list_episodes()),
            "episodes": service.list_episodes(),
        }
    )


def command_export(args) -> int:
    service = _service(args)
    result = service.export_episode(args.episode, args.purpose)
    return _print({"schema_version": CLI_SCHEMA_VERSION, "ok": True, "command": "export", "export": result})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect registered sources and export reviewed manifests."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect = subparsers.add_parser("inspect", help="List registered sources and episodes.")
    inspect.add_argument("--sources", required=True, help="JSON file: {sources:[...]}")
    inspect.add_argument("--workspace", required=True, help="Writable workspace directory.")
    inspect.set_defaults(handler=command_inspect)

    export = subparsers.add_parser("export", help="Write one export manifest.")
    export.add_argument("--sources", required=True, help="JSON file: {sources:[...]}")
    export.add_argument("--workspace", required=True, help="Writable workspace directory.")
    export.add_argument("--episode", required=True, help="Episode key from inspect.")
    export.add_argument(
        "--purpose",
        required=True,
        choices=("annotation_only", "failure_analysis", "robot_action_candidate"),
        help="Export purpose.",
    )
    export.set_defaults(handler=command_export)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except ValueError as exc:
        detail = exc.args[0] if exc.args and isinstance(exc.args[0], dict) else None
        if detail is None:
            return _fail("invalid_record", str(exc))
        return _fail(
            str(detail.get("code", "invalid_record")),
            str(detail.get("message", str(exc))),
            detail.get("details"),
        )
    except OSError as exc:
        return _fail("unavailable", "filesystem operation failed", {"error": str(exc)})


if __name__ == "__main__":
    raise SystemExit(main())
