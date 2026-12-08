#!/usr/bin/env python3
"""Command-line runner for the mock-only VLA harness.

Example::

    python 04_vla_harness/run.py \
        --request request.json \
        --episode episode.json \
        --annotations annotations.json \
        --out harness-runs

The numbered root is added to ``sys.path``; no other milestone is imported.
Each run writes to ``<out>/<run_id>/`` and refuses to overwrite an existing
run directory.  Raw input files are preserved byte-for-byte and service output,
configuration, and errors are separate JSON records.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vla_harness.service import run_harness  # noqa: E402

SAFE_RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{index}" for index in range(1, 10)}
    | {f"LPT{index}" for index in range(1, 10)}
)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    text = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        indent=2,
        sort_keys=True,
    )
    path.write_text(text + "\n", encoding="utf-8")


def _safe_run_id(run_id: Any) -> bool:
    if not isinstance(run_id, str) or not SAFE_RUN_ID.fullmatch(run_id):
        return False
    if run_id.endswith("."):
        return False
    if run_id.split(".")[0].upper() in WINDOWS_RESERVED_NAMES:
        return False
    return True


def _domain_error(exc: BaseException) -> dict[str, Any]:
    if exc.args and isinstance(exc.args[0], dict):
        payload = exc.args[0]
        if {"code", "message"} <= set(payload):
            return {
                "code": payload["code"],
                "message": payload["message"],
                "details": payload.get("details", {}),
            }
    return {
        "code": "internal_error",
        "message": "Harness raised an error without the domain error shape.",
        "details": {"exception_type": type(exc).__name__},
    }


def _config(
    *,
    request_path: Path,
    episode_path: Path | None,
    annotations_path: Path | None,
    out_root: Path,
    run_id: str,
    argv: list[str],
) -> dict[str, Any]:
    return {
        "schema_version": "rebot.parallel/1",
        "run_id": run_id,
        "mode": "mock",
        "service": "vla_harness.service.run_harness",
        "producer": "deterministic_template",
        "producer_revision": "template-v1",
        "execution_allowed": False,
        "inputs": {
            "request": str(request_path),
            "episode": str(episode_path) if episode_path is not None else None,
            "annotations": (
                str(annotations_path) if annotations_path is not None else None
            ),
        },
        "out_root": str(out_root),
        "argv": list(argv),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the deterministic mock VLA harness and preserve evidence."
    )
    parser.add_argument("--request", required=True, help="Harness request JSON file.")
    parser.add_argument("--episode", help="Optional EpisodeBundle JSON file.")
    parser.add_argument(
        "--annotations",
        help="Optional JSON list of WorkspaceRecord dictionaries.",
    )
    parser.add_argument("--out", required=True, help="Directory for run-specific evidence.")
    args = parser.parse_args(argv)
    raw_argv = list(sys.argv[1:] if argv is None else argv)

    request_path = Path(args.request)
    try:
        request = _read_json(request_path)
    except OSError as exc:
        print(f"cannot read request: {exc}", file=sys.stderr)
        return 2
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"request is not valid UTF-8 JSON: {exc}", file=sys.stderr)
        return 2

    if not isinstance(request, dict):
        print("request JSON must be an object", file=sys.stderr)
        return 2

    run_id = request.get("run_id")
    if not _safe_run_id(run_id):
        print(
            "request.run_id must be a safe run-directory name "
            "(letters/digits/._-, not reserved, <=128 chars)",
            file=sys.stderr,
        )
        return 2

    out_root = Path(args.out)
    try:
        out_root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"cannot create output directory: {exc}", file=sys.stderr)
        return 2

    run_dir = out_root / run_id
    try:
        run_dir.mkdir(exist_ok=False)
    except FileExistsError:
        print(
            f"refusing to overwrite existing run directory: {run_dir}",
            file=sys.stderr,
        )
        return 3
    except OSError as exc:
        print(f"cannot create run directory: {exc}", file=sys.stderr)
        return 2

    log: list[str] = []
    log.append("mode: mock")
    log.append(f"run_id: {run_id}")
    log.append(f"request: {request_path}")
    log.append(f"episode: {args.episode or 'absent'}")
    log.append(f"annotations: {args.annotations or 'absent'}")

    try:
        _copy_raw(request_path, run_dir / "request.json")
    except OSError as exc:
        error = {
            "code": "evidence_write_failed",
            "message": "Could not preserve the raw request evidence.",
            "details": {"exception_type": type(exc).__name__},
        }
        _write_json(run_dir / "errors.json", {"error": error})
        log.append(f"error: {error['code']}")
        (run_dir / "run.log").write_text("\n".join(log) + "\n", encoding="utf-8")
        print(error["message"], file=sys.stderr)
        return 1

    episode_path = Path(args.episode) if args.episode else None
    annotations_path = Path(args.annotations) if args.annotations else None
    config = _config(
        request_path=request_path,
        episode_path=episode_path,
        annotations_path=annotations_path,
        out_root=out_root,
        run_id=run_id,
        argv=raw_argv,
    )
    _write_json(run_dir / "config.json", config)

    bundle = None
    annotations = None
    if episode_path is not None:
        try:
            raw = episode_path.read_bytes()
            (run_dir / "episode.json").write_bytes(raw)
            bundle = json.loads(raw.decode("utf-8"))
        except OSError as exc:
            return _fail(
                run_dir,
                log,
                {
                    "code": "input_unavailable",
                    "message": "Could not read the episode context file.",
                    "details": {"role": "episode", "exception_type": type(exc).__name__},
                },
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _fail(
                run_dir,
                log,
                {
                    "code": "invalid_input_json",
                    "message": "The episode context file is not valid UTF-8 JSON.",
                    "details": {"role": "episode"},
                },
            )

    if annotations_path is not None:
        try:
            raw = annotations_path.read_bytes()
            (run_dir / "annotations.json").write_bytes(raw)
            annotations = json.loads(raw.decode("utf-8"))
        except OSError as exc:
            return _fail(
                run_dir,
                log,
                {
                    "code": "input_unavailable",
                    "message": "Could not read the annotations context file.",
                    "details": {
                        "role": "annotations",
                        "exception_type": type(exc).__name__,
                    },
                },
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _fail(
                run_dir,
                log,
                {
                    "code": "invalid_input_json",
                    "message": "The annotations context file is not valid UTF-8 JSON.",
                    "details": {"role": "annotations"},
                },
            )

    if request.get("instruction_ref") is not None:
        missing = []
        if bundle is None:
            missing.append("episode")
        if annotations is None:
            missing.append("annotations")
        if missing:
            return _fail(
                run_dir,
                log,
                {
                    "code": "missing_context",
                    "message": (
                        "instruction_ref requires episode and annotations context "
                        "files so the approved binding can be verified."
                    ),
                    "details": {"missing": missing},
                },
            )

    try:
        result = run_harness(request, bundle=bundle, annotations=annotations)
    except ValueError as exc:
        return _fail(run_dir, log, _domain_error(exc))
    except Exception as exc:  # keep a bounded local error record
        return _fail(
            run_dir,
            log,
            {
                "code": "internal_error",
                "message": "Unexpected harness error; no execution occurred.",
                "details": {"exception_type": type(exc).__name__},
            },
        )

    _write_json(run_dir / "result.json", result)
    log.append(
        "result: plan.status="
        f"{result['plan']['status']} "
        f"action_validation.state={result['action_validation']['state']} "
        f"execution_allowed={str(result['execution_allowed']).lower()}"
    )
    log.append("result: wrote result.json")
    (run_dir / "run.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    return 0


def _copy_raw(source: Path, destination: Path) -> None:
    destination.write_bytes(source.read_bytes())


def _fail(run_dir: Path, log: list[str], error: dict[str, Any]) -> int:
    _write_json(run_dir / "errors.json", {"error": error})
    log.append(f"error: {error['code']}")
    (run_dir / "run.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"{error['code']}: {error['message']}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
