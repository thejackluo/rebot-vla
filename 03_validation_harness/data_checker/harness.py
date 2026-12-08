"""Deterministic defect/control fixtures and a small expected/observed report.

The report keeps defect detection, misses, execution errors, and control false
alarms in separate counters. It is deliberately not a percentage score: a
control false alarm and an injected-defect miss answer different questions.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

from .validation import validate_episode

HARNESS_SCHEMA_VERSION = "rebot.validation-harness/1"


def _copy(bundle: dict) -> dict:
    return copy.deepcopy(bundle)


def _case(
    case_id: str,
    category: str,
    description: str,
    bundle: dict,
    expected_codes: tuple[str, ...] = (),
) -> dict:
    return {
        "case_id": case_id,
        "category": category,
        "description": description,
        "bundle": bundle,
        "expected_codes": list(expected_codes),
    }


def make_default_cases(base_bundle: dict) -> list[dict]:
    """Return deterministic cases built from one healthy base bundle."""

    cases: list[dict] = []

    cases.append(
        _case(
            "control-healthy",
            "control",
            "Shared four-sample fixture; unknown outcome and unknown camera mapping must pass integrity.",
            _copy(base_bundle),
        )
    )

    short = _copy(base_bundle)
    short["duration_s"] = 0.002
    cases.append(
        _case(
            "control-short-duration",
            "control",
            "Four valid samples over a very short declared duration are not a default failure.",
            short,
        )
    )

    one = _copy(base_bundle)
    for stream in one["streams"].values():
        stream["samples"] = stream["samples"][:1]
    cases.append(
        _case(
            "control-one-sample",
            "control",
            "One sample cannot establish timing; required coverage is incomplete rather than crashing.",
            one,
        )
    )

    empty_streams = _copy(base_bundle)
    empty_streams["streams"] = {}
    empty_streams["capabilities"] = {
        "video": "missing",
        "state": "missing",
        "action": "missing",
        "tracking": "unknown",
        "calibration": "unknown",
    }
    empty_streams["cameras"] = []
    cases.append(
        _case(
            "control-no-numeric-streams",
            "control",
            "No numeric streams: finite/timing are skipped and the aggregate is incomplete.",
            empty_streams,
        )
    )

    nan_action = _copy(base_bundle)
    nan_action["streams"]["action"]["samples"][0]["values"][0] = float("nan")
    cases.append(
        _case(
            "defect-nan-action",
            "defect",
            "Direct NaN in an action command.",
            nan_action,
            ("finite.invalid_action",),
        )
    )

    inf_state = _copy(base_bundle)
    inf_state["streams"]["state"]["samples"][1]["values"][1] = float("inf")
    cases.append(
        _case(
            "defect-inf-state",
            "defect",
            "Direct infinity in measured state.",
            inf_state,
            ("finite.invalid_state",),
        )
    )

    nan_timestamp = _copy(base_bundle)
    nan_timestamp["streams"]["action"]["samples"][0]["t_s"] = float("nan")
    cases.append(
        _case(
            "defect-nan-timestamp",
            "defect",
            "Direct NaN timestamp must fail finite and block dependent timing.",
            nan_timestamp,
            ("finite.invalid_timestamp",),
        )
    )

    wire_null = _copy(base_bundle)
    wire_null["streams"]["action"]["samples"][1]["values"][0] = None
    wire_null["quality_events"].append(
        {
            "stream": "action",
            "sample_id": "action-1",
            "field": "values[0]",
            "kind": "nonfinite",
            "raw_value": "NaN",
        }
    )
    cases.append(
        _case(
            "defect-wire-null-quality-event",
            "defect",
            "Wire representation of an invalid source token (null plus quality event).",
            wire_null,
            ("finite.invalid_action",),
        )
    )

    shape = _copy(base_bundle)
    shape["streams"]["action"]["samples"][1]["values"] = shape["streams"]["action"]["samples"][1][
        "values"
    ][:-1]
    cases.append(
        _case(
            "defect-shape-mismatch",
            "defect",
            "Action row dimension differs from the declared channel dimension.",
            shape,
            ("schema.invalid_shape",),
        )
    )

    ragged = _copy(base_bundle)
    ragged["streams"]["state"]["samples"][2]["values"] = ragged["streams"]["state"]["samples"][2][
        "values"
    ][:2]
    cases.append(
        _case(
            "defect-ragged-rows",
            "defect",
            "Ragged state rows are retained for diagnosis.",
            ragged,
            ("schema.invalid_shape",),
        )
    )

    empty = _copy(base_bundle)
    empty["streams"]["state"]["samples"] = []
    cases.append(
        _case(
            "defect-empty-stream",
            "defect",
            "A declared present stream with no samples.",
            empty,
            ("schema.empty_stream",),
        )
    )

    duplicate = _copy(base_bundle)
    duplicate["streams"]["state"]["samples"][3]["t_s"] = 0.1
    cases.append(
        _case(
            "defect-duplicate-timestamp",
            "defect",
            "Duplicate timestamp in original sample order.",
            duplicate,
            ("timing.non_monotonic",),
        )
    )

    backward = _copy(base_bundle)
    backward["streams"]["state"]["samples"][2]["t_s"] = 0.05
    cases.append(
        _case(
            "defect-backward-timestamp",
            "defect",
            "Backward timestamp in original sample order.",
            backward,
            ("timing.non_monotonic",),
        )
    )

    gap = _copy(base_bundle)
    gap["streams"]["action"]["samples"][3]["t_s"] = 0.5
    cases.append(
        _case(
            "defect-timestamp-gap",
            "defect",
            "Observed timestamp gap above the 1.5x declared interval.",
            gap,
            ("timing.timestamp_gap",),
        )
    )

    frame_gap = _copy(base_bundle)
    frame_gap["streams"]["state"]["samples"][3]["frame_index"] = 7
    cases.append(
        _case(
            "defect-frame-index-gap",
            "defect",
            "Non-consecutive frame index in original sample order.",
            frame_gap,
            ("timing.frame_index_gap",),
        )
    )

    missing_action = _copy(base_bundle)
    missing_action["streams"].pop("action")
    cases.append(
        _case(
            "defect-missing-action-stream",
            "defect",
            "Capabilities declare action available but the stream is absent.",
            missing_action,
            ("schema.missing_field",),
        )
    )

    missing_camera = _copy(base_bundle)
    missing_camera["cameras"][0]["availability"] = "missing"
    cases.append(
        _case(
            "defect-missing-camera",
            "defect",
            "A declared camera is explicitly missing.",
            missing_camera,
            ("media.missing",),
        )
    )

    all_invalid = _copy(base_bundle)
    all_invalid["streams"]["action"]["samples"] = [
        {
            "sample_id": f"action-{index}",
            "frame_index": index,
            "t_s": float(index) / 10.0,
            "values": [None, None, None],
            "source_ref": {"file_id": "table-0", "row": index},
        }
        for index in range(4)
    ]
    cases.append(
        _case(
            "defect-all-invalid-action",
            "defect",
            "All action values are invalid; no statistics may crash or silently repair them.",
            all_invalid,
            ("finite.invalid_action",),
        )
    )

    return cases


def _expected_checks(codes: list[str]) -> set[str]:
    return {code.split(".", 1)[0] for code in codes if "." in code}


def _evaluated_finding_codes(report: dict) -> list[str]:
    codes: list[str] = []
    for check in report.get("checks", []):
        if check.get("state") != "evaluated":
            continue
        for finding in check.get("findings", []):
            code = finding.get("code")
            if isinstance(code, str):
                codes.append(code)
    return codes


def evaluate_cases(
    cases: list[dict],
    validator: Callable[[dict, dict | None], dict] | None = None,
) -> dict:
    """Run cases and return a structured expected/observed report."""

    validate = validator or validate_episode
    results: list[dict] = []
    detection_by_check: dict[str, dict[str, int]] = {}
    false_alarms_by_check: dict[str, int] = {}

    defect_cases = 0
    control_cases = 0
    eligible_defects = 0
    detections = 0
    misses = 0
    execution_errors = 0
    control_false_alarms = 0

    for case in cases:
        case_id = case.get("case_id", "unnamed")
        category = case.get("category", "defect")
        expected = [code for code in case.get("expected_codes", []) if isinstance(code, str)]
        expected_checks = _expected_checks(expected)
        if category == "control":
            control_cases += 1
        else:
            defect_cases += 1

        error: str | None = None
        report: dict | None = None
        try:
            report = validate(
                copy.deepcopy(case.get("bundle", {})),
                copy.deepcopy(case.get("config")),
            )
        except Exception as exc:  # execution error, not a detection
            error = f"{type(exc).__name__}: {exc}"
            execution_errors += 1

        observed_codes: list[str] = []
        missing_codes: list[str] = []
        false_alarm_codes: list[str] = []
        integrity_status: str | None = None
        if report is not None:
            integrity_status = report.get("integrity_status")
            observed_codes = sorted(
                {
                    finding.get("code")
                    for check in report.get("checks", [])
                    for finding in check.get("findings", [])
                    if isinstance(finding.get("code"), str)
                }
            )
            missing_codes = [code for code in expected if code not in observed_codes]

            if category == "control":
                for check in report.get("checks", []):
                    if check.get("state") == "evaluated" and check.get("severity") in ("warn", "fail"):
                        check_id = str(check.get("check_id"))
                        false_alarms_by_check[check_id] = false_alarms_by_check.get(check_id, 0) + 1
                false_alarm_codes = [
                    code
                    for code in _evaluated_finding_codes(report)
                    if not code.startswith("prerequisite.")
                ]
                if integrity_status in ("warn", "fail"):
                    control_false_alarms += 1
                elif false_alarm_codes:
                    control_false_alarms += 1
            elif category == "defect" and error is None:
                eligible_defects += 1
                if missing_codes:
                    misses += 1
                else:
                    detections += 1
                for check_id in expected_checks:
                    bucket = detection_by_check.setdefault(
                        check_id,
                        {"eligible": 0, "detected": 0, "missed": 0, "errors": 0},
                    )
                    bucket["eligible"] += 1
                    if missing_codes:
                        bucket["missed"] += 1
                    else:
                        bucket["detected"] += 1

        if category == "defect" and error is not None:
            for check_id in expected_checks:
                bucket = detection_by_check.setdefault(
                    check_id,
                    {"eligible": 0, "detected": 0, "missed": 0, "errors": 0},
                )
                bucket["errors"] += 1

        results.append(
            {
                "case_id": case_id,
                "category": category,
                "description": case.get("description"),
                "expected_codes": expected,
                "observed_codes": observed_codes,
                "missing_codes": missing_codes,
                "false_alarm_codes": false_alarm_codes,
                "integrity_status": integrity_status,
                "execution_error": error,
            }
        )

    return {
        "schema_version": HARNESS_SCHEMA_VERSION,
        "cases_total": len(cases),
        "defect_cases": defect_cases,
        "control_cases": control_cases,
        "eligible_defect_cases": eligible_defects,
        "detections": detections,
        "misses": misses,
        "execution_errors": execution_errors,
        "control_false_alarms": control_false_alarms,
        "detection_by_check": detection_by_check,
        "control_false_alarms_by_check": false_alarms_by_check,
        "results": results,
    }


def write_harness_report(report: dict, path: str | Path) -> None:
    """Write a JSON-finite harness report without touching source fixtures."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def json_finite(value: Any) -> bool:
    """Return True when ``value`` can be serialized without NaN/inf."""

    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        return False
    return True
