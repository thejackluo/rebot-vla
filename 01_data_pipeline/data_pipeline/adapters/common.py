"""Shared adapter helpers: registration validation, path safety, hashing."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from ..records import (
    PERMISSIONS,
    POPULATIONS,
    SOURCE_KINDS,
    domain_error,
    require_urlsafe_id,
)

VIDEO_CONTENT_TYPES = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
}

IMAGE_CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


def content_type_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in VIDEO_CONTENT_TYPES:
        return VIDEO_CONTENT_TYPES[suffix]
    if suffix in IMAGE_CONTENT_TYPES:
        return IMAGE_CONTENT_TYPES[suffix]
    if suffix == ".json":
        return "application/json"
    return "application/octet-stream"


def resolve_within(root: Path, relative, *, field: str = "path") -> Path:
    """Resolve a root-relative path, rejecting absolute/traversal escapes."""
    if not isinstance(relative, str) or not relative.strip():
        domain_error("unsafe_path", f"{field} must be a nonempty relative path", {"field": field})
    candidate_rel = Path(relative.replace("\\", "/"))
    if candidate_rel.is_absolute() or candidate_rel.drive:
        domain_error(
            "unsafe_path",
            f"{field} must be relative to the registered root",
            {"field": field, "value": relative},
        )
    if any(part in ("..", "") for part in candidate_rel.parts if part not in ("", ".")):
        domain_error(
            "unsafe_path",
            f"{field} may not escape the registered root",
            {"field": field, "value": relative},
        )
    root_resolved = Path(root).resolve()
    candidate = (root_resolved / candidate_rel).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        domain_error(
            "unsafe_path",
            f"{field} resolves outside the registered root",
            {"field": field, "value": relative},
        )
    return candidate


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def read_json(path: Path, *, what: str = "JSON file"):
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError:
        domain_error("not_found", f"{what} was not found", {"path": str(path)})
    except (OSError, json.JSONDecodeError) as exc:
        domain_error(
            "invalid_record",
            f"{what} could not be parsed",
            {"path": str(path), "error": str(exc)},
        )


def positive_number_or_none(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        domain_error("invalid_record", "expected a finite number or null", {"value": repr(value)})
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        domain_error("invalid_record", "expected a positive finite number or null", {"value": repr(value)})
    return result


def validate_registration(registration) -> dict:
    if not isinstance(registration, dict):
        domain_error("invalid_record", "source registration must be an object")
    required = ("source_id", "kind", "root", "revision", "population", "permissions")
    missing = [key for key in required if key not in registration]
    if missing:
        domain_error(
            "invalid_record",
            "source registration is missing fields",
            {"missing": missing},
        )
    require_urlsafe_id(registration["source_id"], "source_id")
    if registration["kind"] not in SOURCE_KINDS:
        domain_error(
            "invalid_record",
            "unsupported source kind",
            {"kind": registration["kind"], "allowed": list(SOURCE_KINDS)},
        )
    if not isinstance(registration["revision"], str) or not registration["revision"].strip():
        domain_error("invalid_record", "source revision must be a nonempty string")
    if registration["population"] not in POPULATIONS:
        domain_error("invalid_record", "unsupported source population")
    if registration["permissions"] not in PERMISSIONS:
        domain_error("invalid_record", "unsupported source permissions")
    profile = registration.get("profile")
    if profile is not None and not isinstance(profile, str):
        domain_error("invalid_record", "source profile must be a string or null")
    root = registration["root"]
    if not isinstance(root, (str, Path)):
        domain_error("invalid_record", "source root must be a path string")
    return dict(registration)


def parse_profile(profile, *, default: dict | None = None) -> dict:
    """Parse an optional JSON-in-profile declaration.

    ``profile`` is frozen as a string/null.  A JSON object string carries
    adapter options; ``None``, empty, and ``"default"`` mean no overrides.
    Named non-JSON profiles are rejected rather than silently guessed.
    """
    result = dict(default or {})
    if profile is None:
        return result
    text = profile.strip()
    if not text or text == "default":
        return result
    if not text.startswith("{"):
        domain_error(
            "invalid_record",
            "profile must be a JSON object string, 'default', or null",
            {"profile": profile},
        )
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        domain_error("invalid_record", "profile JSON could not be parsed", {"error": str(exc)})
    if not isinstance(parsed, dict):
        domain_error("invalid_record", "profile JSON must be an object")
    result.update(parsed)
    return result


def resolve_root(registration) -> Path:
    root = Path(registration["root"]).expanduser()
    if not root.is_absolute():
        root = (Path.cwd() / root).resolve()
    else:
        root = root.resolve()
    if not root.exists():
        domain_error(
            "not_found",
            "registered source root does not exist",
            {"source_id": registration["source_id"], "root": str(root)},
        )
    return root


def source_object(registration, hashes: dict) -> dict:
    return {
        "source_id": registration["source_id"],
        "revision": registration["revision"],
        "kind": registration["kind"],
        "population": registration["population"],
        "permissions": registration["permissions"],
        "hashes": dict(hashes),
    }


def base_episode(registration, *, episode_key, episode_index, duration_s, fps, task, outcome):
    return {
        "schema_version": "rebot.parallel/1",
        "episode_key": episode_key,
        "source": source_object(registration, {}),
        "episode_index": episode_index,
        "duration_s": duration_s,
        "fps": fps,
        "task": task,
        "outcome": outcome,
        "streams": {},
        "cameras": [],
        "capabilities": {},
        "quality_events": [],
    }


def unknown_task():
    return {
        "task_id": None,
        "instruction_id": None,
        "instruction_revision": None,
        "text": None,
        "native_task_index": None,
        "provenance": None,
    }


def nominal_rate(profile: dict, metadata: dict | None, stream_name: str, *, default=None):
    """Resolve a declared per-stream nominal rate without inventing one."""
    for container in (
        (profile or {}).get("rates_hz"),
        (metadata or {}).get("rates_hz"),
    ):
        if not isinstance(container, dict) or stream_name not in container:
            continue
        value = container[stream_name]
        if value is None:
            return None
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or float(value) <= 0
        ):
            domain_error(
                "invalid_record",
                "nominal_rate_hz must be a positive finite number or null",
                {"stream": stream_name, "nominal_rate_hz": repr(value)},
            )
        return float(value)
    return default
