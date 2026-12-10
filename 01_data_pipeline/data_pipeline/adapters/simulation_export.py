"""Direct ``rebot.simulation-export/1`` adapter (read-only).

The producer owns the export; this adapter verifies the manifest, keeps all
paths inside the registered root, normalizes episode identities and simulation
provenance, and never claims a physics run for ``fixture_only`` data.
"""

from __future__ import annotations

import copy
import copy
from pathlib import Path

from ..records import (
    STREAM_SEMANTICS,
    domain_error,
    episode_key_for,
    quality_event,
    validate_episode_bundle,
    validate_simulation_object,
)
from .common import (
    content_type_for,
    read_json,
    resolve_root,
    resolve_within,
    sha256_file,
    source_object,
    validate_registration,
)

SIMULATION_SCHEMA_VERSION = "rebot.simulation-export/1"
SIMULATION_PROFILE = "simulation_export_v1"
EXECUTION_POPULATIONS = {
    "simulator_run": "simulation",
    "fixture_only": "synthetic_fixture",
}
OUTCOME_METHODS = ("predicate", "operator", "unknown")


def _require_string(value, field, *, allow_null=False):
    if value is None and allow_null:
        return None
    if not isinstance(value, str) or not value:
        domain_error(
            "invalid_record",
            f"{field} must be a nonempty string" + (" or null" if allow_null else ""),
            {"field": field, "value": value},
        )
    return value


def _validate_manifest(manifest):
    if not isinstance(manifest, dict):
        domain_error("invalid_record", "simulation.json must be an object")
    if manifest.get("schema_version") != SIMULATION_SCHEMA_VERSION:
        domain_error(
            "unsupported_version",
            "unsupported simulation export schema_version",
            {"schema_version": manifest.get("schema_version")},
        )
    for key in (
        "simulation_id",
        "revision",
        "execution_kind",
        "engine",
        "model",
        "control",
        "clock",
        "episodes",
    ):
        if key not in manifest:
            domain_error(
                "invalid_record",
                "simulation manifest is missing a field",
                {"field": key},
            )
    _require_string(manifest["simulation_id"], "simulation_id")
    _require_string(manifest["revision"], "revision")
    if manifest["execution_kind"] not in EXECUTION_POPULATIONS:
        domain_error(
            "invalid_record",
            "unsupported simulation execution_kind",
            {"execution_kind": manifest["execution_kind"]},
        )

    engine = manifest["engine"]
    if not isinstance(engine, dict):
        domain_error("invalid_record", "simulation manifest engine must be an object")
    for key in ("name", "version"):
        if key not in engine:
            domain_error("invalid_record", "simulation engine is missing a field", {"field": key})
        _require_string(engine[key], f"engine.{key}", allow_null=True)

    model = manifest["model"]
    if not isinstance(model, dict):
        domain_error("invalid_record", "simulation manifest model must be an object")
    for key in ("robot_type", "asset_ref", "sha256"):
        if key not in model:
            domain_error("invalid_record", "simulation model is missing a field", {"field": key})
        _require_string(model[key], f"model.{key}", allow_null=True)

    control = manifest["control"]
    if not isinstance(control, dict):
        domain_error("invalid_record", "simulation manifest control must be an object")
    for key in ("method", "revision", "action_semantics"):
        if key not in control:
            domain_error("invalid_record", "simulation control is missing a field", {"field": key})
    _require_string(control["method"], "control.method", allow_null=True)
    _require_string(control["revision"], "control.revision", allow_null=True)
    if control["action_semantics"] not in STREAM_SEMANTICS:
        domain_error(
            "invalid_record",
            "simulation control action_semantics is unsupported",
            {"action_semantics": control["action_semantics"]},
        )

    clock = manifest["clock"]
    if not isinstance(clock, dict):
        domain_error("invalid_record", "simulation manifest clock must be an object")
    _require_string(clock.get("id"), "clock.id")
    if clock.get("unit") != "s":
        domain_error("invalid_record", "simulation clock unit must be 's'")
    if not isinstance(clock.get("reset_per_episode"), bool):
        domain_error("invalid_record", "simulation clock reset_per_episode must be boolean")

    episodes = manifest["episodes"]
    if not isinstance(episodes, list) or not episodes:
        domain_error("invalid_record", "simulation manifest requires a nonempty episodes list")
    seen_ids = set()
    for index, entry in enumerate(episodes):
        if not isinstance(entry, dict):
            domain_error("invalid_record", "simulation episode entries must be objects")
        for key in (
            "episode_id",
            "bundle_path",
            "media_map_path",
            "seed",
            "initial_state_ref",
            "outcome_evidence",
        ):
            if key not in entry:
                domain_error(
                    "invalid_record",
                    "simulation episode entry is missing a field",
                    {"index": index, "field": key},
                )
        episode_id = _require_string(entry["episode_id"], "episode_id")
        if episode_id in seen_ids:
            domain_error(
                "invalid_record",
                "simulation episode IDs must be unique",
                {"episode_id": episode_id},
            )
        seen_ids.add(episode_id)
        _require_string(entry["bundle_path"], "bundle_path")
        _require_string(entry["media_map_path"], "media_map_path")
        seed = entry["seed"]
        if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
            domain_error(
                "invalid_record",
                "simulation episode seed must be an integer or null",
                {"episode_id": episode_id},
            )
        _require_string(entry["initial_state_ref"], "initial_state_ref", allow_null=True)
        evidence = entry["outcome_evidence"]
        if not isinstance(evidence, dict):
            domain_error("invalid_record", "outcome_evidence must be an object")
        for key in ("status", "method", "predicate_ref", "evidence_ref"):
            if key not in evidence:
                domain_error(
                    "invalid_record",
                    "outcome_evidence is missing a field",
                    {"episode_id": episode_id, "field": key},
                )
        if evidence["status"] not in ("success", "failure", "unknown"):
            domain_error("invalid_record", "outcome_evidence status is unsupported")
        if evidence["method"] not in OUTCOME_METHODS:
            domain_error("invalid_record", "outcome_evidence method is unsupported")
        _require_string(evidence["predicate_ref"], "predicate_ref", allow_null=True)
        _require_string(evidence["evidence_ref"], "evidence_ref", allow_null=True)
    return manifest


class SimulationExportAdapter:
    """Read explicitly indexed simulation bundles and root-relative media maps.

    Manifest provenance controls the physical/simulation/fixture distinction.
    This adapter consumes exports; it does not run a simulator.
    """

    kind = "simulation_export"

    def __init__(self, registration):
        self.registration = validate_registration(registration)
        if registration.get("profile") != SIMULATION_PROFILE:
            domain_error(
                "invalid_record",
                f"simulation_export requires profile '{SIMULATION_PROFILE}'",
                {"profile": registration.get("profile")},
            )
        self.root = resolve_root(self.registration)
        if not self.root.is_dir():
            domain_error(
                "not_found",
                "simulation export root must be a directory",
                {"root": str(self.root)},
            )
        manifest_path = self.root / "simulation.json"
        if not manifest_path.is_file():
            domain_error(
                "not_found",
                "simulation export requires simulation.json",
                {"root": str(self.root)},
            )
        self.manifest = _validate_manifest(
            read_json(manifest_path, what="simulation.json")
        )
        if self.manifest["revision"] != self.registration["revision"]:
            domain_error(
                "invalid_record",
                "simulation manifest revision does not match the registration",
                {
                    "manifest_revision": self.manifest["revision"],
                    "registered_revision": self.registration["revision"],
                },
            )
        expected_population = EXECUTION_POPULATIONS[self.manifest["execution_kind"]]
        if self.registration["population"] != expected_population:
            domain_error(
                "invalid_record",
                "registration population does not match the simulation execution_kind",
                {
                    "execution_kind": self.manifest["execution_kind"],
                    "expected_population": expected_population,
                    "registered_population": self.registration["population"],
                },
            )

        self._hashes: dict[str, str] = {}
        base = {"simulation.json": sha256_file(manifest_path)}
        self._hashes.update(base)
        self._media: dict[str, dict] = {}
        self._bundles: dict[str, dict] = {}
        self._summaries: dict[str, dict] = {}
        for index, entry in enumerate(self.manifest["episodes"]):
            self._load_episode(index, entry, base)

    # -- loading ----------------------------------------------------------
    def _load_episode(self, index: int, entry: dict, base_hashes: dict) -> None:
        bundle_path = resolve_within(self.root, entry["bundle_path"], field="bundle_path")
        map_path = resolve_within(self.root, entry["media_map_path"], field="media_map_path")
        if not bundle_path.is_file():
            domain_error(
                "unavailable",
                "simulation episode bundle is missing",
                {"episode_id": entry["episode_id"], "path": entry["bundle_path"]},
            )
        hashes = dict(base_hashes)
        hashes[entry["bundle_path"].replace("\\", "/")] = sha256_file(bundle_path)
        if map_path.is_file():
            hashes[entry["media_map_path"].replace("\\", "/")] = sha256_file(map_path)
            media_entries = self._read_media_map(map_path)
        else:
            media_entries = []

        media_lookup: dict[str, dict] = {}
        for item in media_entries:
            media_id = item["media_id"]
            relative = item["path"]
            target = resolve_within(self.root, relative, field="media")
            exists = target.is_file()
            if exists:
                hashes[relative.replace("\\", "/")] = sha256_file(target)
            content_type = item.get("content_type") or content_type_for(target)
            descriptor = {
                "path": target,
                "content_type": content_type,
                "exists": exists,
            }
            previous = self._media.get(media_id)
            if previous is not None and str(previous["path"]) != str(target):
                domain_error(
                    "invalid_record",
                    "duplicate simulation media_id points at different assets",
                    {"media_id": media_id},
                )
            self._media[media_id] = descriptor
            media_lookup[media_id] = descriptor

        document = read_json(bundle_path, what=entry["bundle_path"])
        bundle_in = document["episode_bundle"] if isinstance(document, dict) and "episode_bundle" in document else document
        if not isinstance(bundle_in, dict):
            domain_error("invalid_record", "simulation episode bundle must be an object")
        bundle = copy.deepcopy(bundle_in)
        validate_episode_bundle(bundle)

        population = EXECUTION_POPULATIONS[self.manifest["execution_kind"]]
        bundle_source = bundle.get("source") or {}
        if bundle_source.get("kind") != "simulation_export":
            domain_error(
                "invalid_record",
                "simulation bundle source kind must be 'simulation_export'",
                {"episode_id": entry["episode_id"], "kind": bundle_source.get("kind")},
            )
        if bundle_source.get("population") != population:
            domain_error(
                "invalid_record",
                "simulation bundle source population conflicts with the manifest",
                {
                    "episode_id": entry["episode_id"],
                    "bundle_population": bundle_source.get("population"),
                    "expected_population": population,
                },
            )
        if bundle_source.get("revision") != self.registration["revision"]:
            domain_error(
                "invalid_record",
                "simulation bundle source revision conflicts with the registration",
                {
                    "episode_id": entry["episode_id"],
                    "bundle_revision": bundle_source.get("revision"),
                    "registered_revision": self.registration["revision"],
                },
            )
        for stream_name, stream in bundle["streams"].items():
            if stream.get("population") != population:
                domain_error(
                    "invalid_record",
                    "simulation stream population conflicts with the manifest",
                    {
                        "stream": stream_name,
                        "stream_population": stream.get("population"),
                        "expected_population": population,
                    },
                )

        episode_key = episode_key_for(
            self.registration["source_id"],
            self.registration["revision"],
            f"simulation:{entry['episode_id']}",
        )
        if episode_key in self._bundles:
            domain_error(
                "invalid_record",
                "simulation episode identity is ambiguous",
                {"episode_id": entry["episode_id"]},
            )
        bundle["episode_key"] = episode_key
        bundle["source"] = source_object(self.registration, hashes)
        if bundle.get("episode_index") is None:
            bundle["episode_index"] = index

        evidence = entry["outcome_evidence"]
        outcome = "unknown"
        evidence_present = evidence["method"] == "predicate" and (
            evidence["predicate_ref"] is not None or evidence["evidence_ref"] is not None
        ) or evidence["method"] == "operator" and evidence["evidence_ref"] is not None
        if evidence["status"] in ("success", "failure"):
            if evidence_present:
                outcome = evidence["status"]
            else:
                bundle["quality_events"].append(
                    quality_event(
                        "outcome",
                        entry["episode_id"],
                        "outcome_evidence",
                        "missing_value",
                        "computed outcome lacks a named predicate or evidence",
                    )
                )
        prior = bundle.get("outcome")
        if prior in ("success", "failure") and prior != outcome:
            bundle["quality_events"].append(
                quality_event(
                    "outcome",
                    entry["episode_id"],
                    "outcome",
                    "inconsistent_value",
                    f"bundle outcome {prior} conflicts with outcome evidence",
                )
            )
            outcome = "unknown"
        bundle["outcome"] = outcome

        simulation = {
            "simulation_id": self.manifest["simulation_id"],
            "revision": self.manifest["revision"],
            "execution_kind": self.manifest["execution_kind"],
            "engine": copy.deepcopy(self.manifest["engine"]),
            "model": copy.deepcopy(self.manifest["model"]),
            "control": copy.deepcopy(self.manifest["control"]),
            "clock": copy.deepcopy(self.manifest["clock"]),
            "seed": entry["seed"],
            "initial_state_ref": entry["initial_state_ref"],
            "outcome_evidence": copy.deepcopy(evidence),
        }
        validate_simulation_object(simulation)
        bundle["simulation"] = simulation

        cameras = bundle.get("cameras") or []
        for camera in cameras:
            descriptor = media_lookup.get(camera["media_id"])
            if descriptor is None:
                camera["availability"] = "missing"
                bundle["quality_events"].append(
                    quality_event(
                        "media",
                        entry["episode_id"],
                        "media_id",
                        "missing_value",
                        str(camera["media_id"]),
                    )
                )
            else:
                camera["availability"] = "available" if descriptor["exists"] else "missing"
        capabilities = bundle.setdefault("capabilities", {})
        if cameras:
            capabilities["video"] = (
                "available"
                if any(camera["availability"] == "available" for camera in cameras)
                else "missing"
            )
        else:
            capabilities["video"] = "missing"

        self._bundles[episode_key] = bundle
        self._summaries[episode_key] = {
            "episode_key": episode_key,
            "source_id": self.registration["source_id"],
            "task_text": (bundle.get("task") or {}).get("text"),
            "duration_s": bundle.get("duration_s"),
            "outcome": bundle["outcome"],
        }

    def _read_media_map(self, path: Path) -> list[dict]:
        document = read_json(path, what="media-map.json")
        if not isinstance(document, dict):
            domain_error("invalid_record", "simulation media-map.json must be an object")
        if document.get("schema_version") != SIMULATION_SCHEMA_VERSION:
            domain_error(
                "unsupported_version",
                "unsupported simulation media-map schema_version",
                {"schema_version": document.get("schema_version")},
            )
        media = document.get("media")
        if not isinstance(media, list):
            domain_error("invalid_record", "simulation media-map media must be a list")
        seen: dict[str, str] = {}
        cleaned = []
        for index, item in enumerate(media):
            if not isinstance(item, dict):
                domain_error("invalid_record", "simulation media entries must be objects")
            media_id = item.get("media_id")
            relative = item.get("path")
            if not isinstance(media_id, str) or not media_id:
                domain_error("invalid_record", "simulation media requires media_id", {"index": index})
            if not isinstance(relative, str) or not relative:
                domain_error("invalid_record", "simulation media requires a path", {"index": index})
            content_type = item.get("content_type")
            if content_type is not None and not isinstance(content_type, str):
                domain_error("invalid_record", "simulation media content_type must be a string")
            if media_id in seen and seen[media_id].replace("\\", "/") != relative.replace("\\", "/"):
                domain_error(
                    "invalid_record",
                    "duplicate simulation media_id points at different assets",
                    {"media_id": media_id},
                )
            seen[media_id] = relative
            cleaned.append(
                {"media_id": media_id, "path": relative, "content_type": content_type}
            )
        return cleaned

    # -- public -----------------------------------------------------------
    def summaries(self) -> list[dict]:
        return [dict(self._summaries[key]) for key in sorted(self._summaries)]

    def load_bundle(self, episode_key: str) -> dict:
        bundle = self._bundles.get(episode_key)
        if bundle is None:
            domain_error("not_found", "unknown episode_key", {"episode_key": episode_key})
        return copy.deepcopy(bundle)

    def media_descriptor(self, media_id: str):
        return self._media.get(media_id)
