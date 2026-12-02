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

PILOT_DATASET = "sreetz-nv/so101_real_manual"
PILOT_REVISION = "975f14991f6d944f8ae418512998a66a0151e40a"
PILOT_CAMERAS = ("observation.images.wrist", "observation.images.external")
PILOT_EXPECTED_EPISODES = 10
PILOT_SOURCE_ID = "so101-public"
PILOT_UNITS = ["deg", "deg", "deg", "deg", "deg", "normalized_percent"]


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


def _demo_profile() -> str:
    return json.dumps(
        {
            "units": {"default": list(PILOT_UNITS)},
            "semantics": {
                "observation.state": "unknown",
                "action": "unknown",
            },
            "video_mapping": "metadata_only",
            "clock_id": "so101-native",
        }
    )


def _download_dataset(dataset: str, revision: str, target: Path) -> dict:
    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise ValueError(
            {
                "code": "unavailable",
                "message": "--download requires huggingface_hub",
                "details": {
                    "error": str(exc),
                    "hint": "pip install huggingface_hub, or pass an existing --data-root",
                },
            }
        ) from exc
    try:
        snapshot_download(
            repo_id=dataset,
            revision=revision,
            repo_type="dataset",
            local_dir=str(target),
        )
    except Exception as exc:  # noqa: BLE001 - report the network/access blocker
        raise ValueError(
            {
                "code": "unavailable",
                "message": "pinned dataset download failed",
                "details": {"dataset": dataset, "revision": revision, "error": str(exc)},
            }
        ) from exc
    return {"downloaded": True, "dataset": dataset, "revision": revision}


def command_prepare_demo(args) -> int:
    data_root = Path(args.data_root).expanduser().resolve()
    revision = args.revision
    download = None
    if args.download:
        download = _download_dataset(args.dataset, revision, data_root)
    if not data_root.is_dir():
        raise ValueError(
            {
                "code": "not_found",
                "message": "pinned dataset directory was not found",
                "details": {
                    "data_root": str(data_root),
                    "hint": "download the pinned revision and pass --data-root, or use --download",
                },
            }
        )

    checks: list[dict] = []

    def check(check_id: str, passed: bool, detail: str) -> None:
        checks.append({"check_id": check_id, "passed": bool(passed), "detail": detail})

    info_path = data_root / "meta" / "info.json"
    info = {}
    if info_path.is_file():
        try:
            info = json.loads(info_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(
                {
                    "code": "invalid_record",
                    "message": "meta/info.json is not valid JSON",
                    "details": {"path": str(info_path), "error": str(exc)},
                }
            ) from exc
    check("info_json", info_path.is_file(), str(info_path))
    version = info.get("codebase_version")
    check("codebase_version_v3", isinstance(version, str) and version.startswith("v3"), str(version))
    features = info.get("features") if isinstance(info.get("features"), dict) else {}
    for camera in PILOT_CAMERAS:
        check(f"feature_{camera}", camera in features, "declared" if camera in features else "missing")
        video_files = sorted((data_root / "videos" / camera).rglob("*.mp4"))
        check(f"video_{camera}", bool(video_files), f"{len(video_files)} file(s)")

    episode_files = sorted((data_root / "meta" / "episodes").rglob("*.parquet"))
    episode_count = 0
    try:
        import pyarrow.parquet as pq

        for path in episode_files:
            episode_count += pq.read_table(path).num_rows
    except ImportError as exc:
        raise ValueError(
            {
                "code": "unavailable",
                "message": "pyarrow is required to verify episode metadata",
                "details": {"error": str(exc)},
            }
        ) from exc
    except Exception as exc:  # noqa: BLE001 - preserve the read failure
        raise ValueError(
            {
                "code": "invalid_record",
                "message": "episode metadata could not be read",
                "details": {"error": str(exc)},
            }
        ) from exc
    check(
        "episode_metadata",
        episode_count == PILOT_EXPECTED_EPISODES,
        f"{episode_count} of {PILOT_EXPECTED_EPISODES} expected episode rows",
    )

    source = {
        "source_id": PILOT_SOURCE_ID,
        "kind": "lerobot",
        "root": str(data_root),
        "revision": revision,
        "population": "physical",
        "permissions": "unverified",
        "profile": _demo_profile(),
    }

    verified_episode_count = 0
    camera_checks: list[dict] = []
    if episode_count:
        from data_pipeline.adapters import build_adapter

        adapter = build_adapter(source)
        summaries = adapter.summaries()
        verified_episode_count = len(summaries)
        check(
            "adapter_episodes",
            verified_episode_count == episode_count,
            f"{verified_episode_count} adapter episodes",
        )
        if summaries:
            first = adapter.load_bundle(summaries[0]["episode_key"])
            cameras = first.get("cameras") or []
            by_camera = {camera["camera_id"]: camera for camera in cameras}
            for feature in PILOT_CAMERAS:
                camera_id = feature.rsplit(".", 1)[-1]
                camera = by_camera.get(camera_id)
                available = camera is not None and camera["availability"] == "available"
                camera_checks.append(
                    {
                        "camera_id": camera_id,
                        "availability": camera["availability"] if camera else "missing",
                    }
                )
                check(
                    f"camera_available_{camera_id}",
                    available,
                    camera["availability"] if camera else "missing",
                )
        invalid_sources = [
            summary
            for summary in adapter.summaries()
            if summary.get("duration_s") is None
        ]
        check(
            "durations_present",
            not invalid_sources,
            f"{len(invalid_sources)} episode(s) without duration",
        )
    else:
        check("adapter_episodes", False, "no episode metadata rows to verify")

    ready = all(item["passed"] for item in checks)
    sources_out = Path(args.sources_out).expanduser().resolve()
    sources_out.parent.mkdir(parents=True, exist_ok=True)
    sources_out.write_text(
        json.dumps({"sources": [source]}, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    result = {
        "schema_version": CLI_SCHEMA_VERSION,
        "ok": ready,
        "command": "prepare-demo",
        "dataset": args.dataset,
        "revision": revision,
        "data_root": str(data_root),
        "episode_count": episode_count,
        "verified_episode_count": verified_episode_count,
        "cameras": camera_checks,
        "sources_out": str(sources_out),
        "download": download,
        "checks": checks,
        "ready": ready,
        "limitations": [
            {
                "code": "media_local_only",
                "message": "Public footage stays local; do not commit or redistribute it.",
            },
            {
                "code": "permissions_unverified",
                "message": "No explicit license grant was confirmed for this dataset.",
            },
            {
                "code": "playback_not_decoded",
                "message": "This command verifies files/metadata, not browser AV1 playback.",
            },
        ],
    }
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if ready else 3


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

    demo = subparsers.add_parser(
        "prepare-demo", help="Verify the pinned public dataset and write its source registration."
    )
    demo.add_argument("--data-root", required=True, help="Local directory containing the dataset.")
    demo.add_argument("--sources-out", required=True, help="Where to write {sources:[...]}.")
    demo.add_argument("--dataset", default=PILOT_DATASET, help="Pinned dataset repository ID.")
    demo.add_argument("--revision", default=PILOT_REVISION, help="Pinned immutable revision.")
    demo.add_argument(
        "--download",
        action="store_true",
        help="Download the pinned revision with huggingface_hub before verifying it.",
    )
    demo.set_defaults(handler=command_prepare_demo)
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
