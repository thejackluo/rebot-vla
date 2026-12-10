"""Frozen record/constant definitions for the rebot.parallel/1 boundary.

These helpers validate the *safe envelope* only.  Scientific validity of
sample shapes/values belongs to Milestone 3; malformed evidence is preserved
here with an explicit quality event instead of being repaired.
"""

from __future__ import annotations

import copy
import math
import re

SCHEMA_VERSION = "rebot.parallel/1"

SOURCE_KINDS = ("lerobot", "collector_csv", "simulation_export", "video_only", "fixture")
POPULATIONS = ("physical", "simulation", "synthetic_fixture", "mixed", "unknown")
PERMISSIONS = ("unverified", "permitted", "restricted")
OUTCOMES = ("success", "failure", "unknown")

STREAM_SEMANTICS = (
    "measured_position",
    "commanded_position",
    "relative_leader_position",
    "unknown",
)

ANNOTATION_KINDS = ("instruction", "action_segment", "narration", "note")
MEANINGS = ("intended", "observed", None)
REVIEW_STATES = ("unreviewed", "approved", "rejected")
CAPTURE_CONTEXTS = ("post_hoc", "during_collection")

RECORD_KINDS = (
    "annotation",
    "finding_review",
    "error_event",
    "validation_report",
    "harness_run",
)
IMMUTABLE_RECORD_KINDS = ("validation_report", "harness_run")

EXPORT_PURPOSES = ("annotation_only", "failure_analysis", "robot_action_candidate")

# Fields whose change invalidates an approval.  instruction_revision is
# deliberately excluded: the pipeline owns that counter and increments it as a
# consequence of a wording edit.
ANNOTATION_CONTENT_FIELDS = (
    "annotation_kind",
    "interval",
    "text",
    "phase",
    "meaning",
    "outcome",
    "task_id",
    "instruction_id",
    "audio_ref",
    "capture_context",
)

_ID_RE = re.compile(r"^[A-Za-z0-9._~-]+$")
_MAX_ID_LENGTH = 200

_QUALITY_FIELDS = ("stream", "sample_id", "field", "kind", "raw_value")


def domain_error(code: str, message: str, details: dict | None = None):
    """Raise the frozen ValueError shape used across the parallel boundary."""
    raise ValueError(
        {
            "code": code,
            "message": message,
            "details": details if details is not None else {},
        }
    )


def is_urlsafe_id(value) -> bool:
    """Check bounded opaque IDs; reject empty IDs and path-like dot segments."""
    return (
        isinstance(value, str)
        and 0 < len(value) <= _MAX_ID_LENGTH
        and value not in (".", "..")
        and _ID_RE.match(value) is not None
    )


def require_urlsafe_id(value, field: str, code: str = "invalid_record") -> str:
    """Return a valid ID or raise a field-specific structured domain error."""
    if not is_urlsafe_id(value):
        domain_error(code, f"{field} must be a URL-safe identifier", {field: value})
    return value


def stable_id(prefix: str, *parts: object) -> str:
    """Stable URL-safe identifier derived from source ID/revision/identity."""
    import hashlib

    payload = "\x00".join("" if p is None else str(p) for p in parts).encode("utf-8")
    return f"{prefix}-{hashlib.sha256(payload).hexdigest()[:24]}"


def episode_key_for(source_id: str, revision: str, identity: object) -> str:
    """Bind episode identity to both source identity and immutable revision."""
    return stable_id("ep", source_id, revision, identity)


def media_id_for(source_id: str, revision: str, identity: object) -> str:
    """Create a source-bound media ID without revealing its filesystem path."""
    return stable_id("media", source_id, revision, identity)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def finite_number(value) -> bool:
    return _is_number(value) and math.isfinite(float(value))


def ensure_json_finite(value, path: str = "payload"):
    """Reject non-JSON / non-finite values before they are serialized."""
    if value is None or isinstance(value, (str, bool)):
        return
    if _is_number(value):
        if not math.isfinite(float(value)):
            domain_error(
                "invalid_record",
                f"{path} contains a non-finite number",
                {"path": path, "value": repr(value)},
            )
        return
    if isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            ensure_json_finite(item, f"{path}[{i}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                domain_error(
                    "invalid_record",
                    f"{path} contains a non-string key",
                    {"path": path, "key": repr(key)},
                )
            ensure_json_finite(item, f"{path}.{key}")
        return
    domain_error(
        "invalid_record",
        f"{path} contains a value that is not JSON-compatible",
        {"path": path, "type": type(value).__name__},
    )


def normalize_media_type(content_type: str) -> tuple[str, str]:
    """Return (base mime type, preserved full content type)."""
    if not isinstance(content_type, str) or not content_type.strip():
        domain_error("unsupported_media", "audio content_type is required")
    full = content_type.strip()
    if any(ch in full for ch in "\r\n"):
        domain_error("unsupported_media", "audio content_type contains illegal characters")
    base = full.split(";", 1)[0].strip().lower()
    return base, full


def validate_quality_events(events):
    """Require diagnostic events to name the source stream, sample, and raw token."""
    if not isinstance(events, list):
        domain_error("invalid_record", "quality_events must be a list", {"field": "quality_events"})
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            domain_error(
                "invalid_record",
                "each quality event must be an object",
                {"index": index},
            )
        for field in _QUALITY_FIELDS:
            if field not in event:
                domain_error(
                    "invalid_record",
                    "quality event is missing a required field",
                    {"index": index, "field": field},
                )
        for field in ("stream", "sample_id", "field", "kind", "raw_value"):
            if not isinstance(event[field], str):
                domain_error(
                    "invalid_record",
                    "quality event fields must be strings",
                    {"index": index, "field": field},
                )


def validate_interval(interval, duration_s, *, field: str = "interval"):
    """Normalize an optional interval and enforce ordered, episode-bounded time."""
    if interval is None:
        return None
    if not isinstance(interval, dict):
        domain_error("invalid_record", f"{field} must be an object or null", {"field": field})
    for key in ("start_s", "end_s"):
        if key not in interval or not finite_number(interval[key]):
            domain_error(
                "invalid_record",
                f"{field}.{key} must be a finite number",
                {"field": f"{field}.{key}", "value": interval.get(key)},
            )
    start = float(interval["start_s"])
    end = float(interval["end_s"])
    if start < 0:
        domain_error("invalid_record", f"{field}.start_s must be >= 0", {"field": field})
    if not start < end:
        domain_error(
            "invalid_record",
            f"{field} must satisfy start_s < end_s",
            {"field": field, "start_s": start, "end_s": end},
        )
    if duration_s is not None and end > float(duration_s) + 1e-9:
        domain_error(
            "invalid_record",
            f"{field}.end_s exceeds the episode duration",
            {"field": field, "end_s": end, "duration_s": duration_s},
        )
    return {"start_s": start, "end_s": end}


def validate_annotation_payload(payload, *, duration_s, previous_payload=None):
    """Validate an annotation payload and report whether content changed.

    Returns ``(normalized_payload, content_changed)``.  Review invalidation and
    the instruction_revision increment are applied by the service; this helper
    only enforces the frozen annotation shape.
    """
    if not isinstance(payload, dict):
        domain_error("invalid_record", "annotation payload must be an object")
    data = copy.deepcopy(payload)
    required = (
        "annotation_kind",
        "interval",
        "text",
        "phase",
        "meaning",
        "outcome",
        "task_id",
        "instruction_id",
        "instruction_revision",
        "audio_ref",
        "capture_context",
        "review_state",
        "author",
        "reviewer",
        "plan_step_ref",
    )
    missing = [key for key in required if key not in data]
    if missing:
        domain_error(
            "invalid_record",
            "annotation payload is missing required fields",
            {"missing": missing},
        )

    if data["annotation_kind"] not in ANNOTATION_KINDS:
        domain_error(
            "invalid_record",
            "unsupported annotation_kind",
            {"annotation_kind": data["annotation_kind"], "allowed": list(ANNOTATION_KINDS)},
        )
    if not isinstance(data["text"], str):
        domain_error("invalid_record", "annotation text must be a string")
    if data["phase"] is not None and not isinstance(data["phase"], str):
        domain_error("invalid_record", "annotation phase must be a string or null")
    if data["meaning"] not in MEANINGS:
        domain_error(
            "invalid_record",
            "unsupported annotation meaning",
            {"meaning": data["meaning"], "allowed": ["intended", "observed", None]},
        )
    if data["outcome"] not in OUTCOMES:
        domain_error(
            "invalid_record",
            "unsupported annotation outcome",
            {"outcome": data["outcome"], "allowed": list(OUTCOMES)},
        )
    if data["capture_context"] not in CAPTURE_CONTEXTS:
        domain_error(
            "invalid_record",
            "unsupported capture_context",
            {"capture_context": data["capture_context"], "allowed": list(CAPTURE_CONTEXTS)},
        )
    if data["review_state"] not in REVIEW_STATES:
        domain_error(
            "invalid_record",
            "unsupported review_state",
            {"review_state": data["review_state"], "allowed": list(REVIEW_STATES)},
        )
    if not isinstance(data["author"], str) or not data["author"].strip():
        domain_error("invalid_record", "annotation author must be a nonempty string")
    if data["reviewer"] is not None and not isinstance(data["reviewer"], str):
        domain_error("invalid_record", "annotation reviewer must be a string or null")
    if data["review_state"] == "approved":
        if not isinstance(data["reviewer"], str) or not data["reviewer"].strip():
            domain_error(
                "invalid_record",
                "an approved annotation requires a nonempty reviewer",
                {"review_state": "approved"},
            )

    for key in ("task_id", "instruction_id"):
        if data[key] is not None and not isinstance(data[key], str):
            domain_error("invalid_record", f"annotation {key} must be a string or null")
    if data["instruction_revision"] is not None and (
        not isinstance(data["instruction_revision"], int)
        or isinstance(data["instruction_revision"], bool)
        or data["instruction_revision"] < 1
    ):
        domain_error(
            "invalid_record",
            "instruction_revision must be a positive integer or null",
            {"instruction_revision": data["instruction_revision"]},
        )

    data["interval"] = validate_interval(data["interval"], duration_s)

    if data["audio_ref"] is not None:
        require_urlsafe_id(data["audio_ref"], "audio_ref")
    if data["review_state"] == "approved" and data["interval"] is not None and duration_s is None:
        domain_error(
            "invalid_record",
            "a timed annotation cannot be approved while episode duration is unknown",
            {"duration_s": None},
        )
    if data["plan_step_ref"] is not None and not isinstance(data["plan_step_ref"], dict):
        domain_error("invalid_record", "plan_step_ref must be an object or null")

    ensure_json_finite(data, "annotation.payload")

    changed = False
    if previous_payload is not None:
        changed = any(
            previous_payload.get(field) != data.get(field)
            for field in ANNOTATION_CONTENT_FIELDS
        )
    return data, changed


def validate_finding_review_payload(payload):
    if not isinstance(payload, dict):
        domain_error("invalid_record", "finding review payload must be an object")
    data = copy.deepcopy(payload)
    if data.get("decision") not in ("accepted", "needs_review", "rejected"):
        domain_error(
            "invalid_record",
            "unsupported finding review decision",
            {"decision": data.get("decision")},
        )
    if not isinstance(data.get("author"), str) or not data["author"].strip():
        domain_error("invalid_record", "finding review author must be a nonempty string")
    if data.get("note") is not None and not isinstance(data["note"], str):
        domain_error("invalid_record", "finding review note must be a string or null")
    if not any(key in data for key in ("finding_ref", "report_ref", "run_ref")):
        domain_error(
            "invalid_record",
            "finding review payload requires finding_ref, report_ref, or run_ref",
        )
    ensure_json_finite(data, "finding_review.payload")
    return data


def validate_error_event_payload(payload, *, duration_s):
    if not isinstance(payload, dict):
        domain_error("invalid_record", "error event payload must be an object")
    data = copy.deepcopy(payload)
    if data.get("category") not in (
        "recording",
        "task",
        "interface",
        "environment",
        "annotation",
    ):
        domain_error(
            "invalid_record",
            "unsupported error category",
            {"category": data.get("category")},
        )
    if data.get("confirmation") not in (
        "proposed",
        "confirmed",
        "rejected",
        "inconclusive",
    ):
        domain_error(
            "invalid_record",
            "unsupported error confirmation state",
            {"confirmation": data.get("confirmation")},
        )
    if not isinstance(data.get("author"), str) or not data["author"].strip():
        domain_error("invalid_record", "error event author must be a nonempty string")
    if not isinstance(data.get("description"), str):
        domain_error("invalid_record", "error event description must be a string")

    interval = data.get("interval")
    point = data.get("point_s", data.get("time_s"))
    if interval is not None and point is not None:
        domain_error("invalid_record", "error event cannot have both interval and point")
    if interval is not None:
        data["interval"] = validate_interval(interval, duration_s, field="interval")
    if point is not None:
        if not finite_number(point) or float(point) < 0:
            domain_error("invalid_record", "error event point must be a finite number >= 0")
        if duration_s is not None and float(point) > float(duration_s) + 1e-9:
            domain_error(
                "invalid_record",
                "error event point exceeds the episode duration",
                {"point_s": point, "duration_s": duration_s},
            )
    ensure_json_finite(data, "error_event.payload")
    return data


def validate_report_payload(payload, label: str):
    """Copy a finite-JSON evidence object; service-specific checks live in the API."""
    if not isinstance(payload, dict):
        domain_error("invalid_record", f"{label} payload must be an object")
    data = copy.deepcopy(payload)
    ensure_json_finite(data, f"{label}.payload")
    return data


def make_record(kind, record_id, revision, episode_key, payload):
    """Wrap a payload in the shared saved-record envelope without persisting it."""
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": kind,
        "record_id": record_id,
        "revision": revision,
        "episode_key": episode_key,
        "payload": payload,
    }


def validate_record_envelope(record):
    """Check stored-record identity/version fields without interpreting its payload."""
    if not isinstance(record, dict):
        domain_error("invalid_record", "workspace record must be an object")
    for key in ("schema_version", "kind", "record_id", "revision", "episode_key", "payload"):
        if key not in record:
            domain_error("invalid_record", "workspace record is missing a field", {"field": key})
    if record["schema_version"] != SCHEMA_VERSION:
        domain_error(
            "unsupported_version",
            "unsupported workspace record schema_version",
            {"schema_version": record["schema_version"]},
        )
    if record["kind"] not in RECORD_KINDS:
        domain_error("invalid_record", "unsupported record kind", {"kind": record["kind"]})
    require_urlsafe_id(record["record_id"], "record_id")
    if (
        not isinstance(record["revision"], int)
        or isinstance(record["revision"], bool)
        or record["revision"] < 1
    ):
        domain_error("invalid_record", "record revision must be a positive integer")
    require_urlsafe_id(record["episode_key"], "episode_key")
    if not isinstance(record["payload"], dict):
        domain_error("invalid_record", "record payload must be an object")
    return record


def _validate_stream(name, stream, quality_events):
    if not isinstance(stream, dict):
        domain_error("invalid_record", f"stream {name} must be an object")
    for key in ("names", "units", "semantics", "clock_id", "population", "samples"):
        if key not in stream:
            domain_error(
                "invalid_record",
                f"stream {name} is missing a field",
                {"stream": name, "field": key},
            )
    names = stream["names"]
    units = stream["units"]
    if not isinstance(names, list) or not all(isinstance(v, str) for v in names):
        domain_error("invalid_record", f"stream {name} names must be strings")
    if not isinstance(units, list) or len(units) != len(names):
        domain_error(
            "invalid_record",
            f"stream {name} units must align with names",
            {"names": len(names), "units": len(units) if isinstance(units, list) else None},
        )
    if stream["semantics"] not in STREAM_SEMANTICS:
        domain_error("invalid_record", f"stream {name} has unsupported semantics")
    if stream["population"] not in POPULATIONS:
        domain_error("invalid_record", f"stream {name} has unsupported population")
    if "nominal_rate_hz" in stream:
        rate = stream["nominal_rate_hz"]
        if rate is not None and (not finite_number(rate) or float(rate) <= 0):
            domain_error(
                "invalid_record",
                f"stream {name} nominal_rate_hz must be a positive finite number or null",
                {"stream": name, "nominal_rate_hz": rate},
            )
    if not isinstance(stream["samples"], list):
        domain_error("invalid_record", f"stream {name} samples must be a list")
    for sample in stream["samples"]:
        if not isinstance(sample, dict):
            domain_error("invalid_record", f"stream {name} contains a non-object sample")
        for key in ("sample_id", "frame_index", "t_s", "values", "source_ref"):
            if key not in sample:
                domain_error(
                    "invalid_record",
                    f"stream {name} sample is missing a field",
                    {"stream": name, "field": key},
                )
        if not isinstance(sample["sample_id"], str):
            domain_error("invalid_record", f"stream {name} sample_id must be a string")
        if sample["frame_index"] is not None and (
            not isinstance(sample["frame_index"], int)
            or isinstance(sample["frame_index"], bool)
        ):
            domain_error("invalid_record", f"stream {name} frame_index must be integer or null")
        if sample["t_s"] is not None and not finite_number(sample["t_s"]):
            domain_error("invalid_record", f"stream {name} t_s must be finite or null")
        if not isinstance(sample["values"], list):
            domain_error("invalid_record", f"stream {name} values must be a list")
        for item in sample["values"]:
            if item is not None and not finite_number(item):
                domain_error(
                    "invalid_record",
                    f"stream {name} contains a non-finite value without a quality event",
                )
        if not isinstance(sample["source_ref"], dict):
            domain_error("invalid_record", f"stream {name} source_ref must be an object")
        if "file_id" not in sample["source_ref"]:
            domain_error("invalid_record", f"stream {name} source_ref requires file_id")
    validate_quality_events(quality_events)


SIMULATION_KEYS = (
    "simulation_id",
    "revision",
    "execution_kind",
    "engine",
    "model",
    "control",
    "clock",
    "seed",
    "initial_state_ref",
    "outcome_evidence",
)
SIMULATION_EXECUTION_KINDS = ("simulator_run", "fixture_only")
OUTCOME_METHODS = ("predicate", "operator", "unknown")


def validate_simulation_object(simulation):
    """Validate the optional ``simulation`` provenance object (shallow)."""
    if not isinstance(simulation, dict):
        domain_error("invalid_record", "bundle simulation must be an object")
    missing = [key for key in SIMULATION_KEYS if key not in simulation]
    if missing:
        domain_error(
            "invalid_record",
            "bundle simulation is missing fields",
            {"missing": missing},
        )
    if not isinstance(simulation["simulation_id"], str) or not simulation["simulation_id"]:
        domain_error("invalid_record", "simulation_id must be a nonempty string")
    if not isinstance(simulation["revision"], str) or not simulation["revision"]:
        domain_error("invalid_record", "simulation revision must be a nonempty string")
    if simulation["execution_kind"] not in SIMULATION_EXECUTION_KINDS:
        domain_error(
            "invalid_record",
            "unsupported simulation execution_kind",
            {"execution_kind": simulation["execution_kind"]},
        )
    for key in ("engine", "model", "control", "clock"):
        if not isinstance(simulation[key], dict):
            domain_error("invalid_record", f"simulation {key} must be an object")
    clock = simulation["clock"]
    if not isinstance(clock.get("id"), str) or not clock["id"]:
        domain_error("invalid_record", "simulation clock requires a nonempty id")
    if clock.get("unit") != "s":
        domain_error("invalid_record", "simulation clock unit must be 's'")
    if not isinstance(clock.get("reset_per_episode"), bool):
        domain_error("invalid_record", "simulation clock reset_per_episode must be boolean")
    control = simulation["control"]
    for key in ("method", "revision"):
        value = control.get(key)
        if value is not None and (not isinstance(value, str) or not value):
            domain_error("invalid_record", f"simulation control {key} must be a nonempty string or null")
    if control.get("action_semantics") not in STREAM_SEMANTICS:
        domain_error("invalid_record", "simulation control has unsupported action_semantics")
    for key, value in simulation["engine"].items():
        if value is not None and not isinstance(value, str):
            domain_error("invalid_record", "simulation engine values must be strings or null")
    for key, value in simulation["model"].items():
        if key not in ("robot_type", "asset_ref", "sha256"):
            domain_error("invalid_record", "unsupported simulation model field", {"field": key})
        if value is not None and not isinstance(value, str):
            domain_error("invalid_record", "simulation model values must be strings or null")
    seed = simulation["seed"]
    if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
        domain_error("invalid_record", "simulation seed must be an integer or null")
    if simulation["initial_state_ref"] is not None and not isinstance(
        simulation["initial_state_ref"], str
    ):
        domain_error("invalid_record", "simulation initial_state_ref must be a string or null")
    evidence = simulation["outcome_evidence"]
    if not isinstance(evidence, dict):
        domain_error("invalid_record", "simulation outcome_evidence must be an object")
    if evidence.get("status") not in OUTCOMES:
        domain_error("invalid_record", "simulation outcome_evidence has unsupported status")
    if evidence.get("method") not in OUTCOME_METHODS:
        domain_error("invalid_record", "simulation outcome_evidence has unsupported method")
    for key in ("predicate_ref", "evidence_ref"):
        value = evidence.get(key)
        if value is not None and not isinstance(value, str):
            domain_error("invalid_record", f"simulation outcome_evidence {key} must be a string or null")
    return simulation


def validate_episode_bundle(bundle):
    """Validate the frozen EpisodeBundle envelope (not scientific validity)."""
    if not isinstance(bundle, dict):
        domain_error("invalid_record", "episode bundle must be an object")
    required = (
        "schema_version",
        "episode_key",
        "source",
        "episode_index",
        "duration_s",
        "fps",
        "task",
        "outcome",
        "streams",
        "cameras",
        "capabilities",
        "quality_events",
    )
    missing = [key for key in required if key not in bundle]
    if missing:
        domain_error("invalid_record", "episode bundle is missing fields", {"missing": missing})
    if bundle["schema_version"] != SCHEMA_VERSION:
        domain_error(
            "unsupported_version",
            "unsupported episode bundle schema_version",
            {"schema_version": bundle["schema_version"]},
        )
    require_urlsafe_id(bundle["episode_key"], "episode_key")

    source = bundle["source"]
    if not isinstance(source, dict):
        domain_error("invalid_record", "bundle source must be an object")
    for key in ("source_id", "revision", "kind", "population", "permissions", "hashes"):
        if key not in source:
            domain_error("invalid_record", "bundle source is missing a field", {"field": key})
    if not isinstance(source["source_id"], str) or not source["source_id"]:
        domain_error("invalid_record", "source_id must be a nonempty string")
    if not isinstance(source["revision"], str) or not source["revision"]:
        domain_error("invalid_record", "source revision must be a nonempty string")
    if source["kind"] not in SOURCE_KINDS:
        domain_error("invalid_record", "unsupported source kind", {"kind": source["kind"]})
    if source["population"] not in POPULATIONS:
        domain_error("invalid_record", "unsupported source population")
    if source["permissions"] not in PERMISSIONS:
        domain_error("invalid_record", "unsupported source permissions")
    if not isinstance(source["hashes"], dict):
        domain_error("invalid_record", "source hashes must be an object")

    if bundle["episode_index"] is not None and (
        not isinstance(bundle["episode_index"], int)
        or isinstance(bundle["episode_index"], bool)
    ):
        domain_error("invalid_record", "episode_index must be an integer or null")
    for key in ("duration_s", "fps"):
        value = bundle[key]
        if value is not None and (not finite_number(value) or float(value) <= 0):
            domain_error("invalid_record", f"{key} must be a positive finite number or null")
    if bundle["outcome"] not in OUTCOMES:
        domain_error("invalid_record", "unsupported episode outcome")
    if not isinstance(bundle["streams"], dict):
        domain_error("invalid_record", "bundle streams must be an object")
    for name, stream in bundle["streams"].items():
        _validate_stream(name, stream, bundle["quality_events"])
    if "simulation" in bundle and bundle["simulation"] is not None:
        validate_simulation_object(bundle["simulation"])
    if not isinstance(bundle["cameras"], list):
        domain_error("invalid_record", "bundle cameras must be a list")
    for camera in bundle["cameras"]:
        if not isinstance(camera, dict):
            domain_error("invalid_record", "camera descriptors must be objects")
        for key in (
            "camera_id",
            "media_id",
            "segment_start_s",
            "segment_end_s",
            "availability",
            "mapping",
            "width",
            "height",
            "fps",
            "has_audio",
        ):
            if key not in camera:
                domain_error(
                    "invalid_record",
                    "camera descriptor is missing a field",
                    {"field": key},
                )
        require_urlsafe_id(camera["media_id"], "media_id")
        if camera["availability"] not in ("available", "missing", "unknown"):
            domain_error("invalid_record", "unsupported camera availability")
        if camera["mapping"] not in ("verified", "metadata_only", "unknown"):
            domain_error("invalid_record", "unsupported camera mapping")
        for key in ("segment_start_s", "segment_end_s"):
            value = camera[key]
            if value is not None and not finite_number(value):
                domain_error("invalid_record", f"camera {key} must be finite or null")
        if (
            camera["segment_start_s"] is not None
            and camera["segment_end_s"] is not None
            and not float(camera["segment_start_s"]) < float(camera["segment_end_s"])
        ):
            domain_error("invalid_record", "camera segment must satisfy start_s < end_s")
    if not isinstance(bundle["capabilities"], dict):
        domain_error("invalid_record", "bundle capabilities must be an object")
    if not isinstance(bundle["task"], dict):
        domain_error("invalid_record", "bundle task must be an object")
    for key in (
        "task_id",
        "instruction_id",
        "instruction_revision",
        "text",
        "native_task_index",
        "provenance",
    ):
        if key not in bundle["task"]:
            domain_error("invalid_record", "bundle task is missing a field", {"field": key})
    validate_quality_events(bundle["quality_events"])
    return bundle


def quality_event(stream: str, sample_id: str, field: str, kind: str, raw_value: str):
    return {
        "stream": stream,
        "sample_id": sample_id,
        "field": field,
        "kind": kind,
        "raw_value": raw_value,
    }
