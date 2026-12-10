"""Export selection, preview, manifests, and explicit rebind support.

An export is a *manifest*, never a fabricated native training dataset.  The
same selection code produces previews (which write nothing) and durable
exports (which register a JSON manifest as a workspace asset).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from .records import (
    domain_error,
    ensure_json_finite,
    stable_id,
)

EXPORT_SCHEMA_VERSION = "rebot.export/1"
MANIFEST_SCHEMA_VERSION = "rebot.export-manifest/1"

ANNOTATION_PURPOSES = ("annotation_only", "failure_analysis")
EVIDENCE_KINDS = ("validation_report", "harness_run")
FAILURE_EVIDENCE_KINDS = ("error_event", "finding_review") + EVIDENCE_KINDS


def _reason(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def _ref(record: dict) -> dict:
    return {
        "kind": record["kind"],
        "record_id": record["record_id"],
        "revision": record["revision"],
    }


def _annotation_review_reasons(payload: dict) -> list[dict]:
    state = payload.get("review_state")
    if state == "approved":
        return []
    if state == "rejected":
        return [
            _reason(
                "annotation_rejected",
                "This annotation revision was rejected by review.",
            )
        ]
    return [
        _reason(
            "annotation_unreviewed",
            "Only approved annotation revisions are exported.",
        )
    ]


def select_records(records: list[dict], purpose: str) -> tuple[list[dict], list[dict]]:
    """Return included revision references and exclusions with reason codes.

    Approved annotations and immutable run/report evidence are distinct from
    expert action targets. Failure analysis also retains human error/review
    records; robot-action conversion remains blocked.
    """
    included: list[dict] = []
    excluded: list[dict] = []
    for record in records:
        kind = record["kind"]
        payload = record.get("payload") or {}
        if purpose == "robot_action_candidate":
            excluded.append(
                {
                    **_ref(record),
                    "reasons": [
                        _reason(
                            "native_conversion_deferred",
                            "robot_action_candidate returns an eligibility report only; "
                            "no native dataset is produced in the first release.",
                        )
                    ],
                }
            )
            continue
        if kind == "annotation":
            reasons = _annotation_review_reasons(payload)
            if reasons:
                excluded.append({**_ref(record), "reasons": reasons})
            else:
                included.append(_ref(record))
            continue
        if kind in EVIDENCE_KINDS:
            # Immutable validation reports and mock runs are linked evidence,
            # never expert targets.
            included.append(_ref(record))
            continue
        if purpose == "failure_analysis" and kind in FAILURE_EVIDENCE_KINDS:
            included.append(_ref(record))
            continue
        excluded.append(
            {
                **_ref(record),
                "reasons": [
                    _reason(
                        "excluded_kind",
                        f"{kind} records are not part of a {purpose} export.",
                    )
                ],
            }
        )
    return included, excluded


def _limitations(bundle: dict, purpose: str) -> list[dict]:
    capabilities = bundle.get("capabilities") or {}
    limitations = [
        _reason(
            "manifest_only",
            "This export is a manifest of selected revisions and references, "
            "not a native training dataset or copied footage.",
        )
    ]
    if capabilities.get("clock_alignment") == "unverified":
        limitations.append(
            _reason(
                "clock_alignment_unverified",
                "Stream clocks are not aligned to a verified shared source clock.",
            )
        )
    for key in ("calibration", "video", "state", "action", "leader", "gripper", "audio"):
        if capabilities.get(key) == "missing":
            limitations.append(
                _reason(
                    f"{key}_missing",
                    f"The source declares no {key} capability.",
                )
            )
    if bundle.get("duration_s") is None:
        limitations.append(
            _reason(
                "duration_unknown",
                "Episode duration is unknown; timed approvals remain blocked.",
            )
        )
    if purpose == "robot_action_candidate":
        limitations.append(
            _reason(
                "robot_action_candidate_not_implemented",
                "Model-ready conversion and robot execution are out of first-release scope.",
            )
        )
    return limitations


def _eligibility(purpose: str, included: list[dict], excluded: list[dict]) -> dict:
    reasons: list[dict] = []
    if purpose == "robot_action_candidate":
        return {
            "status": "blocked",
            "purpose": purpose,
            "reasons": [
                _reason(
                    "native_conversion_deferred",
                    "Native training conversion is deferred; no robot-action dataset is produced.",
                ),
                _reason(
                    "robot_execution_out_of_scope",
                    "This harness never emits executable robot actions.",
                ),
            ],
            "robot_action_candidate": False,
        }
    annotation_count = sum(1 for ref in included if ref["kind"] == "annotation")
    if purpose == "annotation_only":
        if annotation_count:
            reasons.append(
                _reason(
                    "approved_annotations_selected",
                    f"{annotation_count} approved annotation revision(s) selected.",
                )
            )
            status = "eligible"
        else:
            reasons.append(
                _reason(
                    "no_approved_annotations",
                    "No approved annotation revisions are available for export.",
                )
            )
            status = "undecided"
    else:
        if included:
            reasons.append(
                _reason(
                    "reviewed_evidence_selected",
                    f"{len(included)} reviewed evidence record(s) selected.",
                )
            )
            status = "eligible"
        else:
            reasons.append(
                _reason(
                    "no_reviewed_evidence",
                    "No reviewed annotations or error evidence are available.",
                )
            )
            status = "undecided"
    if excluded:
        reasons.append(
            _reason(
                "records_excluded",
                f"{len(excluded)} record revision(s) were excluded with reasons.",
            )
        )
    return {
        "status": status,
        "purpose": purpose,
        "reasons": reasons,
        "robot_action_candidate": False,
    }


def _asset_refs(service, bundle: dict, included: list[dict], records: list[dict]) -> list[dict]:
    by_id: dict[str, dict] = {}
    for camera in bundle.get("cameras") or []:
        media_id = camera.get("media_id")
        if not isinstance(media_id, str):
            continue
        by_id.setdefault(
            media_id,
            {
                "media_id": media_id,
                "role": "source_video",
                "availability": camera.get("availability", "unknown"),
            },
        )
    annotations = {
        (record["kind"], record["record_id"], record["revision"]): record
        for record in records
    }
    for ref in included:
        if ref["kind"] != "annotation":
            continue
        record = annotations.get(
            (ref["kind"], ref["record_id"], ref["revision"])
        )
        if record is None:
            continue
        audio_ref = (record.get("payload") or {}).get("audio_ref")
        if not isinstance(audio_ref, str):
            continue
        by_id.setdefault(
            audio_ref,
            {
                "media_id": audio_ref,
                "role": "annotation_audio",
                "availability": service._asset_availability(audio_ref),
            },
        )
    return [by_id[key] for key in sorted(by_id)]


def build_export(service, episode_key: str, purpose: str, *, write: bool) -> dict:
    """Build one selection for both the read-only preview and durable export.

    A saved manifest embeds selected record revisions so reopening cannot drift
    to later edits. Media remains referenced by ID rather than copied footage.
    """
    if purpose not in ANNOTATION_PURPOSES and purpose != "robot_action_candidate":
        domain_error(
            "unsupported_export",
            "unsupported export purpose",
            {
                "purpose": purpose,
                "allowed": list(ANNOTATION_PURPOSES) + ["robot_action_candidate"],
            },
        )
    bundle = service.get_episode(episode_key)
    records = service.get_records(episode_key)
    included, excluded = select_records(records, purpose)

    source_ref = copy.deepcopy(bundle.get("source") or {})
    simulation = bundle.get("simulation")
    simulation_ref = copy.deepcopy(simulation) if isinstance(simulation, dict) else None
    asset_refs = _asset_refs(service, bundle, included, records)
    limitations = _limitations(bundle, purpose)
    eligibility = _eligibility(purpose, included, excluded)

    export_id = None
    manifest_media_id = None
    manifest_path = None
    if write:
        export_id = stable_id(
            "export",
            episode_key,
            purpose,
            source_ref.get("revision"),
            json.dumps(included, sort_keys=True),
            json.dumps(excluded, sort_keys=True),
        )
        manifest_media_id = stable_id("manifest", export_id)
        asset_refs_with_manifest = asset_refs + [
            {
                "media_id": manifest_media_id,
                "role": "manifest",
                "availability": "available",
            }
        ]
        records_by_ref = {
            (record["kind"], record["record_id"], record["revision"]): record
            for record in records
        }
        archived_records = []
        for ref in included:
            archived = records_by_ref.get(
                (ref["kind"], ref["record_id"], ref["revision"])
            )
            if archived is None:
                archived = service.store.read_revision(
                    episode_key, ref["kind"], ref["record_id"], ref["revision"]
                )
            archived_records.append(copy.deepcopy(archived))
        manifest = {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "export_id": export_id,
            "purpose": purpose,
            "episode_key": episode_key,
            "included_records": included,
            "excluded_records": excluded,
            "archived_records": archived_records,
            "source_ref": source_ref,
            "simulation_ref": simulation_ref,
            "asset_refs": asset_refs_with_manifest,
            "limitations": limitations,
            "eligibility": eligibility,
        }
        ensure_json_finite(manifest, "export.manifest")
        encoded = (
            json.dumps(manifest, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
        ).encode("utf-8")
        descriptor = service.store.write_asset(
            manifest_media_id, encoded, "application/json"
        )
        manifest_path = descriptor["path"]
        asset_refs = asset_refs_with_manifest

    result = {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "export_id": export_id,
        "purpose": purpose,
        "episode_key": episode_key,
        "included_records": included,
        "excluded_records": excluded,
        "source_ref": source_ref,
        "simulation_ref": simulation_ref,
        "asset_refs": asset_refs,
        "limitations": limitations,
        "eligibility": eligibility,
        "manifest_media_id": manifest_media_id,
        "manifest_path": manifest_path,
    }
    ensure_json_finite(result, "export.result")
    return result


def reopen_export(service, export_id: str) -> dict:
    """Reopen a registered export by ID, never by a browser-supplied path."""
    from .records import is_urlsafe_id

    if not is_urlsafe_id(export_id):
        domain_error("invalid_record", "export_id must be a URL-safe identifier")
    manifest = None
    for descriptor in service.store.asset_descriptors():
        content_type = str(descriptor.get("content_type") or "")
        if content_type.split(";", 1)[0].strip().lower() != "application/json":
            continue
        try:
            document = json.loads(Path(descriptor["path"]).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if (
            isinstance(document, dict)
            and document.get("schema_version") == MANIFEST_SCHEMA_VERSION
            and document.get("export_id") == export_id
        ):
            manifest = document
            break
    if manifest is None:
        domain_error("not_found", "unknown export_id", {"export_id": export_id})
    records = manifest.get("archived_records")
    if not isinstance(records, list):
        domain_error(
            "invalid_record",
            "export manifest does not contain archived record revisions",
            {"export_id": export_id},
        )
    assets = []
    for ref in manifest.get("asset_refs") or []:
        if not isinstance(ref, dict):
            continue
        media_id = ref.get("media_id")
        availability = (
            service._asset_availability(media_id)
            if isinstance(media_id, str)
            else "unknown"
        )
        assets.append(
            {
                "media_id": media_id,
                "role": ref.get("role"),
                "availability": availability,
            }
        )
    return {
        "manifest": copy.deepcopy(manifest),
        "records": copy.deepcopy(records),
        "assets": assets,
    }


def load_manifest(service, manifest_media_id: str) -> dict:
    require = service.store.asset_descriptor(manifest_media_id)
    if require is None:
        domain_error(
            "not_found",
            "unknown export manifest media_id",
            {"media_id": manifest_media_id},
        )
    if require["availability"] != "available":
        domain_error(
            "unavailable",
            "export manifest is registered but missing",
            {"media_id": manifest_media_id},
        )
    try:
        manifest = json.loads(Path(require["path"]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        domain_error(
            "invalid_record",
            "export manifest could not be read",
            {"media_id": manifest_media_id, "error": str(exc)},
        )
    if not isinstance(manifest, dict):
        domain_error("invalid_record", "export manifest must be an object")
    return manifest


def rebind_manifest(service, manifest: dict) -> dict:
    """Explicitly rebind an export manifest to the currently registered source.

    A different source revision must never silently bind to an old export: the
    episode key derived from the old source/revision is not found, and even a
    reused key with a different revision is rejected.
    """
    episode_key = manifest.get("episode_key")
    if not isinstance(episode_key, str) or not episode_key:
        domain_error("invalid_record", "export manifest has no episode_key")
    source_ref = manifest.get("source_ref") or {}
    if not isinstance(source_ref, dict):
        domain_error("invalid_record", "export manifest source_ref must be an object")
    bundle = service.get_episode(episode_key)
    current = bundle.get("source") or {}
    expected = (source_ref.get("source_id"), source_ref.get("revision"))
    actual = (current.get("source_id"), current.get("revision"))
    if expected != actual:
        domain_error(
            "not_found",
            "export source revision is not registered in this workspace",
            {
                "manifest_source": {
                    "source_id": source_ref.get("source_id"),
                    "revision": source_ref.get("revision"),
                },
                "registered_source": {
                    "source_id": current.get("source_id"),
                    "revision": current.get("revision"),
                },
            },
        )
    return {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "export_id": manifest.get("export_id"),
        "episode_key": episode_key,
        "purpose": manifest.get("purpose"),
        "source_ref": copy.deepcopy(current),
        "rebound": True,
    }
