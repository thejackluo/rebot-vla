"""Explicit synthetic-fixture adapter (never a silent production fallback)."""

from __future__ import annotations

import copy
from pathlib import Path

from ..records import (
    domain_error,
    validate_episode_bundle,
)
from .common import (
    content_type_for,
    read_json,
    resolve_root,
    resolve_within,
    validate_registration,
)


class FixtureAdapter:
    """Return a deep-copied, explicitly registered synthetic bundle for tests."""

    kind = "fixture"

    def __init__(self, registration):
        self.registration = validate_registration(registration)
        self.root = resolve_root(self.registration)
        if self.root.is_file():
            bundle_source = self.root
            self.root = self.root.parent
        else:
            bundle_source = self.root / "episode.json"
            if not bundle_source.is_file():
                domain_error(
                    "not_found",
                    "fixture root requires episode.json",
                    {"root": str(self.root)},
                )
        document = read_json(bundle_source, what="fixture episode.json")
        if isinstance(document, dict) and "episode_bundle" in document:
            bundle = document["episode_bundle"]
        else:
            bundle = document
        if not isinstance(bundle, dict):
            domain_error("invalid_record", "fixture episode bundle must be an object")
        validate_episode_bundle(bundle)
        self._bundle = copy.deepcopy(bundle)

        source = self._bundle["source"]
        if source["source_id"] != self.registration["source_id"]:
            domain_error(
                "invalid_record",
                "fixture bundle source_id does not match the registration",
                {
                    "bundle_source_id": source["source_id"],
                    "registered_source_id": self.registration["source_id"],
                },
            )
        if source["revision"] != self.registration["revision"]:
            domain_error(
                "invalid_record",
                "fixture bundle revision does not match the registration",
                {
                    "bundle_revision": source["revision"],
                    "registered_revision": self.registration["revision"],
                },
            )
        if source["kind"] != "fixture":
            domain_error(
                "invalid_record",
                "fixture bundle source kind must be 'fixture'",
                {"kind": source["kind"]},
            )

        self.episode_key = self._bundle["episode_key"]
        self._media: dict[str, dict] = {}
        self._load_media_map()

    def _load_media_map(self) -> None:
        path = self.root / "media-map.json"
        if not path.is_file():
            return
        mapping = read_json(path, what="media-map.json")
        if not isinstance(mapping, dict):
            domain_error("invalid_record", "media-map.json must be an object")
        for media_id, relative in mapping.items():
            if not isinstance(media_id, str) or not isinstance(relative, str):
                domain_error("invalid_record", "media-map.json must map strings to paths")
            target = resolve_within(self.root, relative, field="media")
            self._media[media_id] = {
                "path": target,
                "content_type": content_type_for(target),
                "exists": target.is_file(),
            }

    def media_descriptor(self, media_id: str):
        return self._media.get(media_id)

    def summaries(self) -> list[dict]:
        bundle = self._bundle
        return [
            {
                "episode_key": bundle["episode_key"],
                "source_id": bundle["source"]["source_id"],
                "task_text": bundle["task"]["text"],
                "duration_s": bundle["duration_s"],
                "outcome": bundle["outcome"],
            }
        ]

    def load_bundle(self, episode_key: str) -> dict:
        if episode_key != self._bundle["episode_key"]:
            domain_error("not_found", "unknown episode_key", {"episode_key": episode_key})
        # Frozen fixture shape is returned unchanged (deep copied).
        return copy.deepcopy(self._bundle)
