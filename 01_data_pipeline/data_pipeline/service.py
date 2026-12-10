"""Read-only source access and revisioned review-workspace operations.

``PipelineService`` composes registered source adapters with the revisioned
workspace store and the export builder.  It returns plain dictionaries, raises
the frozen ``ValueError`` envelope for domain failures, and imports no sibling
milestone package.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .adapters import build_adapter
from .records import (
    RECORD_KINDS,
    domain_error,
    ensure_json_finite,
    normalize_media_type,
    require_urlsafe_id,
    stable_id,
    validate_annotation_payload,
    validate_error_event_payload,
    validate_finding_review_payload,
    validate_report_payload,
)
from .workspace import WorkspaceStore

AUDIO_BASE_TYPES = ("audio/webm", "audio/ogg", "audio/mp4", "audio/wav")
MAX_AUDIO_BYTES = 25 * 1024 * 1024
EXPORT_PURPOSES = ("annotation_only", "failure_analysis", "robot_action_candidate")


class PipelineService:
    """Connect registered dataset adapters to one local review workspace.

    Adapters own source layout and episode/media identity. The workspace owns
    saved records and generated assets; neither should modify source recordings.
    Public methods return plain dictionaries shared with the UI and pure services.
    """

    def __init__(self, workspace_root, sources):
        if not isinstance(sources, (list, tuple)):
            domain_error(
                "invalid_record",
                "sources must be a list of source registrations",
            )
        self.workspace_root = Path(workspace_root).expanduser().resolve()
        self.store = WorkspaceStore(self.workspace_root)
        self.adapters = []
        self._episodes: dict[str, dict] = {}
        self._adapter_by_episode: dict[str, object] = {}
        for registration in sources:
            adapter = build_adapter(registration)
            self.adapters.append(adapter)
            for summary in adapter.summaries():
                episode_key = summary["episode_key"]
                if episode_key in self._episodes:
                    domain_error(
                        "invalid_record",
                        "duplicate episode_key across registered sources",
                        {"episode_key": episode_key},
                    )
                self._episodes[episode_key] = dict(summary)
                self._adapter_by_episode[episode_key] = adapter

    # -- discovery --------------------------------------------------------
    def list_episodes(self) -> list[dict]:
        """Return copied episode summaries in stable episode-key order."""
        return [
            dict(self._episodes[key]) for key in sorted(self._episodes)
        ]

    def _adapter_for(self, episode_key: str):
        if not isinstance(episode_key, str) or not episode_key:
            domain_error("not_found", "unknown episode_key", {"episode_key": episode_key})
        adapter = self._adapter_by_episode.get(episode_key)
        if adapter is None:
            domain_error("not_found", "unknown episode_key", {"episode_key": episode_key})
        return adapter

    def get_episode(self, episode_key: str) -> dict:
        """Load a normalized bundle through the adapter registered for this key."""
        return self._adapter_for(episode_key).load_bundle(episode_key)

    # -- records ----------------------------------------------------------
    def get_records(self, episode_key: str) -> list[dict]:
        """Return the latest saved revision of each record, not its full history."""
        self._adapter_for(episode_key)
        return self.store.read_latest(episode_key)

    def save_record(
        self,
        kind: str,
        record_id: str,
        episode_key: str,
        payload: dict,
        expected_revision: int,
    ) -> dict:
        """Validate and append a record using optimistic revision checking.

        Use expected_revision=0 to create a record. Updates must name the current
        revision. Semantic annotation edits invalidate prior approval; immutable
        report/run records cannot be updated. Domain failures use the structured
        ValueError envelope rather than returning an apparently saved record.
        """
        self._adapter_for(episode_key)
        if kind not in RECORD_KINDS:
            domain_error("invalid_record", "unsupported record kind", {"kind": kind})
        require_urlsafe_id(record_id, "record_id")
        if not isinstance(payload, dict):
            domain_error("invalid_record", "record payload must be an object")
        if not isinstance(expected_revision, int) or isinstance(expected_revision, bool):
            domain_error("revision_conflict", "expected_revision must be an integer")

        current = self.store.latest(episode_key).get((kind, record_id))
        current_revision = current["revision"] if current is not None else 0
        if expected_revision != current_revision:
            domain_error(
                "revision_conflict",
                "record revision conflict",
                {"expected_revision": expected_revision, "current_revision": current_revision},
            )

        duration_s = self._episodes[episode_key].get("duration_s")
        previous_payload = current["payload"] if current is not None else None
        prepared = self._prepare_payload(
            kind, payload, duration_s=duration_s, previous_payload=previous_payload
        )
        ensure_json_finite(prepared, "record.payload")
        return self.store.save(
            kind, record_id, episode_key, prepared, expected_revision
        )

    @staticmethod
    def _prepare_payload(kind, payload, *, duration_s, previous_payload):
        if kind == "annotation":
            data, changed = validate_annotation_payload(
                payload, duration_s=duration_s, previous_payload=previous_payload
            )
            if previous_payload is not None and changed:
                if data.get("annotation_kind") == "instruction" and (
                    previous_payload.get("text") != data.get("text")
                ):
                    previous_revision = previous_payload.get("instruction_revision")
                    if (
                        isinstance(previous_revision, int)
                        and not isinstance(previous_revision, bool)
                        and previous_revision >= 1
                    ):
                        data["instruction_revision"] = previous_revision + 1
                if (
                    previous_payload.get("review_state") == "approved"
                    and data.get("review_state") == "approved"
                ):
                    # A semantic edit always invalidates the prior approval;
                    # re-approval is a separate save with unchanged content.
                    data["review_state"] = "unreviewed"
                    data["reviewer"] = None
            return data
        if kind == "finding_review":
            return validate_finding_review_payload(payload)
        if kind == "error_event":
            return validate_error_event_payload(payload, duration_s=duration_s)
        return validate_report_payload(payload, kind)

    # -- audio ------------------------------------------------------------
    def put_audio(self, episode_key: str, content: bytes, content_type: str) -> dict:
        """Store an allowed, bounded audio asset before a label refers to its ID."""
        self._adapter_for(episode_key)
        if not isinstance(content, (bytes, bytearray)):
            domain_error("invalid_record", "audio content must be bytes")
        if not content:
            domain_error("invalid_record", "audio content must not be empty")
        if len(content) > MAX_AUDIO_BYTES:
            domain_error(
                "payload_too_large",
                "audio upload exceeds the 25 MiB limit",
                {"byte_length": len(content), "limit": MAX_AUDIO_BYTES},
            )
        base, full = normalize_media_type(content_type)
        if base not in AUDIO_BASE_TYPES:
            domain_error(
                "unsupported_media",
                "unsupported audio content type",
                {"content_type": content_type, "allowed": list(AUDIO_BASE_TYPES)},
            )
        media_id = stable_id(
            "audio",
            episode_key,
            base,
            hashlib.sha256(bytes(content)).hexdigest()[:32],
        )
        descriptor = self.store.write_asset(media_id, bytes(content), full)
        return {
            "media_id": descriptor["media_id"],
            "content_type": descriptor["content_type"],
            "byte_length": descriptor["byte_length"],
        }

    # -- media ------------------------------------------------------------
    def resolve_media(self, media_id: str) -> dict:
        """Resolve a registered ID to an internal path, never a client-supplied path.

        The HTTP layer uses this path to serve bytes. Callers should not expose
        the descriptor's filesystem path as browser-visible application data.
        """
        require_urlsafe_id(media_id, "media_id", code="unsafe_path")
        asset = self.store.asset_descriptor(media_id)
        if asset is not None:
            if asset["availability"] != "available":
                domain_error(
                    "unavailable",
                    "workspace asset is registered but its file is missing",
                    {"media_id": media_id},
                )
            return {
                "path": asset["path"],
                "content_type": asset["content_type"],
                "availability": "available",
            }
        for adapter in self.adapters:
            descriptor = adapter.media_descriptor(media_id)
            if descriptor is None:
                continue
            if not descriptor.get("exists", False):
                domain_error(
                    "unavailable",
                    "source media is declared but not present",
                    {"media_id": media_id},
                )
            return {
                "path": str(descriptor["path"]),
                "content_type": descriptor["content_type"],
                "availability": "available",
            }
        domain_error("not_found", "unknown media_id", {"media_id": media_id})

    def _asset_availability(self, media_id: str) -> str:
        """Non-raising availability probe for export manifests."""
        try:
            require_urlsafe_id(media_id, "media_id")
        except ValueError:
            return "unknown"
        availability = self.store.asset_availability(media_id)
        if availability != "unknown":
            return availability
        for adapter in self.adapters:
            descriptor = adapter.media_descriptor(media_id)
            if descriptor is not None:
                return "available" if descriptor.get("exists", False) else "missing"
        return "unknown"

    # -- export -----------------------------------------------------------
    def preview_export(self, episode_key: str, purpose: str) -> dict:
        """Explain selection and eligibility without writing an export asset."""
        from . import exports

        return exports.build_export(self, episode_key, purpose, write=False)

    def export_episode(self, episode_key: str, purpose: str) -> dict:
        """Write a manifest containing the selected exact record revisions."""
        from . import exports

        return exports.build_export(self, episode_key, purpose, write=True)

    def reopen_export(self, export_id: str) -> dict:
        """Read archived records from an export, even after active records change."""
        from . import exports

        return exports.reopen_export(self, export_id)

    # -- internal composition helper -------------------------------------
    def describe_sources(self) -> list[dict]:
        """Startup-safe source summary without local filesystem paths."""
        described = []
        for adapter in self.adapters:
            registration = adapter.registration
            described.append(
                {
                    "source_id": registration["source_id"],
                    "kind": registration["kind"],
                    "revision": registration["revision"],
                    "population": registration["population"],
                    "permissions": registration["permissions"],
                    "episode_count": len(adapter.summaries()),
                }
            )
        return described


__all__ = ["PipelineService", "AUDIO_BASE_TYPES", "EXPORT_PURPOSES", "MAX_AUDIO_BYTES"]
