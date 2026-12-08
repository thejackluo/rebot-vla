"""Bridge the legacy ``check_episodes.Dataset`` object to frozen records.

This module is intentionally a compatibility layer, not a second ingestion
path. It reads the already-loaded ``Dataset`` (pandas frames plus metadata) and
projects one episode into the ``rebot.parallel/1`` EpisodeBundle shape consumed
by :func:`data_checker.validation.validate_episode`.

Source tokens that cannot be represented as finite JSON numbers become ``None``
at that position plus a ``quality_events`` entry. Raw measurements are never
backfilled or silently replaced.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .validation import BUNDLE_SCHEMA_VERSION, _coerce_float, _coerce_int


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-")
    return cleaned or "dataset"


def _episode_key(source_id: str, episode_index: int) -> str:
    return f"legacy-{_slug(source_id).lower()}-ep{episode_index}"


def _raw_token(value: Any) -> str:
    number = _coerce_float(value)
    if number is not None and not math.isfinite(number):
        if math.isnan(number):
            return "NaN"
        return "inf" if number > 0 else "-inf"
    if isinstance(value, str):
        return value
    if value is None:
        return "null"
    return str(value)


def _cell_values(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, str):
        return [value]
    tolist = getattr(value, "tolist", None)
    if callable(tolist):
        converted = tolist()
        if isinstance(converted, list):
            return converted
        return [converted]
    return [value]


def _coerce_with_event(value: Any) -> tuple[float | None, dict | None]:
    """Return (finite float or None, quality event or None)."""

    if value is None:
        return None, None
    if isinstance(value, str):
        return None, {"kind": "invalid_token", "raw_value": value}
    number = _coerce_float(value)
    if number is None:
        return None, {"kind": "invalid_token", "raw_value": _raw_token(value)}
    if not math.isfinite(number):
        return None, {"kind": "nonfinite", "raw_value": _raw_token(number)}
    return number, None


def _row_reference(row: Any, position: int) -> int:
    source_row = row.get("_source_row") if hasattr(row, "get") else None
    reference = _coerce_int(source_row)
    if reference is not None:
        return reference
    index = getattr(row, "name", None)
    reference = _coerce_int(index)
    if reference is not None:
        return reference
    return position


def _stream_from_column(
    episode_rows: Any,
    column: str,
    stream_id: str,
    names: list[str],
    units: list[str],
    source_id: str,
) -> tuple[dict, list[dict]]:
    samples: list[dict] = []
    quality_events: list[dict] = []
    for position, (_, row) in enumerate(episode_rows.iterrows()):
        sample_id = f"{stream_id}-{position}"
        values_raw = _cell_values(row[column])
        values: list[Any] = []
        for index, raw in enumerate(values_raw):
            number, event = _coerce_with_event(raw)
            if event is not None:
                event = {
                    "stream": stream_id,
                    "sample_id": sample_id,
                    "field": f"values[{index}]",
                    **event,
                }
                quality_events.append(event)
            values.append(number)

        timestamp, event = _coerce_with_event(row.get("timestamp") if hasattr(row, "get") else None)
        if event is not None:
            quality_events.append(
                {
                    "stream": stream_id,
                    "sample_id": sample_id,
                    "field": "t_s",
                    **event,
                }
            )

        raw_frame_index = row.get("frame_index") if hasattr(row, "get") else None
        frame_index = _coerce_int(raw_frame_index)
        if raw_frame_index is not None and frame_index is None:
            quality_events.append(
                {
                    "stream": stream_id,
                    "sample_id": sample_id,
                    "field": "frame_index",
                    "kind": "invalid_token",
                    "raw_value": _raw_token(raw_frame_index),
                }
            )

        samples.append(
            {
                "sample_id": sample_id,
                "frame_index": frame_index,
                "t_s": timestamp,
                "values": values,
                "source_ref": {
                    "file_id": source_id,
                    "row": _row_reference(row, position),
                },
            }
        )

    stream = {
        "names": list(names),
        "units": list(units),
        "semantics": "unknown",
        "clock_id": "legacy-timestamp",
        "population": "unknown",
        "samples": samples,
    }
    return stream, quality_events


def _camera_descriptors(dataset: Any, duration_s: float | None, fps: float | None) -> list[dict]:
    video_keys = list(getattr(dataset, "video_keys", []) or [])
    if not video_keys:
        return []
    info = getattr(dataset, "info", {}) or {}
    features = info.get("features", {}) if isinstance(info, dict) else {}
    duration = duration_s if duration_s is not None and duration_s > 0 else 0.0
    cameras: list[dict] = []
    for index, key in enumerate(video_keys):
        feature = features.get(key, {}) if isinstance(features, dict) else {}
        shape = feature.get("shape") if isinstance(feature, dict) else None
        width = height = None
        if isinstance(shape, list):
            if len(shape) >= 3:
                height, width = shape[-3], shape[-2]
            elif len(shape) == 2:
                height, width = shape[0], shape[1]
        cameras.append(
            {
                "camera_id": _slug(str(key)),
                "media_id": _slug(str(key)),
                "segment_start_s": 0.0,
                "segment_end_s": duration,
                "availability": "unknown",
                "mapping": "metadata_only",
                "width": _coerce_int(width),
                "height": _coerce_int(height),
                "fps": _coerce_float(fps),
                "has_audio": bool(feature.get("has_audio", False)) if isinstance(feature, dict) else False,
            }
        )
    return cameras


def bundle_from_legacy_dataset(
    dataset: Any,
    episode_index: int,
    *,
    outcome: str = "unknown",
    units: str | None = None,
    state_key: str | None = None,
    action_key: str | None = None,
    source_id: str | None = None,
) -> dict:
    """Project one episode from a legacy Dataset into an EpisodeBundle dict.

    ``dataset`` is duck-typed and normally comes from
    ``check_episodes.load_dataset``. The function does not mutate it.
    """

    episode_index = _coerce_int(episode_index)
    if episode_index is None:
        episode_index = 0

    frames = getattr(dataset, "frames")
    if "episode_index" in getattr(frames, "columns", []):
        episode_rows = frames.loc[frames["episode_index"] == episode_index]
    else:
        episode_rows = frames
    if "_source_row" in getattr(episode_rows, "columns", []):
        episode_rows = episode_rows.sort_values("_source_row", kind="stable")

    root = getattr(dataset, "root", None)
    root_name = getattr(root, "name", None) if root is not None else None
    resolved_source_id = source_id or root_name or "legacy-dataset"
    info = getattr(dataset, "info", {}) or {}
    revision = info.get("codebase_version") if isinstance(info, dict) else None
    revision = str(revision) if revision is not None else "unknown"

    fps = _coerce_float(getattr(dataset, "fps", None))
    if fps is not None and (not math.isfinite(fps) or fps <= 0):
        fps = None

    joint_names = [str(name) for name in (getattr(dataset, "joint_names", []) or [])]
    state_key = state_key or getattr(dataset, "state_key", "observation.state")
    action_key = action_key if action_key is not None else getattr(dataset, "action_key", "action")

    streams: dict[str, dict] = {}
    quality_events: list[dict] = []

    columns = getattr(episode_rows, "columns", [])
    if state_key in columns:
        stream, events = _stream_from_column(
            episode_rows, state_key, "state", joint_names, _units(joint_names, units), resolved_source_id
        )
        streams["state"] = stream
        quality_events.extend(events)

    if action_key and action_key in columns:
        stream, events = _stream_from_column(
            episode_rows, action_key, "action", joint_names, _units(joint_names, units), resolved_source_id
        )
        streams["action"] = stream
        quality_events.extend(events)

    row_count = len(episode_rows)
    duration_s: float | None = None
    if fps is not None and row_count > 0:
        duration_s = row_count / fps
    else:
        timestamps: list[float] = []
        for stream in streams.values():
            for sample in stream["samples"]:
                if sample["t_s"] is not None:
                    timestamps.append(sample["t_s"])
        if timestamps:
            span = max(timestamps) - min(timestamps)
            if span > 0:
                duration_s = span

    native_task_index = None
    if "task_index" in columns and row_count:
        native_task_index = _coerce_int(episode_rows.iloc[0].get("task_index"))

    cameras = _camera_descriptors(dataset, duration_s, fps)
    capabilities = {
        "video": "unknown" if cameras else "missing",
        "state": "available" if "state" in streams and streams["state"]["samples"] else "missing",
        "action": "available" if "action" in streams and streams["action"]["samples"] else "missing",
        "tracking": "unknown",
        "calibration": "unknown",
    }
    if "state" in streams and not streams["state"]["samples"]:
        capabilities["state"] = "unknown"
    if "action" in streams and not streams["action"]["samples"]:
        capabilities["action"] = "unknown"

    normalized_outcome = outcome if outcome in ("success", "failure", "unknown") else "unknown"

    return {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "episode_key": _episode_key(str(resolved_source_id), episode_index),
        "source": {
            "source_id": str(resolved_source_id),
            "revision": revision,
            "kind": "lerobot",
            "population": "unknown",
            "permissions": "unverified",
            "hashes": {},
        },
        "episode_index": episode_index,
        "duration_s": duration_s,
        "fps": fps,
        "task": {
            "task_id": None,
            "instruction_id": None,
            "instruction_revision": None,
            "text": None,
            "native_task_index": native_task_index,
            "provenance": "legacy_dataset",
        },
        "outcome": normalized_outcome,
        "streams": streams,
        "cameras": cameras,
        "capabilities": capabilities,
        "quality_events": quality_events,
    }


def _units(joint_names: list[str], units: str | None) -> list[str]:
    if isinstance(units, str) and units:
        return [units for _ in joint_names]
    return ["unknown" for _ in joint_names]
