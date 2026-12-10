"""Video-only annotation source (no fabricated robot streams)."""

from __future__ import annotations

from pathlib import Path

from ..records import (
    OUTCOMES,
    domain_error,
    episode_key_for,
    media_id_for,
    quality_event,
    validate_episode_bundle,
)
from .common import (
    base_episode,
    content_type_for,
    positive_number_or_none,
    read_json,
    resolve_root,
    resolve_within,
    sha256_file,
    source_object,
    unknown_task,
    validate_registration,
)

DESCRIPTOR_NAMES = ("video.json", "descriptor.json")


class VideoOnlyAdapter:
    """Support annotation from a video descriptor without synthetic robot streams."""

    kind = "video_only"

    def __init__(self, registration):
        self.registration = validate_registration(registration)
        self.root = resolve_root(self.registration)
        descriptor_path, descriptor = self._load_descriptor()
        self.descriptor = descriptor
        self._media: dict[str, dict] = {}
        self._quality: list[dict] = []
        self._hashes = {
            str(descriptor_path.name): sha256_file(descriptor_path)
        }
        identity = (
            descriptor.get("episode_id")
            or descriptor.get("session_id")
            or descriptor_path.stem
        )
        provided = descriptor.get("episode_key")
        if isinstance(provided, str) and provided and all(
            ch.isalnum() or ch in "._~-" for ch in provided
        ):
            self.episode_key = provided
        else:
            self.episode_key = episode_key_for(
                self.registration["source_id"],
                self.registration["revision"],
                f"video:{identity}",
            )
        self._duration = self._number_or_none(descriptor.get("duration_s"), "duration_s")
        self._fps = self._number_or_none(descriptor.get("fps"), "fps")
        self._outcome = descriptor.get("outcome")
        if self._outcome not in OUTCOMES:
            self._outcome = "unknown"
        self._task = unknown_task()
        task = descriptor.get("task")
        if isinstance(task, dict):
            self._task = {
                "task_id": task.get("task_id"),
                "instruction_id": task.get("instruction_id"),
                "instruction_revision": task.get("instruction_revision"),
                "text": task.get("text"),
                "native_task_index": task.get("native_task_index"),
                "provenance": task.get("provenance", "video_descriptor"),
            }
        elif isinstance(descriptor.get("task_text"), str):
            self._task["text"] = descriptor["task_text"]
            self._task["provenance"] = "video_descriptor"
        self._cameras = self._build_cameras(descriptor)

    @staticmethod
    def _number_or_none(value, field):
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            domain_error("invalid_record", f"video descriptor {field} must be a number or null")
        import math

        if not math.isfinite(float(value)) or float(value) <= 0:
            return None
        return float(value)

    def _load_descriptor(self):
        if self.root.is_file():
            descriptor_path = self.root
            root_dir = self.root.parent
            self.root = root_dir
        else:
            descriptor_path = None
            for name in DESCRIPTOR_NAMES:
                candidate = self.root / name
                if candidate.is_file():
                    descriptor_path = candidate
                    break
            if descriptor_path is None:
                domain_error(
                    "not_found",
                    "video-only source requires video.json or descriptor.json",
                    {"root": str(self.root)},
                )
        descriptor = read_json(descriptor_path, what="video descriptor")
        if not isinstance(descriptor, dict):
            domain_error("invalid_record", "video descriptor must be an object")
        return descriptor_path, descriptor

    def _media_map(self) -> dict:
        path = self.root / "media-map.json"
        if not path.is_file():
            return {}
        mapping = read_json(path, what="media-map.json")
        if not isinstance(mapping, dict):
            domain_error("invalid_record", "media-map.json must be an object")
        return mapping

    def _build_cameras(self, descriptor) -> list[dict]:
        entries = descriptor.get("cameras")
        if entries is None:
            return []
        if not isinstance(entries, list):
            domain_error("invalid_record", "video descriptor cameras must be a list")
        media_map = self._media_map()
        cameras = []
        for entry in entries:
            if not isinstance(entry, dict):
                domain_error("invalid_record", "video camera entries must be objects")
            camera_id = entry.get("camera_id")
            if not isinstance(camera_id, str) or not camera_id:
                domain_error("invalid_record", "video camera requires camera_id")
            if "file" in entry:
                relative = entry["file"]
                media_id = media_id_for(
                    self.registration["source_id"],
                    self.registration["revision"],
                    f"video:media:{str(relative).replace(chr(92), '/')}",
                )
            elif "media_id" in entry and isinstance(media_map, dict):
                media_id = entry["media_id"]
                if media_id not in media_map:
                    domain_error(
                        "not_found",
                        "media-map.json has no entry for camera media_id",
                        {"media_id": media_id},
                    )
                relative = media_map[media_id]
            else:
                domain_error("invalid_record", "video camera requires file or media_id")
            path = resolve_within(self.root, relative, field="media")
            exists = path.is_file()
            self._media[media_id] = {
                "path": path,
                "content_type": content_type_for(path),
                "exists": exists,
            }
            mapping = entry.get("mapping", "unknown")
            if mapping not in ("verified", "metadata_only", "unknown"):
                domain_error("invalid_record", "unsupported video mapping", {"mapping": mapping})
            start = entry.get("segment_start_s")
            end = entry.get("segment_end_s")
            if start is None and self._duration is not None:
                start = 0.0
            if end is None and self._duration is not None:
                end = self._duration
            if start is not None:
                if not isinstance(start, (int, float)) or isinstance(start, bool):
                    domain_error("invalid_record", "video camera segment_start_s must be numeric")
                start = float(start)
            if end is not None:
                if not isinstance(end, (int, float)) or isinstance(end, bool):
                    domain_error("invalid_record", "video camera segment_end_s must be numeric")
                end = float(end)
            if start is not None and end is not None:
                if start < 0 or not start < end:
                    domain_error("invalid_record", "video camera segment must satisfy start_s < end_s")
                if self._duration is not None and end > self._duration + 1e-9:
                    domain_error("invalid_record", "video camera segment exceeds episode duration")
            if self._duration is None and end is not None:
                domain_error(
                    "invalid_record",
                    "a video camera end is unbounded without a declared duration",
                )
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

    def media_descriptor(self, media_id: str):
        return self._media.get(media_id)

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
        bundle = base_episode(
            self.registration,
            episode_key=self.episode_key,
            episode_index=None,
            duration_s=self._duration,
            fps=self._fps,
            task=dict(self._task),
            outcome=self._outcome,
        )
        available = any(camera["availability"] == "available" for camera in self._cameras)
        bundle["source"] = source_object(self.registration, dict(self._hashes))
        bundle["streams"] = {}
        bundle["cameras"] = [dict(camera) for camera in self._cameras]
        bundle["capabilities"] = {
            "video": "available" if available else ("missing" if self._cameras else "missing"),
            "state": "missing",
            "action": "missing",
            "tracking": "unknown",
            "calibration": "unknown",
            "task": "available" if self._task["text"] else "missing",
            "audio": (
                "available"
                if any(camera.get("has_audio") is True for camera in self._cameras)
                else "unknown"
            ),
        }
        bundle["quality_events"] = list(self._quality)
        if self._duration is None:
            bundle["quality_events"].append(
                quality_event("media", self.episode_key, "duration_s", "missing_value", "null")
            )
        return validate_episode_bundle(bundle)
