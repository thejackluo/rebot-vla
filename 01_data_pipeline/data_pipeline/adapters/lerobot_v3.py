"""Native LeRobotDataset v3 Parquet/MP4 adapter (read-only)."""

from __future__ import annotations

import copy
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
    read_json,
    resolve_root,
    resolve_within,
    sha256_file,
    source_object,
    unknown_task,
    validate_registration,
)

DEFAULT_DATA_TEMPLATE = "data/chunk-{chunk_index:03d}/file-{file_index:03d}.parquet"
DEFAULT_VIDEO_TEMPLATE = "videos/{video_key}/chunk-{chunk_index:03d}/file-{file_index:03d}.mp4"
EPISODE_METADATA_GLOB = "meta/episodes/**/*.parquet"

NON_FEATURE_COLUMNS = {"timestamp", "frame_index", "episode_index", "index", "task_index"}


class LeRobotV3Adapter:
    """Read native episode metadata, selected Parquet rows, and camera segments.

    Episode identity is independent of shard identity: several episodes can
    share a data/video file while retaining different row and time ranges.
    """

    kind = "lerobot"

    def _relative(self, path: Path) -> str:
        return str(path.relative_to(self.root)).replace("\\", "/")

    def __init__(self, registration):
        self.registration = validate_registration(registration)
        self.root = resolve_root(self.registration)
        if not self.root.is_dir():
            domain_error(
                "not_found",
                "LeRobot v3 root must be a dataset directory",
                {"root": str(self.root)},
            )
        self.profile = parse_profile(self.registration.get("profile"))
        info_path = self.root / "meta" / "info.json"
        if not info_path.is_file():
            domain_error(
                "not_found",
                "LeRobot v3 dataset is missing meta/info.json",
                {"root": str(self.root)},
            )
        self.info = read_json(info_path, what="meta/info.json")
        version = self.info.get("codebase_version")
        if not isinstance(version, str) or not version.startswith("v3"):
            domain_error(
                "unsupported_version",
                "only LeRobot v3 metadata is supported",
                {"codebase_version": version},
            )
        features = self.info.get("features")
        if not isinstance(features, dict):
            domain_error("invalid_record", "meta/info.json features must be an object")
        self.features = features
        self.fps = positive_number_or_none(self.info.get("fps"))

        self._hashes = {self._relative(info_path): sha256_file(info_path)}
        self._media: dict[str, dict] = {}
        self._episode_meta = self._load_episode_metadata()
        self._tasks = self._load_tasks()
        self._summaries: dict[str, dict] = {}
        self._key_to_index: dict[str, int] = {}
        self._build_summaries()

    # -- metadata ---------------------------------------------------------
    def _load_episode_metadata(self) -> dict[int, dict]:
        meta: dict[int, dict] = {}
        for path in sorted(self.root.glob(EPISODE_METADATA_GLOB)):
            self._hashes[self._relative(path)] = sha256_file(path)
            table = self._read_table(path)
            rows = table.to_pylist()
            for row in rows:
                index = row.get("episode_index")
                if not isinstance(index, int):
                    domain_error(
                        "invalid_record",
                        "episode metadata is missing an integer episode_index",
                        {"file": str(path.relative_to(self.root))},
                    )
                if index in meta:
                    domain_error(
                        "invalid_record",
                        "duplicate episode_index in LeRobot metadata",
                        {"episode_index": index},
                    )
                meta[index] = row
        if not meta:
            domain_error(
                "invalid_record",
                "LeRobot dataset contains no episode metadata rows",
                {"root": str(self.root)},
            )
        return meta

    def _load_tasks(self) -> dict[int, str]:
        path = self.root / "meta" / "tasks.parquet"
        if not path.is_file():
            return {}
        self._hashes[self._relative(path)] = sha256_file(path)
        # Read with pyarrow rather than pandas: real exports may declare the
        # task text as the parquet pandas index, which pandas hides from
        # ``columns``.  ``to_pylist`` keeps both ``task_index`` and ``task``.
        rows = self._read_table(path).to_pylist()
        tasks: dict[int, str] = {}
        for label, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            index = row.get("task_index", label)
            if index is None:
                index = label
            try:
                index = int(index)
            except (TypeError, ValueError):
                continue
            text = row.get("task")
            if isinstance(text, str):
                tasks[index] = text
        return tasks

    def _read_table(self, path: Path):
        try:
            import pyarrow.parquet as pq
        except ImportError as exc:  # pragma: no cover - root dependency
            domain_error("unavailable", "pyarrow is required to read Parquet", {"error": str(exc)})
        try:
            return pq.read_table(path)
        except Exception as exc:  # noqa: BLE001 - surface as domain evidence
            domain_error(
                "invalid_record",
                "Parquet shard could not be read",
                {"path": str(path), "error": str(exc)},
            )

    def _data_rel_path(self, row: dict) -> Path:
        template = self.info.get("data_path", DEFAULT_DATA_TEMPLATE)
        if not isinstance(template, str):
            domain_error("invalid_record", "info.json data_path must be a string")
        chunk = row.get("data/chunk_index")
        file = row.get("data/file_index")
        if chunk is None or file is None:
            domain_error(
                "invalid_record",
                "episode metadata is missing data shard indices",
                {"episode_index": row.get("episode_index")},
            )
        try:
            relative = template.format(chunk_index=int(chunk), file_index=int(file))
        except (KeyError, ValueError, IndexError) as exc:
            domain_error(
                "invalid_record",
                "data path template could not be formatted",
                {"template": template, "error": str(exc)},
            )
        return resolve_within(self.root, relative, field="data_path")

    def _video_rel_path(self, feature: str, row: dict) -> Path | None:
        chunk = row.get(f"videos/{feature}/chunk_index")
        file = row.get(f"videos/{feature}/file_index")
        if chunk is None or file is None:
            return None
        template = self.info.get("video_path", DEFAULT_VIDEO_TEMPLATE)
        if not isinstance(template, str):
            domain_error("invalid_record", "info.json video_path must be a string")
        try:
            relative = template.format(
                video_key=feature, chunk_index=int(chunk), file_index=int(file)
            )
        except (KeyError, ValueError, IndexError) as exc:
            domain_error(
                "invalid_record",
                "video path template could not be formatted",
                {"template": template, "error": str(exc)},
            )
        return resolve_within(self.root, relative, field="video_path")

    def _feature_names(self, feature: str) -> list[str]:
        info = self.features.get(feature)
        if not isinstance(info, dict):
            domain_error("invalid_record", "dataset feature was not declared", {"feature": feature})
        names = info.get("names")
        if names is None:
            shape = info.get("shape")
            length = shape[0] if isinstance(shape, list) and shape else 0
            names = [f"{feature}[{i}]" for i in range(length)]
        if not isinstance(names, list) or not all(isinstance(v, str) for v in names):
            domain_error("invalid_record", "feature names must be strings", {"feature": feature})
        return names

    def _units(self, feature: str, names: list[str]) -> list[str]:
        units_decl = self.profile.get("units", {})
        value = None
        if isinstance(units_decl, dict):
            value = units_decl.get(feature, units_decl.get("default"))
        elif isinstance(units_decl, list):
            value = units_decl
        if value is None:
            return ["unknown" for _ in names]
        if not isinstance(value, list) or len(value) != len(names):
            domain_error(
                "invalid_record",
                "declared units must be a per-channel list",
                {"feature": feature, "names": len(names)},
            )
        return [str(v) if v is not None else "unknown" for v in value]

    def _semantics(self, feature: str) -> str:
        declared = self.profile.get("semantics", {})
        if isinstance(declared, dict) and feature in declared:
            return declared[feature]
        return "unknown"

    def _feature_override(self, key: str, default: str | None):
        return self.profile.get(key, default)

    # -- summaries --------------------------------------------------------
    def _summary_task_text(self, row: dict) -> str | None:
        tasks = row.get("tasks")
        if isinstance(tasks, (list, tuple)) and tasks:
            if all(isinstance(t, str) for t in tasks):
                return tasks[0]
        return None

    def _build_summaries(self) -> None:
        for index, row in sorted(self._episode_meta.items()):
            length = row.get("length")
            duration = None
            if isinstance(length, int) and self.fps:
                duration = float(length) / float(self.fps)
            key = episode_key_for(
                self.registration["source_id"],
                self.registration["revision"],
                f"lerobot:episode:{index}",
            )
            self._key_to_index[key] = index
            self._summaries[key] = {
                "episode_key": key,
                "source_id": self.registration["source_id"],
                "task_text": self._summary_task_text(row) or self._single_task_text(),
                "duration_s": duration,
                "outcome": "unknown",
            }

    def _single_task_text(self):
        if len(self._tasks) == 1:
            return next(iter(self._tasks.values()))
        return None

    def summaries(self) -> list[dict]:
        return [dict(self._summaries[key]) for key in sorted(self._summaries)]

    # -- media ------------------------------------------------------------
    def _register_camera_media(self, feature: str, row: dict) -> dict:
        path = self._video_rel_path(feature, row)
        if path is None:
            domain_error(
                "invalid_record",
                "episode metadata is missing video shard indices",
                {"feature": feature, "episode_index": row.get("episode_index")},
            )
        relative = str(path.relative_to(self.root)).replace("\\", "/")
        media_id = media_id_for(
            self.registration["source_id"],
            self.registration["revision"],
            f"lerobot:video:{relative}",
        )
        exists = path.is_file()
        self._media[media_id] = {
            "path": path,
            "content_type": content_type_for(path),
            "exists": exists,
        }
        start = row.get(f"videos/{feature}/from_timestamp")
        end = row.get(f"videos/{feature}/to_timestamp")
        return {
            "camera_id": self._camera_id(feature),
            "media_id": media_id,
            "segment_start_s": float(start) if isinstance(start, (int, float)) else None,
            "segment_end_s": float(end) if isinstance(end, (int, float)) else None,
            "availability": "available" if exists else "missing",
            "mapping": self._camera_mapping(feature),
            "width": self._camera_dimension(feature, 1),
            "height": self._camera_dimension(feature, 0),
            "fps": self.fps,
            "has_audio": self._camera_has_audio(feature),
        }

    def _camera_has_audio(self, feature: str):
        """Read the publisher's declared audio flag; unknown stays null."""
        info = self.features.get(feature)
        if isinstance(info, dict):
            nested = info.get("info")
            if isinstance(nested, dict) and isinstance(nested.get("has_audio"), bool):
                return nested["has_audio"]
            if isinstance(info.get("has_audio"), bool):
                return info["has_audio"]
        options = self._camera_options(feature)
        if isinstance(options.get("has_audio"), bool):
            return options["has_audio"]
        return None

    def _camera_options(self, feature: str) -> dict:
        cameras = self.profile.get("camera_features", {})
        if isinstance(cameras, dict):
            value = cameras.get(feature)
            if isinstance(value, dict):
                return value
        return {}

    def _camera_id(self, feature: str) -> str:
        options = self._camera_options(feature)
        value = options.get("camera_id")
        if isinstance(value, str) and value:
            return value
        return feature.rsplit(".", 1)[-1]

    def _camera_mapping(self, feature: str) -> str:
        options = self._camera_options(feature)
        value = options.get("mapping", self.profile.get("video_mapping", "metadata_only"))
        if value not in ("verified", "metadata_only", "unknown"):
            domain_error("invalid_record", "unsupported declared video mapping", {"mapping": value})
        return value

    def _camera_dimension(self, feature: str, position: int):
        info = self.features.get(feature, {})
        shape = info.get("shape") if isinstance(info, dict) else None
        if isinstance(shape, list) and len(shape) > position:
            value = shape[position]
            if isinstance(value, int) and value > 0:
                return value
        return None

    def media_descriptor(self, media_id: str):
        return self._media.get(media_id)

    # -- bundle -----------------------------------------------------------
    def _video_features(self) -> list[str]:
        declared = self.profile.get("camera_features")
        if isinstance(declared, list):
            return [str(v) for v in declared]
        return [
            name
            for name, info in self.features.items()
            if isinstance(info, dict) and "video" in str(info.get("dtype", "")).lower()
        ]

    def _stream_from_columns(
        self,
        stream_name: str,
        feature: str,
        table,
        positions: list[int],
        quality: list[dict],
    ) -> dict:
        names = self._feature_names(feature)
        if feature not in table.column_names:
            domain_error("invalid_record", "declared feature is absent from the shard", {"feature": feature})
        raw_values = table.column(feature).to_pylist()
        samples = []
        for ordinal, position in enumerate(positions):
            values_in = raw_values[position]
            if values_in is None:
                values_in = []
            elif not isinstance(values_in, list):
                values_in = [values_in]
            frame_index = None
            sample_id = f"{stream_name}-{ordinal}"
            values = []
            for channel, value in enumerate(values_in):
                if value is None:
                    values.append(None)
                    quality.append(
                        quality_event(stream_name, sample_id, f"values[{channel}]", "missing_value", "null")
                    )
                elif isinstance(value, bool):
                    values.append(None)
                    quality.append(
                        quality_event(
                            stream_name, sample_id, f"values[{channel}]", "invalid_token", str(value)
                        )
                    )
                elif isinstance(value, (int, float)):
                    numeric = float(value)
                    if not math.isfinite(numeric):
                        raw = "NaN" if math.isnan(numeric) else ("inf" if numeric > 0 else "-inf")
                        values.append(None)
                        quality.append(
                            quality_event(
                                stream_name, sample_id, f"values[{channel}]", "nonfinite", raw
                            )
                        )
                    else:
                        values.append(value)
                else:
                    values.append(None)
                    quality.append(
                        quality_event(
                            stream_name,
                            sample_id,
                            f"values[{channel}]",
                            "invalid_token",
                            str(value),
                        )
                    )
            if len(values_in) != len(names):
                quality.append(
                    quality_event(
                        stream_name,
                        sample_id,
                        "values",
                        "shape_mismatch",
                        f"expected {len(names)} got {len(values_in)}",
                    )
                )
            samples.append(
                {
                    "sample_id": sample_id,
                    "frame_index": frame_index,
                    "t_s": None,
                    "values": values,
                    "source_ref": {"file_id": "", "row": position},
                }
            )
        return {
            "names": names,
            "units": self._units(feature, names),
            "semantics": self._semantics(feature),
            "clock_id": self.profile.get("clock_id") or f"{self.registration['source_id']}:native",
            "nominal_rate_hz": nominal_rate(
                self.profile, None, stream_name, default=self.fps
            ),
            "population": self.registration["population"],
            "samples": samples,
        }

    def _fill_timestamps(self, stream_name, stream, table, positions, quality):
        timestamp_feature = self._feature_override("timestamp_feature", "timestamp")
        frame_feature = self._feature_override("frame_index_feature", "frame_index")
        times = table.column(timestamp_feature).to_pylist() if timestamp_feature in table.column_names else None
        frames = table.column(frame_feature).to_pylist() if frame_feature in table.column_names else None
        for ordinal, sample in enumerate(stream["samples"]):
            name = stream_name
            sample_id = sample["sample_id"]
            if times is None:
                quality.append(quality_event(name, sample_id, "t_s", "missing_value", "column"))
            else:
                raw = times[positions[ordinal]]
                if raw is None:
                    quality.append(quality_event(name, sample_id, "t_s", "missing_value", "null"))
                elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
                    if math.isfinite(float(raw)):
                        sample["t_s"] = float(raw)
                    else:
                        token = "NaN" if math.isnan(float(raw)) else ("inf" if raw > 0 else "-inf")
                        quality.append(quality_event(name, sample_id, "t_s", "nonfinite", token))
                else:
                    quality.append(quality_event(name, sample_id, "t_s", "invalid_token", str(raw)))
            if frames is not None:
                raw_frame = frames[positions[ordinal]]
                if isinstance(raw_frame, int) and not isinstance(raw_frame, bool):
                    sample["frame_index"] = raw_frame
                elif raw_frame is not None:
                    quality.append(
                        quality_event(name, sample_id, "frame_index", "invalid_token", str(raw_frame))
                    )

    def load_bundle(self, episode_key: str) -> dict:
        index = self._key_to_index.get(episode_key)
        if index is None:
            domain_error("not_found", "unknown episode_key", {"episode_key": episode_key})
        row = self._episode_meta[index]
        data_path = self._data_rel_path(row)
        if not data_path.is_file():
            domain_error(
                "unavailable",
                "episode data shard is missing",
                {"episode_index": index, "path": str(data_path)},
            )
        relative = str(data_path.relative_to(self.root)).replace("\\", "/")
        if relative not in self._hashes:
            self._hashes[relative] = sha256_file(data_path)

        table = self._read_table(data_path)
        episode_feature = self._feature_override("episode_index_feature", "episode_index")
        if episode_feature not in table.column_names:
            domain_error("invalid_record", "data shard lacks an episode index column")
        all_episodes = table.column(episode_feature).to_pylist()
        positions = [i for i, value in enumerate(all_episodes) if value == index]
        if not positions:
            domain_error(
                "unavailable",
                "episode has no rows in the referenced shard",
                {"episode_index": index},
            )

        quality: list[dict] = []
        streams = {}
        state_feature = self._feature_override("state_feature", "observation.state")
        action_feature = self._feature_override("action_feature", "action")
        leader_feature = self._feature_override("leader_feature", None)
        for stream_name, feature in (
            ("state", state_feature),
            ("action", action_feature),
            ("leader", leader_feature),
        ):
            if feature and feature in self.features:
                stream = self._stream_from_columns(stream_name, feature, table, positions, quality)
                self._fill_timestamps(stream_name, stream, table, positions, quality)
                for sample in stream["samples"]:
                    sample["source_ref"]["file_id"] = relative
                streams[stream_name] = stream

        task_index_feature = self._feature_override("task_index_feature", "task_index")
        native_task_index = None
        if task_index_feature in table.column_names:
            task_values = table.column(task_index_feature).to_pylist()
            first = task_values[positions[0]]
            if isinstance(first, int) and not isinstance(first, bool):
                native_task_index = first
            distinct = {
                value
                for value in (task_values[pos] for pos in positions)
                if isinstance(value, int) and not isinstance(value, bool)
            }
            if len(distinct) > 1:
                quality.append(
                    quality_event(
                        "task",
                        episode_key,
                        "task_index",
                        "inconsistent_value",
                        ",".join(str(v) for v in sorted(distinct)),
                    )
                )
        task = unknown_task()
        task["native_task_index"] = native_task_index
        text = self._tasks.get(native_task_index) if native_task_index is not None else None
        if text is None:
            inline = row.get("tasks")
            if (
                isinstance(inline, (list, tuple))
                and native_task_index is not None
                and 0 <= native_task_index < len(inline)
                and isinstance(inline[native_task_index], str)
            ):
                text = inline[native_task_index]
        if isinstance(text, str):
            task["text"] = text
            task["provenance"] = "lerobot_native_task_table"

        length = row.get("length")
        duration = None
        if isinstance(length, int) and self.fps:
            duration = float(length) / float(self.fps)
        else:
            finite_times = [
                sample["t_s"]
                for stream in streams.values()
                for sample in stream["samples"]
                if sample["t_s"] is not None
            ]
            if len(finite_times) >= 2:
                span = max(finite_times) - min(finite_times)
                duration = float(span) if span > 0 else None
            if length is None:
                quality.append(
                    quality_event("episode", episode_key, "length", "missing_value", "null")
                )

        if isinstance(length, int):
            actual = len(positions)
            if actual != length:
                quality.append(
                    quality_event(
                        "episode",
                        episode_key,
                        "length",
                        "length_mismatch",
                        f"metadata {length} actual {actual}",
                    )
                )

        cameras = []
        for feature in self._video_features():
            cameras.append(self._register_camera_media(feature, row))

        capabilities = {
            "video": "available" if any(c["availability"] == "available" for c in cameras) else "missing",
            "state": "available" if state_feature in self.features else "missing",
            "action": "available" if action_feature in self.features else "missing",
            "tracking": "unknown",
            "calibration": "unknown",
        }
        if leader_feature and leader_feature in self.features:
            capabilities["leader"] = "available"
        names = []
        for stream in streams.values():
            names.extend(stream["names"])
        capabilities["gripper"] = (
            "available" if any("grip" in name.lower() for name in names) else "unknown"
        )
        capabilities["audio"] = (
            "available"
            if any(camera.get("has_audio") is True for camera in cameras)
            else ("unknown" if any(camera.get("has_audio") is None for camera in cameras) else "missing")
        )

        bundle = base_episode(
            self.registration,
            episode_key=episode_key,
            episode_index=index,
            duration_s=duration,
            fps=self.fps,
            task=task,
            outcome="unknown",
        )
        bundle["source"] = source_object(self.registration, dict(self._hashes))
        bundle["streams"] = streams
        bundle["cameras"] = cameras
        bundle["capabilities"] = capabilities
        bundle["quality_events"] = quality
        simulation = self.profile.get("simulation")
        if isinstance(simulation, dict):
            bundle["simulation"] = copy.deepcopy(simulation)
        return validate_episode_bundle(bundle)
