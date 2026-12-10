"""Adapter for the team ``data-collect`` CSV recording layout.

The producer is external; this adapter reads an explicitly registered
recording directory.  No ROS import, no row-number joins, and no fabricated
cameras/instructions are used.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from ..records import (
    domain_error,
    episode_key_for,
    media_id_for,
    quality_event,
    validate_episode_bundle,
)
from .common import (
    base_episode,
    content_type_for,
    nominal_rate,
    parse_profile,
    positive_number_or_none,
    resolve_root,
    resolve_within,
    sha256_file,
    source_object,
    unknown_task,
    validate_registration,
)

STREAM_FILES = (
    ("leader", "leader.csv", "relative_leader_position"),
    ("action", "target.csv", "commanded_position"),
    ("state", "feedback.csv", "measured_position"),
)

TIME_COLUMNS = ("elapsed_seconds", "elapsed_s", "elapsed", "t_s", "timestamp")
MESSAGE_COLUMNS = {
    "message_index",
    "index",
    "seq",
    "sequence",
    "frame_index",
    "sample_id",
}


def _clockish(column: str) -> bool:
    lowered = column.lower()
    if lowered in TIME_COLUMNS or lowered in MESSAGE_COLUMNS:
        return True
    return any(
        token in lowered
        for token in ("stamp", "receive", "recv", "clock", "monotonic", "epoch", "nanosec", "ns")
    )


def _parse_number(token, *, stream, sample_id, field, quality):
    if token is None:
        quality.append(quality_event(stream, sample_id, field, "missing_value", "null"))
        return None
    text = str(token).strip()
    if text == "":
        quality.append(quality_event(stream, sample_id, field, "missing_value", ""))
        return None
    try:
        value = float(text)
    except ValueError:
        quality.append(quality_event(stream, sample_id, field, "invalid_token", text))
        return None
    if not math.isfinite(value):
        if math.isnan(value):
            raw = "NaN"
        elif value > 0:
            raw = "inf"
        else:
            raw = "-inf"
        quality.append(quality_event(stream, sample_id, field, "nonfinite", raw))
        return None
    return value


class CollectorCsvAdapter:
    """Expose available collector streams without inventing missing robot data.

    Streams retain their own sample order, rates, and original clock tokens.
    Receiver elapsed time supplies review timing, not verified sensor alignment.
    """

    kind = "collector_csv"

    def __init__(self, registration):
        self.registration = validate_registration(registration)
        self.root = resolve_root(self.registration)
        if not self.root.is_dir():
            domain_error(
                "not_found",
                "collector recording root must be a directory",
                {"root": str(self.root)},
            )
        self.profile = parse_profile(self.registration.get("profile"))
        self._hashes: dict[str, str] = {}
        self._metadata = self._load_metadata()
        self._configuration = self._load_configuration()
        self._media: dict[str, dict] = {}
        self._cameras: list[dict] = []
        self._streams: dict[str, dict] = {}
        self._quality: list[dict] = []
        self._task = unknown_task()
        self._duration = None
        self._episode_index = None
        self._outcome = "unknown"
        self._build()

    # -- inputs -----------------------------------------------------------
    def _load_metadata(self):
        path = self.root / "metadata.json"
        if not path.is_file():
            self._metadata_error = None
            return None
        self._hashes["metadata.json"] = sha256_file(path)
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self._metadata_error = str(exc)
            return None
        if not isinstance(data, dict):
            self._metadata_error = "metadata.json is not an object"
            return None
        self._metadata_error = None
        return data

    def _load_configuration(self) -> dict:
        configuration = {}
        for path in sorted(self.root.iterdir()):
            if not path.is_file() or path.suffix.lower() != ".json":
                continue
            if path.name in ("metadata.json", "episode.json", "video.json", "media-map.json"):
                continue
            if not any(token in path.name.lower() for token in ("calib", "mapping", "config")):
                continue
            relative = path.name
            self._hashes[relative] = sha256_file(path)
            try:
                with open(path, "r", encoding="utf-8-sig") as handle:
                    configuration[relative] = json.load(handle)
            except (OSError, json.JSONDecodeError) as exc:
                configuration[relative] = {"_unparsed": str(exc)}
        return configuration

    def _stream_file(self, default_name: str) -> str:
        declared = self.profile.get("files", {})
        if isinstance(declared, dict):
            value = declared.get(default_name, declared.get(default_name.split(".")[0]))
            if isinstance(value, str):
                return value
        return default_name

    # -- parse ------------------------------------------------------------
    def _build(self) -> None:
        metadata = self._metadata or {}
        identity = (
            metadata.get("episode_id")
            or metadata.get("episode_key")
            or metadata.get("session_id")
            or metadata.get("recording_id")
            or self.root.name
        )
        self.episode_key = episode_key_for(
            self.registration["source_id"],
            self.registration["revision"],
            f"collector:{identity}",
        )
        if isinstance(metadata.get("episode_index"), int) and not isinstance(
            metadata.get("episode_index"), bool
        ):
            self._episode_index = metadata["episode_index"]
        outcome = metadata.get("outcome")
        if outcome in ("success", "failure", "unknown"):
            self._outcome = outcome
        else:
            # Recording completion is not task success; never promote it.
            self._outcome = "unknown"
        if self._metadata_error:
            self._quality.append(
                quality_event("metadata", "metadata.json", "json", "invalid_token", self._metadata_error[:200])
            )

        raw_streams = []
        for stream_name, default_name, semantics in STREAM_FILES:
            filename = self._stream_file(default_name)
            path = resolve_within(self.root, filename, field=f"{stream_name}_file")
            if not path.is_file():
                continue
            self._hashes[filename] = sha256_file(path)
            stream = self._read_stream(stream_name, semantics, path, filename)
            if stream is not None:
                raw_streams.append(stream)

        if not raw_streams:
            domain_error(
                "unavailable",
                "collector recording contains no readable CSV streams",
                {"root": str(self.root)},
            )

        finite = [
            sample["_raw_t_s"]
            for stream in raw_streams
            for sample in stream["samples"]
            if sample["_raw_t_s"] is not None
        ]
        origin = min(finite) if finite else None
        for stream in raw_streams:
            for sample in stream["samples"]:
                raw = sample.pop("_raw_t_s")
                if raw is not None and origin is not None:
                    sample["t_s"] = raw - origin
                else:
                    sample["t_s"] = None
                if raw is not None:
                    sample["source_ref"]["elapsed_seconds"] = sample["source_ref"].pop(
                        "_elapsed_token", None
                    )
            self._streams[stream.pop("_name")] = stream

        rebased = [
            sample["t_s"]
            for stream in self._streams.values()
            for sample in stream["samples"]
            if sample["t_s"] is not None
        ]
        if rebased:
            span = max(rebased) - min(rebased)
            if span > 0:
                self._duration = float(span)
        declared_duration = positive_number_or_none(metadata.get("duration_s"))
        if declared_duration is not None:
            self._duration = declared_duration
        self._fps = positive_number_or_none(metadata.get("fps"))

        declared_task = metadata.get("instruction") or metadata.get("task")
        if isinstance(declared_task, str) and declared_task.strip():
            self._task = {
                "task_id": None,
                "instruction_id": None,
                "instruction_revision": None,
                "text": declared_task,
                "native_task_index": None,
                "provenance": "collector_metadata",
            }
        self._cameras = self._build_cameras()
        self._capabilities = self._build_capabilities()

    def _read_stream(self, stream_name, semantics, path: Path, filename: str):
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None:
                    return None
                header = [name for name in reader.fieldnames if name is not None]
                rows = list(reader)
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            domain_error(
                "invalid_record",
                "collector CSV could not be read",
                {"file": filename, "error": str(exc)},
            )
        time_column = next((name for name in header if name in TIME_COLUMNS), None)
        clock_columns = [
            name for name in header if _clockish(name) and name != time_column
        ]
        joint_columns = [
            name for name in header if name not in MESSAGE_COLUMNS and name != time_column and name not in clock_columns
        ]
        if not joint_columns:
            self._quality.append(
                quality_event(stream_name, filename, "columns", "missing_value", "no joint columns")
            )
            return None

        metadata = self._metadata or {}
        units_decl = metadata.get("units") or self.profile.get("units")
        if isinstance(units_decl, dict):
            declared = units_decl.get(stream_name, units_decl.get(filename))
        elif isinstance(units_decl, list):
            declared = units_decl
        else:
            declared = None
        if isinstance(declared, list) and len(declared) == len(joint_columns):
            units = [str(v) if v is not None else "unknown" for v in declared]
        else:
            units = ["unknown" for _ in joint_columns]

        samples = []
        for row_index, row in enumerate(rows):
            sample_id = f"{stream_name}-{row_index}"
            raw_time = None
            if time_column is not None:
                raw_time = _parse_number(
                    row.get(time_column),
                    stream=stream_name,
                    sample_id=sample_id,
                    field="t_s",
                    quality=self._quality,
                )
            else:
                self._quality.append(
                    quality_event(stream_name, sample_id, "t_s", "missing_value", "column")
                )
            values = []
            for channel, column in enumerate(joint_columns):
                values.append(
                    _parse_number(
                        row.get(column),
                        stream=stream_name,
                        sample_id=sample_id,
                        field=f"values[{channel}]",
                        quality=self._quality,
                    )
                )
            source_ref = {
                "file_id": filename,
                "row": row_index,
                "source_clock": {
                    column: ("" if row.get(column) is None else str(row.get(column)))
                    for column in clock_columns
                },
                "_elapsed_token": (
                    None if time_column is None else str(row.get(time_column))
                ),
            }
            samples.append(
                {
                    "sample_id": sample_id,
                    "frame_index": None,
                    "t_s": None,
                    "_raw_t_s": raw_time,
                    "values": values,
                    "source_ref": source_ref,
                }
            )
        clock_id = metadata.get("clock_id") or f"{self.registration['source_id']}:receiver_elapsed"
        return {
            "_name": stream_name,
            "names": joint_columns,
            "units": units,
            "semantics": semantics,
            "clock_id": str(clock_id),
            "nominal_rate_hz": nominal_rate(
                self.profile, metadata, stream_name, default=None
            ),
            "population": self.registration["population"],
            "samples": samples,
        }

    # -- media / capabilities --------------------------------------------
    def _build_cameras(self) -> list[dict]:
        declared = self.profile.get("media")
        if declared is None:
            return []
        if not isinstance(declared, list):
            domain_error("invalid_record", "profile media must be a list")
        cameras = []
        for entry in declared:
            if not isinstance(entry, dict):
                domain_error("invalid_record", "profile media entries must be objects")
            camera_id = entry.get("camera_id")
            if not isinstance(camera_id, str) or not camera_id:
                domain_error("invalid_record", "profile media requires camera_id")
            if "file" in entry:
                relative = entry["file"]
            elif "media_id" in entry and isinstance(self.profile.get("media_map"), dict):
                media_key = entry["media_id"]
                relative = self.profile["media_map"].get(media_key)
                if relative is None:
                    domain_error("not_found", "media map has no path for media_id", {"media_id": media_key})
            else:
                domain_error("invalid_record", "profile media requires file or media_id")
            path = resolve_within(self.root, relative, field="media")
            media_id = media_id_for(
                self.registration["source_id"],
                self.registration["revision"],
                f"collector:media:{str(relative).replace(chr(92), '/')}",
            )
            exists = path.is_file()
            self._media[media_id] = {
                "path": path,
                "content_type": content_type_for(path),
                "exists": exists,
            }
            mapping = entry.get("mapping", "metadata_only")
            if mapping not in ("verified", "metadata_only", "unknown"):
                domain_error("invalid_record", "unsupported media mapping", {"mapping": mapping})
            start = entry.get("segment_start_s", 0.0)
            end = entry.get("segment_end_s")
            if end is None and self._duration is not None:
                end = self._duration
            if start is not None:
                start = float(start)
            if end is not None:
                end = float(end)
                if start is not None and (start < 0 or not start < end):
                    domain_error("invalid_record", "profile media segment is invalid")
                if self._duration is not None and end > self._duration + 1e-9:
                    domain_error("invalid_record", "profile media segment exceeds duration")
            cameras.append(
                {
                    "camera_id": camera_id,
                    "media_id": media_id,
                    "segment_start_s": start,
                    "segment_end_s": end,
                    "availability": "available" if exists else "missing",
                    "mapping": mapping,
                    "width": entry.get("width"),
                    "height": entry.get("height"),
                    "fps": entry.get("fps"),
                    "has_audio": entry.get("has_audio"),
                }
            )
        return cameras

    def _build_capabilities(self) -> dict:
        metadata = self._metadata or {}
        has_mapping = "joint_mapping.json" in self._configuration
        has_calibration = any("calib" in name.lower() for name in self._configuration)
        calibration_flag = metadata.get("calibration_confirmed", metadata.get("calibrated"))
        if calibration_flag is True and (has_calibration or has_mapping):
            calibration = "available"
        elif has_calibration or has_mapping or calibration_flag is False:
            calibration = "unknown" if (has_calibration or has_mapping) else "missing"
        else:
            calibration = "missing"
        video_declared = metadata.get("video")
        if video_declared in ("available", "missing", "unknown"):
            video = video_declared
        else:
            video = "available" if self._cameras else "missing"
        names = [name for stream in self._streams.values() for name in stream["names"]]
        return {
            "video": video,
            "state": "available" if "state" in self._streams else "missing",
            "action": "available" if "action" in self._streams else "missing",
            "leader": "available" if "leader" in self._streams else "missing",
            "task": "available" if self._task["text"] else "missing",
            "gripper": "unknown" if any("grip" in name.lower() for name in names) else "missing",
            "tracking": "unknown",
            "calibration": calibration,
            "clock_alignment": "unverified",
            "audio": "missing",
        }

    def media_descriptor(self, media_id: str):
        return self._media.get(media_id)

    # -- public -----------------------------------------------------------
    def summaries(self) -> list[dict]:
        return [
            {
                "episode_key": self.episode_key,
                "source_id": self.registration["source_id"],
                "task_text": self._task["text"],
                "duration_s": self._duration,
                "outcome": self._outcome,
            }
        ]

    def load_bundle(self, episode_key: str) -> dict:
        if episode_key != self.episode_key:
            domain_error("not_found", "unknown episode_key", {"episode_key": episode_key})
        metadata = self._metadata or {}
        bundle = base_episode(
            self.registration,
            episode_key=self.episode_key,
            episode_index=self._episode_index,
            duration_s=self._duration,
            fps=self._fps,
            task=dict(self._task),
            outcome=self._outcome,
        )
        bundle["source"] = source_object(self.registration, dict(self._hashes))
        bundle["streams"] = {
            name: {
                "names": list(stream["names"]),
                "units": list(stream["units"]),
                "semantics": stream["semantics"],
                "clock_id": stream["clock_id"],
                "population": stream["population"],
                "samples": [dict(sample, source_ref=dict(sample["source_ref"])) for sample in stream["samples"]],
            }
            for name, stream in self._streams.items()
        }
        bundle["cameras"] = [dict(camera) for camera in self._cameras]
        bundle["capabilities"] = dict(self._capabilities)
        bundle["quality_events"] = [dict(event) for event in self._quality]
        # Preserve producer metadata (counts, calibration, mapping) verbatim.
        bundle["source_metadata"] = {
            "recording_metadata": metadata,
            "configuration_files": json.loads(json.dumps(self._configuration, default=str)),
        }
        return validate_episode_bundle(bundle)
