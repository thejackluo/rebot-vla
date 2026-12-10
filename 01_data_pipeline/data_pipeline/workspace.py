"""Revisioned single-writer workspace storage for Milestone 1.

The store is intentionally small: append-only JSONL record histories plus a
content-addressed asset directory.  No database server, no ORM, and no raw
source mutation.  A crash during an append leaves at most a truncated final
line; readers ignore that tail and the next writer repairs it so the previous
durable revision stays readable.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
from pathlib import Path

from .records import (
    IMMUTABLE_RECORD_KINDS,
    RECORD_KINDS,
    domain_error,
    make_record,
    require_urlsafe_id,
    validate_record_envelope,
)

_LOCK = threading.RLock()

_EXTENSIONS = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".mp4",
    "audio/wav": ".wav",
}


class WorkspaceStore:
    """Keep append-only record revisions and indexed assets for one writer process."""

    def __init__(self, workspace_root: str | Path):
        if not isinstance(workspace_root, (str, Path)):
            domain_error("invalid_record", "workspace_root must be a path")
        self.root = Path(workspace_root).expanduser().resolve()
        self.records_dir = self.root / "records"
        self.assets_dir = self.root / "assets"
        self.records_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir.mkdir(parents=True, exist_ok=True)

    # -- records ----------------------------------------------------------
    def _record_path(self, episode_key: str) -> Path:
        require_urlsafe_id(episode_key, "episode_key")
        return self.records_dir / f"{episode_key}.jsonl"

    def _read_history(self, episode_key: str) -> list[dict]:
        path = self._record_path(episode_key)
        if not path.is_file():
            return []
        data = path.read_bytes()
        if not data:
            return []
        # Decode individual lines so an interrupted multibyte character in the
        # final append cannot hide the earlier, complete record history.
        lines = data.split(b"\n")
        if lines and lines[-1] == b"":
            lines.pop()
        last_index = len(lines) - 1
        records: list[dict] = []
        for index, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                record = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                if index == last_index:
                    # Interrupted append: the previous revision stays the truth.
                    break
                domain_error(
                    "invalid_record",
                    "workspace history contains invalid JSON",
                    {"file": str(path), "line": index + 1},
                )
            validate_record_envelope(record)
            if record["episode_key"] != episode_key:
                domain_error(
                    "invalid_record",
                    "workspace history episode_key mismatch",
                    {"file": str(path), "line": index + 1},
                )
            records.append(record)
        return records

    def read_latest(self, episode_key: str) -> list[dict]:
        """Return independent copies of the newest revision per record identity."""
        latest: dict[tuple[str, str], dict] = {}
        for record in self._read_history(episode_key):
            key = (record["kind"], record["record_id"])
            previous = latest.get(key)
            if previous is not None and record["revision"] <= previous["revision"]:
                domain_error(
                    "invalid_record",
                    "workspace history revisions are not monotonic",
                    {"kind": record["kind"], "record_id": record["record_id"]},
                )
            latest[key] = record
        return [
            copy.deepcopy(record)
            for record in sorted(latest.values(), key=lambda r: (r["kind"], r["record_id"]))
        ]

    def read_history(self, episode_key: str) -> list[dict]:
        """Return all readable revisions, excluding only an interrupted final tail."""
        return copy.deepcopy(self._read_history(episode_key))

    def read_revision(
        self, episode_key: str, kind: str, record_id: str, revision: int
    ) -> dict:
        """Find an exact archived revision or raise not_found instead of using latest."""
        for record in self._read_history(episode_key):
            if (
                record["kind"] == kind
                and record["record_id"] == record_id
                and record["revision"] == revision
            ):
                return copy.deepcopy(record)
        domain_error(
            "not_found",
            "record revision is not in the workspace history",
            {"kind": kind, "record_id": record_id, "revision": revision},
        )

    def asset_descriptors(self) -> list[dict]:
        """List indexed assets, including those whose files are currently missing."""
        descriptors = []
        for media_id in sorted(self._load_index()):
            descriptor = self.asset_descriptor(media_id)
            if descriptor is not None:
                descriptors.append(descriptor)
        return descriptors

    def latest(self, episode_key: str) -> dict[tuple[str, str], dict]:
        """Index the latest records by (kind, record_id) for revision checks."""
        return {
            (record["kind"], record["record_id"]): record
            for record in self.read_latest(episode_key)
        }

    def _repair_partial_tail(self, path: Path) -> None:
        """Keep complete final records and discard only an undecodable JSON tail.

        A missing newline alone does not mean the record is incomplete. Readers
        already accept a complete final object, so repair must retain it before
        the next revision is appended. Earlier corruption is rejected by the
        history read in save(), not repaired here.
        """
        if not path.is_file():
            return
        data = path.read_bytes()
        if not data or data.endswith(b"\n"):
            return
        cut = data.rfind(b"\n")
        try:
            json.loads(data[cut + 1:].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            repaired = data[: cut + 1] if cut >= 0 else b""
        else:
            repaired = data + b"\n"
        temporary = path.with_name(path.name + ".repair")
        with temporary.open("wb") as handle:
            handle.write(repaired)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)

    def save(
        self,
        kind: str,
        record_id: str,
        episode_key: str,
        payload: dict,
        expected_revision: int,
    ) -> dict:
        """Append the next revision after checking conflicts and evidence immutability."""
        if kind not in RECORD_KINDS:
            domain_error("invalid_record", "unsupported record kind", {"kind": kind})
        require_urlsafe_id(record_id, "record_id")
        require_urlsafe_id(episode_key, "episode_key")
        if not isinstance(expected_revision, int) or isinstance(expected_revision, bool):
            domain_error("revision_conflict", "expected_revision must be an integer")
        with _LOCK:
            previous = self.latest(episode_key).get((kind, record_id))
            current = previous["revision"] if previous is not None else 0
            if kind in IMMUTABLE_RECORD_KINDS and previous is not None:
                domain_error(
                    "invalid_record",
                    "immutable evidence records cannot be updated",
                    {"kind": kind, "record_id": record_id},
                )
            if expected_revision != current:
                domain_error(
                    "revision_conflict",
                    "record revision conflict",
                    {"expected_revision": expected_revision, "current_revision": current},
                )
            record = make_record(
                kind, record_id, current + 1, episode_key, copy.deepcopy(payload)
            )
            validate_record_envelope(record)

            path = self._record_path(episode_key)
            self._repair_partial_tail(path)
            encoded = json.dumps(
                record, ensure_ascii=False, sort_keys=True, allow_nan=False
            )
            with path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(encoded + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            return copy.deepcopy(record)

    # -- assets -----------------------------------------------------------
    def _index_path(self) -> Path:
        return self.assets_dir / "index.json"

    def _load_index(self) -> dict:
        path = self._index_path()
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            domain_error(
                "invalid_record",
                "asset index is not readable",
                {"path": str(path), "error": str(exc)},
            )
        if not isinstance(data, dict):
            domain_error("invalid_record", "asset index must be an object")
        return data

    def _write_index(self, index: dict) -> None:
        path = self._index_path()
        temporary = path.with_name(path.name + ".tmp")
        encoded = json.dumps(index, ensure_ascii=False, sort_keys=True, allow_nan=False)
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(encoded + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)

    @staticmethod
    def _extension_for(media_id: str, content_type: str) -> str:
        base = content_type.split(";", 1)[0].strip().lower()
        extension = _EXTENSIONS.get(base)
        if extension is not None:
            return extension
        if base == "application/json":
            return ".json"
        domain_error(
            "unsupported_media",
            "asset content_type has no registered extension",
            {"content_type": content_type, "media_id": media_id},
        )

    def write_asset(
        self, media_id: str, content: bytes, content_type: str
    ) -> dict:
        """Publish asset bytes before its index entry; never replace different content."""
        require_urlsafe_id(media_id, "media_id")
        if not isinstance(content, (bytes, bytearray)):
            domain_error("invalid_record", "asset content must be bytes")
        if not content:
            domain_error("invalid_record", "asset content must not be empty")
        digest = hashlib.sha256(content).hexdigest()
        extension = self._extension_for(media_id, content_type)
        with _LOCK:
            index = self._load_index()
            existing = index.get(media_id)
            if existing is not None:
                if existing.get("sha256") != digest:
                    domain_error(
                        "invalid_record",
                        "asset media_id already exists with different content",
                        {"media_id": media_id},
                    )
                target = self.assets_dir / existing["filename"]
                if not target.is_file():
                    domain_error(
                        "unavailable",
                        "registered asset file is missing",
                        {"media_id": media_id, "filename": existing["filename"]},
                    )
                return {
                    "media_id": media_id,
                    "path": str(target),
                    "content_type": existing["content_type"],
                    "byte_length": existing["byte_length"],
                    "availability": "available",
                }

            filename = f"{media_id}{extension}"
            target = self.assets_dir / filename
            if target.exists():
                domain_error(
                    "invalid_record",
                    "asset file already exists outside the index",
                    {"media_id": media_id, "filename": filename},
                )
            temporary = target.with_name(target.name + ".tmp")
            with temporary.open("wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)

            index[media_id] = {
                "filename": filename,
                "content_type": content_type,
                "byte_length": len(content),
                "sha256": digest,
            }
            self._write_index(index)
            return {
                "media_id": media_id,
                "path": str(target),
                "content_type": content_type,
                "byte_length": len(content),
                "availability": "available",
            }

    def asset_descriptor(self, media_id: str) -> dict | None:
        """Resolve an indexed asset with availability, or return None for an unknown ID."""
        require_urlsafe_id(media_id, "media_id", code="unsafe_path")
        entry = self._load_index().get(media_id)
        if entry is None:
            return None
        target = self.assets_dir / entry["filename"]
        return {
            "media_id": media_id,
            "path": str(target),
            "content_type": entry["content_type"],
            "byte_length": entry.get("byte_length"),
            "sha256": entry.get("sha256"),
            "availability": "available" if target.is_file() else "missing",
        }

    def asset_availability(self, media_id: str) -> str:
        """Distinguish an absent file (missing) from an unregistered ID (unknown)."""
        descriptor = self.asset_descriptor(media_id)
        if descriptor is None:
            return "unknown"
        return descriptor["availability"]
