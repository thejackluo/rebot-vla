"""Pure validation core for the frozen ``rebot.parallel/1`` bundle shape.

``validate_episode`` is deliberately pure:

* it never reads the filesystem, a network, a UI module, or a source adapter;
* it never mutates the supplied bundle or configuration;
* it returns only JSON-finite values (non-finite observations are represented
  by ``None`` plus a finding/message);
* repeated calls with the same bundle and config return the same report.

The seven check IDs and finding/reason shapes are frozen by
``docs/milestones/milestone-3-validation-harness.md`` and
``docs/data/parallel-contract.md``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from typing import Any

REPORT_SCHEMA_VERSION = "rebot.validation/1"
FAULT_SUITE_SCHEMA_VERSION = "rebot.fault-suite/1"
BUNDLE_SCHEMA_VERSION = "rebot.parallel/1"

CHECK_IDS = (
    "schema",
    "finite",
    "timing",
    "media_presence",
    "joint_limits",
    "motion",
    "tracking",
)
DEFAULT_REQUIRED_CHECKS = ("schema", "finite", "timing")
DEFAULT_GAP_FACTOR = 1.5

REQUIRED_BUNDLE_KEYS = (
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
REQUIRED_STREAM_KEYS = ("names", "units", "semantics", "clock_id", "population", "samples")
REQUIRED_SAMPLE_KEYS = ("sample_id", "frame_index", "t_s", "values", "source_ref")

_OUTCOME_VALUES = ("success", "failure", "unknown")
_NONFINITE_RAW = {"nan": "NaN", "inf": "inf", "-inf": "-inf"}


# ---------------------------------------------------------------------------
# Small coercion / JSON helpers
# ---------------------------------------------------------------------------


def _coerce_float(value: Any) -> float | None:
    """Return a float for a numeric token, or ``None`` for non-numeric tokens.

    Strings are intentionally not coerced: ``"1.0"`` is an invalid source token
    rather than a silently repaired measurement.
    """

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        return None
    if isinstance(value, (int, float)):
        try:
            return float(value)
        except (OverflowError, ValueError):
            # A direct-call integer can exceed the IEEE-754 range. It is an
            # invalid/unrepresentable source token, not a checker crash.
            return None
    item = getattr(value, "item", None)
    if callable(item):
        try:
            inner = item()
        except Exception:
            return None
        if inner is not value:
            return _coerce_float(inner)
    return None


def _finite_or_none(value: Any) -> float | None:
    number = _coerce_float(value)
    if number is None or not math.isfinite(number):
        return None
    return number


def _positive_or_none(value: Any) -> float | None:
    number = _finite_or_none(value)
    if number is None or number <= 0.0:
        return None
    return number


def _coerce_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    number = _coerce_float(value)
    if number is None or not math.isfinite(number) or not number.is_integer():
        return None
    return int(number)


_SAFE_INT_BOUND = 2**63


def _is_safe_int(value: int) -> bool:
    """Return True for integers whose decimal text cannot trip Python's limit."""

    return -_SAFE_INT_BOUND <= value < _SAFE_INT_BOUND


def _safe_text(value: Any) -> str:
    """Stringify arbitrary direct-call tokens without raising.

    Python 3.11+ refuses decimal conversion of extreme integers. Diagnostic
    text and sample IDs must remain deterministic without letting that refusal
    escape the public boundary.
    """

    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        if _is_safe_int(value):
            return str(value)
        try:
            return "int:" + hex(value)
        except Exception:
            return "int:<unprintable>"
    if value is None:
        return "null"
    try:
        return str(value)
    except Exception:
        return f"<{type(value).__name__}>"


def _json_number(value: Any) -> int | float | None:
    """Keep integer counts as integers and clamp all non-finite values to null."""

    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        # Keep the report serializable even for an absurd direct-call token.
        return value if _is_safe_int(value) else None
    number = _coerce_float(value)
    if number is None or not math.isfinite(number):
        return None
    return number


def _raw_token(value: Any) -> str:
    number = _coerce_float(value)
    if number is not None and not math.isfinite(number):
        if math.isnan(number):
            return _NONFINITE_RAW["nan"]
        return _NONFINITE_RAW["inf"] if number > 0 else _NONFINITE_RAW["-inf"]
    if isinstance(value, str):
        return value
    if value is None:
        return "null"
    return _safe_text(value)


def _finding(
    code: str,
    message: str,
    *,
    stream: str | None = None,
    sample_ids: list[str] | None = None,
    interval: dict | None = None,
    measured: Any = None,
    threshold: Any = None,
    unit: str | None = None,
) -> dict:
    ids: list[str] = []
    for sample_id in sample_ids or []:
        if isinstance(sample_id, str):
            ids.append(sample_id)
        elif sample_id is not None:
            ids.append(_safe_text(sample_id))
    return {
        "code": code,
        "message": message,
        "stream": stream if isinstance(stream, str) else None,
        "sample_ids": ids,
        "interval": interval if isinstance(interval, dict) else None,
        "measured": _json_number(measured),
        "threshold": _json_number(threshold),
        "unit": unit if isinstance(unit, str) else None,
    }


def _entry(
    check_id: str,
    required: bool,
    state: str,
    severity: str | None,
    reason: str | None,
    metrics: dict,
    findings: list[dict],
) -> dict:
    return {
        "check_id": check_id,
        "required": bool(required),
        "state": state,
        "severity": severity,
        "reason": reason,
        "metrics": metrics,
        "findings": findings,
    }


def _scrub_nonfinite(value: Any) -> Any:
    """Return a JSON-finite copy of an output structure."""

    if isinstance(value, dict):
        return {_safe_text(key): _scrub_nonfinite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub_nonfinite(item) for item in value]
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value if _is_safe_int(value) else None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


# ---------------------------------------------------------------------------
# Configuration and run ID
# ---------------------------------------------------------------------------


def _normalize_config(config: dict | None) -> dict:
    if not isinstance(config, dict):
        config = {}

    required_raw = config.get("required_checks", DEFAULT_REQUIRED_CHECKS)
    required: list[str] = []
    unknown: list[str] = []
    if isinstance(required_raw, (list, tuple, set, frozenset)):
        # A set has no stable cross-process iteration order; sorting keeps the
        # resulting coverage order and run ID deterministic.
        if isinstance(required_raw, (set, frozenset)):
            candidates: list[Any] = sorted(required_raw, key=_safe_text)
        else:
            candidates = list(required_raw)
        for check_id in candidates:
            if not isinstance(check_id, str) or not check_id:
                continue
            if check_id in CHECK_IDS:
                if check_id not in required:
                    required.append(check_id)
            elif check_id not in unknown:
                unknown.append(check_id)
    else:
        required = list(DEFAULT_REQUIRED_CHECKS)

    gap_factor = _positive_or_none(config.get("gap_factor", DEFAULT_GAP_FACTOR))
    if gap_factor is None:
        gap_factor = DEFAULT_GAP_FACTOR

    normalized: dict = {
        "required_checks": required,
        "gap_factor": gap_factor,
    }
    if unknown:
        # Keep the typo/unsupported request in the canonical config so it
        # cannot silently weaken coverage while sharing another config's ID.
        normalized["unknown_required_checks"] = unknown
    run_id = config.get("run_id")
    if isinstance(run_id, str) and run_id.strip():
        normalized["run_id"] = run_id.strip()
    return normalized


def _canonical(value: Any) -> Any:
    """Deterministically normalize a value for hashing.

    Direct-call bundles may contain NaN/inf even though the wire contract uses
    null plus ``quality_events``. Those tokens are named strings here so that
    run-ID generation itself cannot crash.
    """

    if isinstance(value, dict):
        return {
            _safe_text(key): _canonical(item)
            for key, item in sorted(value.items(), key=lambda pair: _safe_text(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return [_canonical(item) for item in sorted(value, key=_safe_text)]
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        if _is_safe_int(value):
            return value
        # ``json.dumps`` cannot stringify multi-thousand-digit integers under
        # Python's decimal conversion limit; hexadecimal is deterministic and
        # preserves the exact value.
        return {"__huge_int_hex__": hex(value)}
    if isinstance(value, float):
        if math.isnan(value):
            return "__nonfinite__:NaN"
        if math.isinf(value):
            return "__nonfinite__:inf" if value > 0 else "__nonfinite__:-inf"
        if value == 0.0:
            return 0.0
        return value
    if value is None or isinstance(value, str):
        return value
    item = getattr(value, "item", None)
    if callable(item):
        try:
            inner = item()
        except Exception:
            inner = value
        if inner is not value:
            return _canonical(inner)
    return {"__unserializable__": type(value).__name__}


def _derive_run_id(bundle: dict, config: dict) -> str:
    payload = {"bundle": bundle, "config": config}
    canonical = json.dumps(
        _canonical(payload),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return f"validation-{digest}"


# ---------------------------------------------------------------------------
# Bundle views
# ---------------------------------------------------------------------------


def _sample_id(stream_id: str, sample: dict, index: int) -> str:
    raw = sample.get("sample_id")
    if isinstance(raw, str) and raw:
        return raw
    if raw is not None:
        return _safe_text(raw)
    return f"{stream_id}[{index}]"


def _stream_views(bundle: dict) -> list[dict]:
    if not isinstance(bundle, dict):
        return []
    streams = bundle.get("streams")
    if not isinstance(streams, dict):
        return []

    known = [key for key in ("state", "action", "leader") if key in streams]
    extras = sorted(
        (key for key in streams if key not in ("state", "action", "leader")),
        key=_safe_text,
    )
    views: list[dict] = []

    for key in known + extras:
        raw = streams.get(key)
        stream_key = key if isinstance(key, str) else _safe_text(key)
        if not isinstance(raw, dict):
            views.append(
                {
                    "stream_id": stream_key,
                    "raw": raw,
                    "names": None,
                    "units": None,
                    "samples": [],
                    "samples_declared": False,
                    "valid_dict": False,
                }
            )
            continue

        names = raw.get("names") if isinstance(raw.get("names"), list) else None
        units = raw.get("units") if isinstance(raw.get("units"), list) else None
        samples_raw = raw.get("samples")
        samples: list[dict] = []

        if isinstance(samples_raw, list):
            for index, sample in enumerate(samples_raw):
                if isinstance(sample, dict):
                    samples.append(
                        {
                            "sample_id": _sample_id(stream_key, sample, index),
                            "raw": sample,
                            "values": sample.get("values"),
                            "t_s": sample.get("t_s"),
                            "frame_index": sample.get("frame_index"),
                            "index": index,
                        }
                    )
                else:
                    samples.append(
                        {
                            "sample_id": f"{stream_key}[{index}]",
                            "raw": sample,
                            "values": None,
                            "t_s": None,
                            "frame_index": None,
                            "index": index,
                        }
                    )

        views.append(
            {
                "stream_id": stream_key,
                "raw": raw,
                "names": names,
                "units": units,
                "samples": samples,
                "samples_declared": isinstance(samples_raw, list),
                "valid_dict": True,
            }
        )
    return views


def _quality_index(bundle: dict) -> dict[tuple[str, str, str], dict]:
    events = bundle.get("quality_events") if isinstance(bundle, dict) else None
    index: dict[tuple[str, str, str], dict] = {}
    if not isinstance(events, list):
        return index
    for event in events:
        if not isinstance(event, dict):
            continue
        stream = event.get("stream")
        sample_id = event.get("sample_id")
        field = event.get("field")
        if isinstance(stream, str) and isinstance(sample_id, str) and isinstance(field, str):
            index.setdefault((stream, sample_id, field), event)
    return index


# ---------------------------------------------------------------------------
# Schema check
# ---------------------------------------------------------------------------


def _check_schema(bundle: dict, views: list[dict], required: bool) -> dict:
    findings: list[dict] = []
    metrics: dict = {
        "streams_total": 0,
        "streams_with_samples": 0,
        "samples_total": 0,
        "empty_streams": 0,
        "duplicate_sample_ids": 0,
        "invalid_shape_findings": 0,
        "missing_field_findings": 0,
        "cameras_total": 0,
        "quality_events_total": 0,
        "malformed_quality_events": 0,
    }

    if not isinstance(bundle, dict):
        findings.append(_finding("schema.invalid_shape", "bundle must be a JSON object"))
        metrics["invalid_shape_findings"] = 1
        return _entry("schema", required, "evaluated", "fail", "1 schema finding(s)", metrics, findings)

    for key in REQUIRED_BUNDLE_KEYS:
        if key not in bundle:
            findings.append(_finding("schema.missing_field", f"missing required envelope field '{key}'"))
            metrics["missing_field_findings"] += 1

    if "schema_version" in bundle:
        version = bundle.get("schema_version")
        if not isinstance(version, str) or not version:
            findings.append(_finding("schema.invalid_shape", "schema_version must be a non-empty string"))
            metrics["invalid_shape_findings"] += 1
        elif version != BUNDLE_SCHEMA_VERSION:
            # The frozen contract requires rejecting unsupported versions. This
            # code is intentionally additional to the seven primary codes.
            findings.append(
                _finding(
                    "schema.unsupported_version",
                    f"unsupported schema_version '{version}'; expected '{BUNDLE_SCHEMA_VERSION}'",
                )
            )

    if "episode_key" in bundle:
        episode_key_value = bundle.get("episode_key")
        if not isinstance(episode_key_value, str) or not episode_key_value:
            findings.append(
                _finding("schema.invalid_shape", "episode_key must be a non-empty string")
            )
            metrics["invalid_shape_findings"] += 1

    if "outcome" in bundle and bundle.get("outcome") not in _OUTCOME_VALUES:
        findings.append(
            _finding(
                "schema.invalid_shape",
                f"outcome must be one of {', '.join(_OUTCOME_VALUES)}",
            )
        )
        metrics["invalid_shape_findings"] += 1

    for numeric_key in ("duration_s", "fps"):
        if numeric_key in bundle and bundle.get(numeric_key) is not None:
            if _positive_or_none(bundle.get(numeric_key)) is None:
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        f"{numeric_key} must be a positive finite number or null",
                    )
                )
                metrics["invalid_shape_findings"] += 1

    if "episode_index" in bundle and bundle.get("episode_index") is not None:
        if _coerce_int(bundle.get("episode_index")) is None:
            findings.append(_finding("schema.invalid_shape", "episode_index must be an integer or null"))
            metrics["invalid_shape_findings"] += 1

    if "source" in bundle and not isinstance(bundle.get("source"), dict):
        findings.append(_finding("schema.invalid_shape", "source must be an object"))
        metrics["invalid_shape_findings"] += 1
    if "task" in bundle and not isinstance(bundle.get("task"), dict):
        findings.append(_finding("schema.invalid_shape", "task must be an object"))
        metrics["invalid_shape_findings"] += 1
    if "capabilities" in bundle and not isinstance(bundle.get("capabilities"), dict):
        findings.append(_finding("schema.invalid_shape", "capabilities must be an object"))
        metrics["invalid_shape_findings"] += 1
    if "quality_events" in bundle and not isinstance(bundle.get("quality_events"), list):
        findings.append(_finding("schema.invalid_shape", "quality_events must be a list"))
        metrics["invalid_shape_findings"] += 1
    if isinstance(bundle.get("quality_events"), list):
        events = bundle["quality_events"]
        metrics["quality_events_total"] = len(events)
        for index, event in enumerate(events):
            if not isinstance(event, dict):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        f"quality event {index} must be an object",
                    )
                )
                metrics["invalid_shape_findings"] += 1
                metrics["malformed_quality_events"] += 1
                continue

            malformed = False
            for key in ("stream", "sample_id", "field", "kind", "raw_value"):
                if key not in event:
                    findings.append(
                        _finding(
                            "schema.missing_field",
                            f"quality event {index} is missing required field '{key}'",
                        )
                    )
                    metrics["missing_field_findings"] += 1
                    malformed = True
            for key in ("stream", "sample_id", "field", "kind"):
                if key in event and (
                    not isinstance(event.get(key), str) or not event.get(key)
                ):
                    findings.append(
                        _finding(
                            "schema.invalid_shape",
                            f"quality event {index} field '{key}' must be a non-empty string",
                        )
                    )
                    metrics["invalid_shape_findings"] += 1
                    malformed = True
            if "raw_value" in event and isinstance(event.get("raw_value"), (dict, list, tuple, set)):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        f"quality event {index} raw_value must be a scalar token",
                    )
                )
                metrics["invalid_shape_findings"] += 1
                malformed = True
            if malformed:
                metrics["malformed_quality_events"] += 1

    streams = bundle.get("streams")
    if "streams" in bundle and not isinstance(streams, dict):
        findings.append(_finding("schema.invalid_shape", "streams must be an object keyed by stream ID"))
        metrics["invalid_shape_findings"] += 1
    elif isinstance(streams, dict):
        metrics["streams_total"] = len(streams)

    cameras = bundle.get("cameras")
    if "cameras" in bundle and not isinstance(cameras, list):
        findings.append(_finding("schema.invalid_shape", "cameras must be a list"))
        metrics["invalid_shape_findings"] += 1
    elif isinstance(cameras, list):
        metrics["cameras_total"] = len(cameras)
        for index, camera in enumerate(cameras):
            if not isinstance(camera, dict):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        f"camera entry {index} must be an object",
                    )
                )
                metrics["invalid_shape_findings"] += 1
                continue

            for key in ("camera_id", "media_id"):
                if key in camera and (
                    not isinstance(camera.get(key), str) or not camera.get(key)
                ):
                    findings.append(
                        _finding(
                            "schema.invalid_shape",
                            f"camera entry {index} field '{key}' must be a non-empty string",
                            stream=_safe_text(camera.get("camera_id", f"camera-{index}")),
                        )
                    )
                    metrics["invalid_shape_findings"] += 1

            if "availability" in camera and camera.get("availability") not in (
                "available",
                "missing",
                "unknown",
            ):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        f"camera entry {index} availability must be available, missing, or unknown",
                    )
                )
                metrics["invalid_shape_findings"] += 1
            if "mapping" in camera and camera.get("mapping") not in (
                "verified",
                "metadata_only",
                "unknown",
            ):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        f"camera entry {index} mapping must be verified, metadata_only, or unknown",
                    )
                )
                metrics["invalid_shape_findings"] += 1

            for key in ("segment_start_s", "segment_end_s"):
                if key in camera and camera.get(key) is not None:
                    number = _finite_or_none(camera.get(key))
                    if number is None or number < 0.0:
                        findings.append(
                            _finding(
                                "schema.invalid_shape",
                                f"camera entry {index} field '{key}' must be a non-negative finite number",
                            )
                        )
                        metrics["invalid_shape_findings"] += 1

            for key in ("width", "height"):
                if key in camera and camera.get(key) is not None:
                    number = _coerce_int(camera.get(key))
                    if number is None or number <= 0:
                        findings.append(
                            _finding(
                                "schema.invalid_shape",
                                f"camera entry {index} field '{key}' must be a positive integer",
                            )
                        )
                        metrics["invalid_shape_findings"] += 1

            if "fps" in camera and camera.get("fps") is not None:
                if _positive_or_none(camera.get("fps")) is None:
                    findings.append(
                        _finding(
                            "schema.invalid_shape",
                            f"camera entry {index} fps must be a positive finite number",
                        )
                    )
                    metrics["invalid_shape_findings"] += 1

            if (
                "has_audio" in camera
                and camera.get("has_audio") is not None
                and not isinstance(camera.get("has_audio"), bool)
            ):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        f"camera entry {index} has_audio must be a boolean or null",
                    )
                )
                metrics["invalid_shape_findings"] += 1

    for view in views:
        stream_id = view["stream_id"]
        raw = view["raw"]
        metrics["samples_total"] += len(view["samples"])
        if view["samples"]:
            metrics["streams_with_samples"] += 1

        if not isinstance(raw, dict):
            findings.append(
                _finding(
                    "schema.invalid_shape",
                    "stream must be an object with names/units/samples",
                    stream=stream_id,
                )
            )
            metrics["invalid_shape_findings"] += 1
            continue

        for key in REQUIRED_STREAM_KEYS:
            if key not in raw:
                findings.append(
                    _finding(
                        "schema.missing_field",
                        f"stream is missing required field '{key}'",
                        stream=stream_id,
                    )
                )
                metrics["missing_field_findings"] += 1

        names = raw.get("names")
        units = raw.get("units")
        if "names" in raw and not isinstance(names, list):
            findings.append(_finding("schema.invalid_shape", "stream names must be a list", stream=stream_id))
            metrics["invalid_shape_findings"] += 1
            names = None
        if "units" in raw and not isinstance(units, list):
            findings.append(_finding("schema.invalid_shape", "stream units must be a list", stream=stream_id))
            metrics["invalid_shape_findings"] += 1
            units = None
        if isinstance(names, list) and isinstance(units, list) and len(names) != len(units):
            findings.append(
                _finding(
                    "schema.invalid_shape",
                    "names and units have different per-channel dimensions",
                    stream=stream_id,
                    measured=len(units),
                    threshold=len(names),
                    unit="channels",
                )
            )
            metrics["invalid_shape_findings"] += 1

        if "nominal_rate_hz" in raw and raw.get("nominal_rate_hz") is not None:
            if _positive_or_none(raw.get("nominal_rate_hz")) is None:
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        "stream nominal_rate_hz must be a positive finite number or null",
                        stream=stream_id,
                    )
                )
                metrics["invalid_shape_findings"] += 1

        expected_dim: int | None = None
        if isinstance(names, list):
            expected_dim = len(names)
        elif isinstance(units, list):
            expected_dim = len(units)

        samples_raw = raw.get("samples")
        if "samples" in raw and not isinstance(samples_raw, list):
            findings.append(_finding("schema.invalid_shape", "stream samples must be a list", stream=stream_id))
            metrics["invalid_shape_findings"] += 1
        if isinstance(samples_raw, list) and not samples_raw:
            findings.append(
                _finding(
                    "schema.empty_stream",
                    "stream is declared present but has no samples",
                    stream=stream_id,
                )
            )
            metrics["empty_streams"] += 1

        # Infer a dimension only when the channel declaration is absent. This
        # keeps ragged-row diagnosis visible instead of silently truncating.
        if expected_dim is None and isinstance(samples_raw, list):
            for sample in samples_raw:
                if isinstance(sample, dict) and isinstance(sample.get("values"), list):
                    expected_dim = len(sample["values"])
                    break

        reported_shape_samples: set[str] = set()
        seen_sample_ids: set[str] = set()
        for sample in view["samples"]:
            sample_id = sample["sample_id"]
            raw_sample = sample["raw"]
            if not isinstance(raw_sample, dict):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        "sample must be an object",
                        stream=stream_id,
                        sample_ids=[sample_id],
                    )
                )
                metrics["invalid_shape_findings"] += 1
                continue

            if sample_id in seen_sample_ids:
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        "duplicate sample_id within the stream",
                        stream=stream_id,
                        sample_ids=[sample_id],
                    )
                )
                metrics["invalid_shape_findings"] += 1
                metrics["duplicate_sample_ids"] += 1
            else:
                seen_sample_ids.add(sample_id)

            missing_keys = [key for key in REQUIRED_SAMPLE_KEYS if key not in raw_sample]
            if missing_keys:
                findings.append(
                    _finding(
                        "schema.missing_field",
                        f"sample is missing required field(s): {', '.join(missing_keys)}",
                        stream=stream_id,
                        sample_ids=[sample_id],
                    )
                )
                metrics["missing_field_findings"] += 1

            if "sample_id" in raw_sample:
                raw_id = raw_sample.get("sample_id")
                if not isinstance(raw_id, str) or not raw_id:
                    findings.append(
                        _finding(
                            "schema.invalid_shape",
                            "sample_id must be a non-empty string",
                            stream=stream_id,
                            sample_ids=[sample_id],
                        )
                    )
                    metrics["invalid_shape_findings"] += 1

            values = raw_sample.get("values")
            if "values" in raw_sample and not isinstance(values, list):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        "sample values must be a list",
                        stream=stream_id,
                        sample_ids=[sample_id],
                    )
                )
                metrics["invalid_shape_findings"] += 1
            elif isinstance(values, list) and expected_dim is not None and len(values) != expected_dim:
                if sample_id not in reported_shape_samples:
                    findings.append(
                        _finding(
                            "schema.invalid_shape",
                            "sample vector dimension does not match the channel declaration",
                            stream=stream_id,
                            sample_ids=[sample_id],
                            measured=len(values),
                            threshold=expected_dim,
                            unit="channels",
                        )
                    )
                    metrics["invalid_shape_findings"] += 1
                    reported_shape_samples.add(sample_id)

            if "source_ref" in raw_sample and not isinstance(raw_sample.get("source_ref"), dict):
                findings.append(
                    _finding(
                        "schema.invalid_shape",
                        "sample source_ref must be an object",
                        stream=stream_id,
                        sample_ids=[sample_id],
                    )
                )
                metrics["invalid_shape_findings"] += 1

            if "frame_index" in raw_sample and raw_sample.get("frame_index") is not None:
                frame_index = _coerce_int(raw_sample.get("frame_index"))
                if frame_index is None or frame_index < 0:
                    findings.append(
                        _finding(
                            "schema.invalid_shape",
                            "frame_index must be a non-negative integer or null",
                            stream=stream_id,
                            sample_ids=[sample_id],
                        )
                    )
                    metrics["invalid_shape_findings"] += 1

    # A capability that declares a stream available while the stream is absent
    # is a structural defect, not an implicit zero-valued stream.
    capabilities = bundle.get("capabilities")
    if isinstance(capabilities, dict) and isinstance(streams, dict):
        for stream_id in ("state", "action", "leader"):
            if capabilities.get(stream_id) == "available" and stream_id not in streams:
                findings.append(
                    _finding(
                        "schema.missing_field",
                        f"capabilities declare {stream_id} available but no {stream_id} stream is present",
                        stream=stream_id,
                    )
                )
                metrics["missing_field_findings"] += 1

    severity = "fail" if findings else "pass"
    reason = f"{len(findings)} schema finding(s)" if findings else "envelope, channel, and sample structure are valid"
    return _entry("schema", required, "evaluated", severity, reason, metrics, findings)


# ---------------------------------------------------------------------------
# Finite check
# ---------------------------------------------------------------------------


def _check_finite(
    bundle: dict,
    views: list[dict],
    quality: dict[tuple[str, str, str], dict],
    required: bool,
) -> dict:
    del bundle  # kept for a uniform check signature
    has_samples = any(view["samples"] for view in views)
    if not has_samples:
        reason = "no numeric samples are available for finite validation"
        return _entry(
            "finite",
            required,
            "skipped",
            None,
            reason,
            {"streams_checked": 0, "samples_checked": 0, "invalid_samples": 0},
            [
                _finding(
                    "prerequisite.insufficient_samples",
                    reason,
                )
            ],
        )

    findings: list[dict] = []
    metrics: dict = {
        "streams_checked": 0,
        "samples_checked": 0,
        "invalid_value_fields": 0,
        "invalid_value_samples": 0,
        "invalid_timestamp_samples": 0,
        "invalid_samples": 0,
        "quality_events_available": len(quality),
    }
    invalid_sample_keys: set[tuple[str, str]] = set()

    for view in views:
        stream_id = view["stream_id"]
        samples = view["samples"]
        if not samples:
            continue
        metrics["streams_checked"] += 1
        value_code = "finite.invalid_action" if stream_id == "action" else "finite.invalid_state"

        for sample in samples:
            sample_id = sample["sample_id"]
            metrics["samples_checked"] += 1
            values = sample["values"]
            invalid_fields: list[str] = []
            raw_tokens: list[str] = []

            if isinstance(values, list):
                for index, value in enumerate(values):
                    field = f"values[{index}]"
                    number = _coerce_float(value)
                    if value is None:
                        invalid_fields.append(field)
                        event = quality.get((stream_id, sample_id, field))
                        raw_tokens.append(_raw_token(event.get("raw_value")) if event else "null")
                    elif number is None:
                        invalid_fields.append(field)
                        event = quality.get((stream_id, sample_id, field))
                        raw_tokens.append(_raw_token(event.get("raw_value")) if event else _raw_token(value))
                    elif not math.isfinite(number):
                        invalid_fields.append(field)
                        raw_tokens.append(_raw_token(number))
            elif values is not None:
                invalid_fields.append("values")
                raw_tokens.append("not-a-list")

            if invalid_fields:
                metrics["invalid_value_fields"] += len(invalid_fields)
                metrics["invalid_value_samples"] += 1
                invalid_sample_keys.add((stream_id, sample_id))
                token_text = f" ({', '.join(raw_tokens)})" if raw_tokens else ""
                findings.append(
                    _finding(
                        value_code,
                        f"non-finite or invalid value(s) at {', '.join(invalid_fields)}{token_text}",
                        stream=stream_id,
                        sample_ids=[sample_id],
                        measured=len(invalid_fields),
                        threshold=0,
                        unit="values",
                    )
                )

            timestamp = sample["t_s"]
            invalid_timestamp = False
            raw_timestamp: str | None = None
            if timestamp is None:
                event = quality.get((stream_id, sample_id, "t_s"))
                if event is not None:
                    invalid_timestamp = True
                    raw_timestamp = _raw_token(event.get("raw_value"))
            else:
                number = _coerce_float(timestamp)
                if number is None:
                    invalid_timestamp = True
                    raw_timestamp = _raw_token(timestamp)
                elif not math.isfinite(number):
                    invalid_timestamp = True
                    raw_timestamp = _raw_token(number)

            if invalid_timestamp:
                metrics["invalid_timestamp_samples"] += 1
                invalid_sample_keys.add((stream_id, sample_id))
                suffix = f" ({raw_timestamp})" if raw_timestamp else ""
                findings.append(
                    _finding(
                        "finite.invalid_timestamp",
                        f"invalid timestamp at t_s{suffix}",
                        stream=stream_id,
                        sample_ids=[sample_id],
                    )
                )

    metrics["invalid_samples"] = len(invalid_sample_keys)
    severity = "fail" if findings else "pass"
    reason = (
        f"{len(findings)} invalid-value finding(s)"
        if findings
        else "state, action, and timestamp tokens are finite"
    )
    return _entry("finite", required, "evaluated", severity, reason, metrics, findings)


# ---------------------------------------------------------------------------
# Timing check
# ---------------------------------------------------------------------------


def _timing_timestamps(
    view: dict,
    quality: dict[tuple[str, str, str], dict],
) -> tuple[list[float], bool]:
    """Return (finite timestamps in original order, blocked)."""

    stream_id = view["stream_id"]
    timestamps: list[float] = []
    blocked = False
    for sample in view["samples"]:
        sample_id = sample["sample_id"]
        timestamp = sample["t_s"]
        if timestamp is None:
            # A null timestamp may be a declared unknown value (not a finite
            # failure), but it cannot participate in ordering/gap math.
            blocked = True
            continue
        number = _coerce_float(timestamp)
        if number is None or not math.isfinite(number):
            blocked = True
            continue
        timestamps.append(number)
    return timestamps, blocked


def _stream_nominal_rate(view: dict) -> float | None:
    raw = view.get("raw")
    if not isinstance(raw, dict):
        return None
    return _positive_or_none(raw.get("nominal_rate_hz"))


def _check_timing(
    bundle: dict,
    views: list[dict],
    quality: dict[tuple[str, str, str], dict],
    required: bool,
    config: dict,
) -> dict:
    gap_factor = config["gap_factor"]
    declared_duration = _positive_or_none(bundle.get("duration_s")) if isinstance(bundle, dict) else None

    findings: list[dict] = []
    metrics: dict = {
        "streams_evaluated": 0,
        "streams_blocked_invalid_timestamp": 0,
        "streams_insufficient_samples": 0,
        "streams_with_known_rate": 0,
        "streams_with_unknown_rate": 0,
        "streams_missing_nominal_rate": [],
        "samples_timed": 0,
        "non_monotonic_pairs": 0,
        "clock_reset_pairs": 0,
        "timestamp_gaps": 0,
        "frame_index_gaps": 0,
        "frame_index_pairs_checked": 0,
        "max_gap_s": None,
        "rate_metrics_available": False,
        "expected_interval_s": None,
        "gap_threshold_s": None,
        "declared_duration_s": declared_duration,
        "observed_span_s": None,
        "observed_span_minus_declared_s": None,
        "per_stream": {},
    }

    if not views or not any(view["samples"] for view in views):
        reason = "no numeric samples are available for timing validation"
        return _entry(
            "timing",
            required,
            "skipped",
            None,
            reason,
            metrics,
            [_finding("prerequisite.insufficient_samples", reason)],
        )

    blocked_streams: list[str] = []
    insufficient_streams: list[str] = []
    timed_streams: list[dict] = []
    max_gap: float | None = None
    observed_spans: list[float] = []

    for view in views:
        stream_id = view["stream_id"]
        samples = view["samples"]
        if not samples:
            insufficient_streams.append(stream_id)
            continue
        timestamps, blocked = _timing_timestamps(view, quality)
        if blocked:
            blocked_streams.append(stream_id)
            continue
        if len(timestamps) < 2:
            insufficient_streams.append(stream_id)
            continue
        nominal_rate = _stream_nominal_rate(view)
        expected_interval = 1.0 / nominal_rate if nominal_rate else None
        timed_streams.append(
            {
                "view": view,
                "timestamps": timestamps,
                "nominal_rate_hz": nominal_rate,
                "expected_interval_s": expected_interval,
                "gap_threshold_s": gap_factor * expected_interval
                if expected_interval is not None
                else None,
            }
        )
        span = max(timestamps) - min(timestamps)
        if span > 0.0:
            observed_spans.append(span)

    metrics["streams_blocked_invalid_timestamp"] = len(blocked_streams)
    metrics["streams_insufficient_samples"] = len(insufficient_streams)

    if not timed_streams:
        if blocked_streams:
            reason = (
                "timing validation blocked by invalid or missing timestamps on "
                + ", ".join(blocked_streams)
            )
        else:
            reason = "timing validation requires at least two finite timestamps per stream"
        return _entry(
            "timing",
            required,
            "skipped",
            None,
            reason,
            metrics,
            [
                _finding(
                    "prerequisite.insufficient_samples",
                    reason,
                )
            ]
            if not blocked_streams
            else [],
        )

    unknown_rate_streams = [
        timed["view"]["stream_id"]
        for timed in timed_streams
        if timed["expected_interval_s"] is None
    ]
    metrics["streams_missing_nominal_rate"] = list(unknown_rate_streams)
    metrics["streams_with_unknown_rate"] = len(unknown_rate_streams)
    metrics["streams_with_known_rate"] = len(timed_streams) - len(unknown_rate_streams)
    metrics["rate_metrics_available"] = not unknown_rate_streams

    intervals = [timed["expected_interval_s"] for timed in timed_streams]
    if intervals and all(interval is not None for interval in intervals):
        first = intervals[0]
        if all(abs(interval - first) <= 1e-12 * max(1.0, abs(first)) for interval in intervals):
            metrics["expected_interval_s"] = first
            metrics["gap_threshold_s"] = gap_factor * first

    for timed in timed_streams:
        view = timed["view"]
        stream_id = view["stream_id"]
        timestamps = timed["timestamps"]
        samples = view["samples"]
        expected_interval = timed["expected_interval_s"]
        gap_threshold = timed["gap_threshold_s"]
        metrics["streams_evaluated"] += 1
        metrics["samples_timed"] += len(timestamps)
        stream_metrics: dict = {
            "nominal_rate_hz": timed["nominal_rate_hz"],
            "expected_interval_s": expected_interval,
            "gap_threshold_s": gap_threshold,
            "rate_metrics_available": expected_interval is not None,
            "samples_timed": len(timestamps),
            "timestamp_gaps": 0,
            "max_gap_s": None,
            "non_monotonic_pairs": 0,
            "clock_reset_pairs": 0,
            "frame_index_gaps": 0,
            "frame_index_pairs_checked": 0,
        }
        metrics["per_stream"][stream_id] = stream_metrics

        for index in range(1, len(timestamps)):
            prev_t = timestamps[index - 1]
            curr_t = timestamps[index]
            prev_sample = samples[index - 1]
            curr_sample = samples[index]
            diff = curr_t - prev_t

            if diff <= 0.0:
                metrics["non_monotonic_pairs"] += 1
                stream_metrics["non_monotonic_pairs"] += 1
                if diff == 0.0:
                    kind = "repeats"
                    detail = ""
                else:
                    kind = "moves backward"
                    detail = "; possible clock reset"
                    metrics["clock_reset_pairs"] += 1
                    stream_metrics["clock_reset_pairs"] += 1
                findings.append(
                    _finding(
                        "timing.non_monotonic",
                        f"timestamp {kind} in original sample order (delta {diff:.6g} s{detail})",
                        stream=stream_id,
                        sample_ids=[prev_sample["sample_id"], curr_sample["sample_id"]],
                        measured=diff,
                        threshold=0.0,
                        unit="s",
                    )
                )
            else:
                if max_gap is None or diff > max_gap:
                    max_gap = diff
                if stream_metrics["max_gap_s"] is None or diff > stream_metrics["max_gap_s"]:
                    stream_metrics["max_gap_s"] = diff
                if gap_threshold is not None and diff > gap_threshold:
                    metrics["timestamp_gaps"] += 1
                    stream_metrics["timestamp_gaps"] += 1
                    findings.append(
                        _finding(
                            "timing.timestamp_gap",
                            f"observed timestamp gap {diff:.6g} s exceeds {gap_threshold:.6g} s",
                            stream=stream_id,
                            sample_ids=[prev_sample["sample_id"], curr_sample["sample_id"]],
                            interval={"start_s": prev_t, "end_s": curr_t},
                            measured=diff,
                            threshold=gap_threshold,
                            unit="s",
                        )
                    )

            prev_index = _coerce_int(prev_sample["frame_index"])
            curr_index = _coerce_int(curr_sample["frame_index"])
            if prev_index is not None and curr_index is not None:
                metrics["frame_index_pairs_checked"] += 1
                stream_metrics["frame_index_pairs_checked"] += 1
                if curr_index != prev_index + 1:
                    metrics["frame_index_gaps"] += 1
                    stream_metrics["frame_index_gaps"] += 1
                    findings.append(
                        _finding(
                            "timing.frame_index_gap",
                            f"frame_index jumps from {_safe_text(prev_index)} to {_safe_text(curr_index)}",
                            stream=stream_id,
                            sample_ids=[prev_sample["sample_id"], curr_sample["sample_id"]],
                            interval={"start_s": prev_t, "end_s": curr_t},
                            measured=curr_index - prev_index,
                            threshold=1,
                            unit="frames",
                        )
                    )

    metrics["max_gap_s"] = max_gap
    if observed_spans:
        observed_span = max(observed_spans)
        metrics["observed_span_s"] = observed_span
        if declared_duration is not None:
            metrics["observed_span_minus_declared_s"] = observed_span - declared_duration

    has_fail = any(finding["code"] == "timing.non_monotonic" for finding in findings)
    has_warn = any(
        finding["code"] in ("timing.timestamp_gap", "timing.frame_index_gap") for finding in findings
    )
    severity = "fail" if has_fail else "warn" if has_warn else "pass"
    reasons: list[str] = []
    if findings:
        reasons.append(f"{len(findings)} timing finding(s)")
    else:
        reasons.append("timestamps and frame indices are consistent in original sample order")
    if unknown_rate_streams:
        reasons.append(
            "rate-based gap checks unavailable without nominal_rate_hz: "
            + ", ".join(unknown_rate_streams)
        )
    if blocked_streams:
        reasons.append(
            "not evaluated for invalid or missing timestamps: " + ", ".join(blocked_streams)
        )
    if insufficient_streams:
        reasons.append("insufficient timestamp samples: " + ", ".join(insufficient_streams))
    return _entry("timing", required, "evaluated", severity, reasons and "; ".join(reasons) or None, metrics, findings)


# ---------------------------------------------------------------------------
# Media presence check
# ---------------------------------------------------------------------------


def _check_media(bundle: dict, required: bool) -> dict:
    metrics: dict = {
        "cameras_total": 0,
        "cameras_available": 0,
        "cameras_missing": 0,
        "cameras_unknown": 0,
        "mapping_verified": 0,
        "mapping_metadata_only": 0,
        "mapping_unknown": 0,
    }
    findings: list[dict] = []

    cameras = bundle.get("cameras") if isinstance(bundle, dict) else None
    capabilities = bundle.get("capabilities") if isinstance(bundle, dict) else None
    if not isinstance(capabilities, dict):
        capabilities = {}

    if not isinstance(cameras, list):
        reason = "camera declarations are not a list; media presence cannot be evaluated"
        return _entry("media_presence", required, "skipped", None, reason, metrics, [])

    metrics["cameras_total"] = len(cameras)

    if not cameras:
        video_capability = capabilities.get("video")
        if video_capability == "available":
            metrics["cameras_missing"] = 1
            finding = _finding(
                "media.missing",
                "capabilities declare video available but no camera descriptors are present",
            )
            return _entry(
                "media_presence",
                required,
                "evaluated",
                "fail",
                "video is declared available but no camera descriptors were supplied",
                metrics,
                [finding],
            )
        reason = (
            "no camera descriptors were supplied; video capability is "
            f"{video_capability if isinstance(video_capability, str) else 'unknown'}"
        )
        return _entry(
            "media_presence",
            required,
            "skipped",
            None,
            reason,
            metrics,
            [
                _finding(
                    "prerequisite.media_unknown",
                    reason,
                )
            ],
        )

    missing_findings: list[dict] = []
    unknown_findings: list[dict] = []
    for index, camera in enumerate(cameras):
        if not isinstance(camera, dict):
            # Schema owns this structural defect.
            continue
        camera_id = camera.get("camera_id") or camera.get("media_id") or f"camera-{index}"
        camera_id = _safe_text(camera_id)
        availability = camera.get("availability")
        mapping = camera.get("mapping")
        if mapping == "verified":
            metrics["mapping_verified"] += 1
        elif mapping == "metadata_only":
            metrics["mapping_metadata_only"] += 1
        else:
            metrics["mapping_unknown"] += 1

        if availability == "available":
            metrics["cameras_available"] += 1
        elif availability == "missing":
            metrics["cameras_missing"] += 1
            missing_findings.append(
                _finding(
                    "media.missing",
                    f"camera '{camera_id}' is declared missing",
                    stream=camera_id,
                )
            )
        else:
            metrics["cameras_unknown"] += 1
            unknown_findings.append(
                _finding(
                    "prerequisite.media_unknown",
                    f"camera '{camera_id}' availability is unknown",
                    stream=camera_id,
                )
            )

    if missing_findings:
        reason = (
            f"{metrics['cameras_missing']} declared missing camera(s); "
            f"{metrics['cameras_unknown']} unknown availability"
        )
        return _entry(
            "media_presence",
            required,
            "evaluated",
            "fail",
            reason,
            metrics,
            missing_findings + unknown_findings,
        )

    if metrics["cameras_unknown"] == 0 and metrics["cameras_available"] == len(cameras):
        mapping_note = ""
        if metrics["mapping_verified"] != len(cameras):
            mapping_note = "; one or more camera mappings are unverified"
        return _entry(
            "media_presence",
            required,
            "evaluated",
            "pass",
            "all declared cameras are available" + mapping_note,
            metrics,
            [],
        )

    reason = (
        f"{metrics['cameras_unknown']} camera availability value(s) are unknown; "
        "media presence cannot be fully verified from declarations"
    )
    return _entry(
        "media_presence",
        required,
        "skipped",
        None,
        reason,
        metrics,
        unknown_findings,
    )


# ---------------------------------------------------------------------------
# Deferred physical checks
# ---------------------------------------------------------------------------


def _physical_skip(check_id: str, required: bool, reason: str) -> dict:
    return _entry(
        check_id,
        required,
        "skipped",
        None,
        reason,
        {},
        [
            _finding(
                "prerequisite.missing_profile",
                reason,
            )
        ],
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def validate_episode(bundle: dict, config: dict | None = None) -> dict:
    """Validate one ``rebot.parallel/1`` episode bundle.

    Parameters
    ----------
    bundle:
        JSON-compatible EpisodeBundle dictionary. It is never mutated.
    config:
        Optional dictionary. Supported keys are ``run_id``, ``required_checks``
        (subset of the seven check IDs), and ``gap_factor`` (default ``1.5``).
        Unknown required IDs are reported in ``errors`` and make coverage
        incomplete rather than being silently ignored.

    Returns
    -------
    dict
        Versioned report with ``schema_version``, ``run_id``, ``episode_key``,
        ``integrity_status``, ``outcome``, ``training_eligibility``, ``checks``,
        ``coverage``, and ``errors``.
    """

    normalized = _normalize_config(config)
    required_ids = set(normalized["required_checks"])
    unknown_required = list(normalized.get("unknown_required_checks", []))
    run_id = normalized.get("run_id") or _derive_run_id(bundle, normalized)

    views = _stream_views(bundle)
    quality = _quality_index(bundle)
    checks: list[dict] = []
    errors: list[dict] = []
    for check_id in unknown_required:
        errors.append(
            {
                "check_id": check_id,
                "code": "config.unknown_required_check",
                "message": (
                    f"required check '{check_id}' is not one of: {', '.join(CHECK_IDS)}"
                ),
                "error_type": "ConfigurationError",
            }
        )

    check_functions = (
        ("schema", lambda required: _check_schema(bundle, views, required)),
        ("finite", lambda required: _check_finite(bundle, views, quality, required)),
        ("timing", lambda required: _check_timing(bundle, views, quality, required, normalized)),
        ("media_presence", lambda required: _check_media(bundle, required)),
        (
            "joint_limits",
            lambda required: _physical_skip(
                "joint_limits",
                required,
                "joint limits require a verified per-channel physical profile; none is supplied in this release",
            ),
        ),
        (
            "motion",
            lambda required: _physical_skip(
                "motion",
                required,
                "motion/derivative metrics are deferred until comparable units and enough samples are verified",
            ),
        ),
        (
            "tracking",
            lambda required: _physical_skip(
                "tracking",
                required,
                "tracking requires declared comparable state/action channels and a verified clock mapping",
            ),
        ),
    )

    for check_id, check_function in check_functions:
        required = check_id in required_ids
        try:
            entry = check_function(required)
        except Exception as exc:  # a failed check is an error, never a pass
            message = _safe_text(exc)
            entry = _entry(
                check_id,
                required,
                "error",
                None,
                f"check execution failed: {type(exc).__name__}: {message}",
                {},
                [],
            )
            errors.append(
                {
                    "check_id": check_id,
                    "code": "check.execution_error",
                    "message": message,
                    "error_type": type(exc).__name__,
                }
            )
        checks.append(entry)

    evaluated = [check for check in checks if check["state"] == "evaluated"]
    if any(check["severity"] == "fail" for check in evaluated):
        integrity_status = "fail"
    elif any(check["severity"] == "warn" for check in evaluated):
        integrity_status = "warn"
    elif unknown_required or any(
        check["required"] and check["state"] in ("skipped", "error") for check in checks
    ):
        # A requested-but-unknown check is unavailable coverage, exactly like a
        # required check that could not be evaluated.
        integrity_status = "incomplete"
    else:
        integrity_status = "pass"

    coverage = {
        "required_checks": list(normalized["required_checks"]),
        "unknown_required_checks": unknown_required,
        "evaluated": [check["check_id"] for check in checks if check["state"] == "evaluated"],
        "skipped": [check["check_id"] for check in checks if check["state"] == "skipped"],
        "error": [check["check_id"] for check in checks if check["state"] == "error"],
        "complete": not unknown_required
        and all(
            check["state"] == "evaluated"
            for check in checks
            if check["check_id"] in required_ids
        ),
    }

    raw_outcome = bundle.get("outcome") if isinstance(bundle, dict) else None
    outcome = raw_outcome if raw_outcome in _OUTCOME_VALUES else "unknown"
    episode_key = bundle.get("episode_key") if isinstance(bundle, dict) else None
    if not isinstance(episode_key, str):
        episode_key = None

    report = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "run_id": run_id,
        "episode_key": episode_key,
        "integrity_status": integrity_status,
        "outcome": outcome,
        "training_eligibility": "undecided",
        "checks": checks,
        "coverage": coverage,
        "errors": errors,
    }
    return _scrub_nonfinite(report)


# ---------------------------------------------------------------------------
# Controlled fault suite
# ---------------------------------------------------------------------------


def _fault_evidence(report: dict) -> tuple[set[str], set[tuple[str, str]]]:
    """Return observed codes and (code, sample_id) pairs from evaluated findings."""

    observed: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    if not isinstance(report, dict):
        return observed, pairs
    for check in report.get("checks", []):
        if not isinstance(check, dict):
            continue
        evaluated = check.get("state") == "evaluated"
        for finding in check.get("findings", []):
            if not isinstance(finding, dict):
                continue
            code = finding.get("code")
            if not isinstance(code, str):
                continue
            observed.add(code)
            if not evaluated:
                continue
            for sample_id in finding.get("sample_ids", []) or []:
                if isinstance(sample_id, str):
                    pairs.add((code, sample_id))
    return observed, pairs


def _fault_case_config(config: dict | None, run_id: str) -> dict:
    case_config: dict = {"run_id": run_id}
    if isinstance(config, dict):
        if "required_checks" in config:
            case_config["required_checks"] = copy.deepcopy(config["required_checks"])
        if "gap_factor" in config:
            case_config["gap_factor"] = copy.deepcopy(config["gap_factor"])
    return case_config


def _skipped_fault_case(case_id: str, expected_code: str, reason: str) -> dict:
    return {
        "case_id": case_id,
        "expected_code": expected_code,
        "injected_sample_ids": [],
        "observed_codes": [],
        "outcome": "skipped",
        "reason": reason,
        "report": None,
    }


def _fault_case_result(
    case_id: str,
    expected_code: str,
    injected_sample_ids: list[str],
    report: dict | None,
    baseline_pairs: set[tuple[str, str]],
    error: str | None = None,
) -> dict:
    if error is not None:
        return {
            "case_id": case_id,
            "expected_code": expected_code,
            "injected_sample_ids": list(injected_sample_ids),
            "observed_codes": [],
            "outcome": "error",
            "reason": error,
            "report": None,
        }

    observed, pairs = _fault_evidence(report)
    fresh = [
        sample_id
        for sample_id in injected_sample_ids
        if (expected_code, sample_id) in pairs
        and (expected_code, sample_id) not in baseline_pairs
    ]
    if fresh:
        outcome = "detected"
        reason = f"{expected_code} observed on injected sample(s): {', '.join(fresh)}"
    else:
        outcome = "missed"
        if expected_code in observed:
            reason = (
                f"{expected_code} was observed, but not on the injected sample(s): "
                + ", ".join(injected_sample_ids)
            )
        else:
            reason = (
                f"{expected_code} was not observed on the injected sample(s): "
                + ", ".join(injected_sample_ids)
            )
    return {
        "case_id": case_id,
        "expected_code": expected_code,
        "injected_sample_ids": list(injected_sample_ids),
        "observed_codes": sorted(observed),
        "outcome": outcome,
        "reason": reason,
        "report": report,
    }


def _plan_duplicate_timestamp(bundle: dict, baseline_pairs: set[tuple[str, str]]) -> tuple[str, int, str, float] | None:
    for view in _stream_views(bundle):
        if not isinstance(view["raw"], dict):
            continue
        samples = view["samples"]
        if len(samples) < 2:
            continue
        if any(_finite_or_none(sample["t_s"]) is None for sample in samples):
            # A single missing/invalid timestamp blocks this stream's timing
            # check, so a duplicate could not be observed as injected.
            continue
        for index in range(1, len(samples)):
            prev_t = _finite_or_none(samples[index - 1]["t_s"])
            curr_t = _finite_or_none(samples[index]["t_s"])
            if prev_t is None or curr_t is None or curr_t <= prev_t:
                continue
            sample_id = samples[index]["sample_id"]
            if ("timing.non_monotonic", sample_id) in baseline_pairs:
                continue
            return view["stream_id"], index, sample_id, prev_t
    return None


def _plan_wire_null_action(bundle: dict, baseline_pairs: set[tuple[str, str]]) -> tuple[int, int, str] | None:
    for view in _stream_views(bundle):
        if view["stream_id"] != "action" or not isinstance(view["raw"], dict):
            continue
        for sample in view["samples"]:
            sample_id = sample["sample_id"]
            if ("finite.invalid_action", sample_id) in baseline_pairs:
                continue
            values = sample["values"]
            if not isinstance(values, list):
                continue
            for value_index, value in enumerate(values):
                number = _coerce_float(value)
                if number is not None and math.isfinite(number):
                    return sample["index"], value_index, sample_id
    return None


def _plan_truncated_action(bundle: dict, baseline_pairs: set[tuple[str, str]]) -> tuple[int, str] | None:
    for view in _stream_views(bundle):
        if view["stream_id"] != "action" or not isinstance(view["raw"], dict):
            continue
        raw = view["raw"]
        names = raw.get("names")
        units = raw.get("units")
        if isinstance(names, list):
            dimension = len(names)
        elif isinstance(units, list):
            dimension = len(units)
        else:
            continue
        if dimension < 1:
            continue
        for sample in view["samples"]:
            sample_id = sample["sample_id"]
            if ("schema.invalid_shape", sample_id) in baseline_pairs:
                continue
            values = sample["values"]
            if isinstance(values, list) and len(values) == dimension:
                return sample["index"], sample_id
    return None


def run_fault_suite(bundle: dict, config: dict | None = None) -> dict:
    """Run three independent controlled perturbations against one baseline.

    Each case validates a deep copy through the same :func:`validate_episode`,
    matches the expected code on the *injected* sample ID, and reports an honest
    ``skipped`` outcome when the bundle lacks a usable prerequisite. The input
    bundle is never mutated and no source files are read or written.
    """

    normalized = _normalize_config(config)
    if normalized.get("run_id"):
        suite_run_id = normalized["run_id"]
    else:
        marker_config = dict(normalized)
        marker_config["test_mode"] = "controlled_faults"
        suite_run_id = _derive_run_id(bundle, marker_config)

    baseline_report = validate_episode(
        copy.deepcopy(bundle),
        copy.deepcopy(config) if config is not None else None,
    )
    _, baseline_pairs = _fault_evidence(baseline_report)

    cases: list[dict] = []

    # 1. Duplicate a valid timestamp in original sample order.
    duplicate_plan = _plan_duplicate_timestamp(bundle, baseline_pairs)
    if duplicate_plan is None:
        cases.append(
            _skipped_fault_case(
                "duplicate-timestamp",
                "timing.non_monotonic",
                "no stream has an adjacent increasing finite timestamp pair that can be "
                "duplicated without reusing existing timing evidence",
            )
        )
    else:
        stream_id, sample_index, sample_id, previous_timestamp = duplicate_plan
        case_bundle = copy.deepcopy(bundle)
        try:
            case_bundle["streams"][stream_id]["samples"][sample_index]["t_s"] = previous_timestamp
            case_report = validate_episode(
                case_bundle,
                _fault_case_config(config, f"{suite_run_id}:duplicate-timestamp"),
            )
            error = None
        except Exception as exc:  # a failed execution is an error, not a detection
            case_report = None
            error = f"{type(exc).__name__}: {_safe_text(exc)}"
        cases.append(
            _fault_case_result(
                "duplicate-timestamp",
                "timing.non_monotonic",
                [sample_id],
                case_report,
                baseline_pairs,
                error,
            )
        )

    # 2. Replace a finite action value with wire null plus a NaN quality event.
    null_plan = _plan_wire_null_action(bundle, baseline_pairs)
    quality_events = bundle.get("quality_events") if isinstance(bundle, dict) else None
    if null_plan is None:
        cases.append(
            _skipped_fault_case(
                "wire-null-action",
                "finite.invalid_action",
                "no action sample has a finite value available to replace with a wire null",
            )
        )
    elif quality_events is not None and not isinstance(quality_events, list):
        cases.append(
            _skipped_fault_case(
                "wire-null-action",
                "finite.invalid_action",
                "quality_events is not a list, so a corresponding NaN event cannot be added",
            )
        )
    else:
        sample_index, value_index, sample_id = null_plan
        case_bundle = copy.deepcopy(bundle)
        try:
            if "quality_events" not in case_bundle or case_bundle.get("quality_events") is None:
                case_bundle["quality_events"] = []
            case_bundle["streams"]["action"]["samples"][sample_index]["values"][value_index] = None
            case_bundle["quality_events"].append(
                {
                    "stream": "action",
                    "sample_id": sample_id,
                    "field": f"values[{value_index}]",
                    "kind": "nonfinite",
                    "raw_value": "NaN",
                }
            )
            case_report = validate_episode(
                case_bundle,
                _fault_case_config(config, f"{suite_run_id}:wire-null-action"),
            )
            error = None
        except Exception as exc:
            case_report = None
            error = f"{type(exc).__name__}: {_safe_text(exc)}"
        cases.append(
            _fault_case_result(
                "wire-null-action",
                "finite.invalid_action",
                [sample_id],
                case_report,
                baseline_pairs,
                error,
            )
        )

    # 3. Truncate a compatible action vector by one channel.
    shape_plan = _plan_truncated_action(bundle, baseline_pairs)
    if shape_plan is None:
        cases.append(
            _skipped_fault_case(
                "truncated-action-vector",
                "schema.invalid_shape",
                "no action sample has a declared channel dimension and a compatible "
                "vector available to truncate",
            )
        )
    else:
        sample_index, sample_id = shape_plan
        case_bundle = copy.deepcopy(bundle)
        try:
            values = case_bundle["streams"]["action"]["samples"][sample_index]["values"]
            case_bundle["streams"]["action"]["samples"][sample_index]["values"] = values[:-1]
            case_report = validate_episode(
                case_bundle,
                _fault_case_config(config, f"{suite_run_id}:truncated-action-vector"),
            )
            error = None
        except Exception as exc:
            case_report = None
            error = f"{type(exc).__name__}: {_safe_text(exc)}"
        cases.append(
            _fault_case_result(
                "truncated-action-vector",
                "schema.invalid_shape",
                [sample_id],
                case_report,
                baseline_pairs,
                error,
            )
        )

    detected = sum(1 for case in cases if case["outcome"] == "detected")
    missed = sum(1 for case in cases if case["outcome"] == "missed")
    skipped = sum(1 for case in cases if case["outcome"] == "skipped")
    errors = sum(1 for case in cases if case["outcome"] == "error")
    summary = {
        "eligible": detected + missed,
        "detected": detected,
        "missed": missed,
        "skipped": skipped,
        "errors": errors,
    }

    episode_key = baseline_report.get("episode_key") if isinstance(baseline_report, dict) else None
    if not isinstance(episode_key, str):
        episode_key = None

    return _scrub_nonfinite(
        {
            "schema_version": FAULT_SUITE_SCHEMA_VERSION,
            "run_id": suite_run_id,
            "episode_key": episode_key,
            "test_mode": "controlled_faults",
            "baseline_report": baseline_report,
            "cases": cases,
            "summary": summary,
            "training_eligible": False,
        }
    )
