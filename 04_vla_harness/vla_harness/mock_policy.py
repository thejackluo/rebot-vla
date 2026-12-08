"""Explicit fixture action-profile validation and mock action construction.

The first release has no policy model.  An action exists only when the caller
supplies an explicitly declared fixture profile.  Validation rejects malformed,
non-finite, unit-incompatible, and out-of-range values by name; it never
clamps, repairs, converts, or invents a zero vector.
"""

from __future__ import annotations

import math
from typing import Any

MOCK_PROFILE_KEYS = frozenset(
    {"fixture", "representation", "names", "units", "bounds", "values", "gripper"}
)
MOCK_GRIPPER_KEYS = frozenset({"kind", "unit", "value", "bounds"})
MOCK_UNITS = frozenset({"rad", "deg"})


def _reason(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _parse_bounds(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    lower = _finite_number(value[0])
    upper = _finite_number(value[1])
    if lower is None or upper is None or lower > upper:
        return None
    return lower, upper


def skipped_action_validation() -> dict[str, Any]:
    """Validation result for a request with no fixture action profile."""

    return {
        "state": "skipped",
        "reasons": [
            _reason(
                "fixture_action_profile_absent",
                (
                    "No explicit fixture_action_profile was supplied; no mock "
                    "action was generated."
                ),
            )
        ],
    }


def validate_mock_action(profile: Any) -> dict[str, Any]:
    """Validate an explicit fixture action profile.

    Returns ``{"state": "valid"|"rejected", "reasons": [...]}``.  A rejected
    profile is a verdict about a well-formed run request, not a domain error.
    """

    reasons: list[dict[str, str]] = []

    if not isinstance(profile, dict):
        return {
            "state": "rejected",
            "reasons": [_reason("profile_not_object", "fixture_action_profile must be an object.")],
        }

    if profile.get("fixture") is not True:
        reasons.append(
            _reason(
                "profile_not_fixture",
                "fixture_action_profile must declare fixture=true.",
            )
        )
    if profile.get("representation") != "joint_position":
        reasons.append(
            _reason(
                "unsupported_representation",
                "Only representation='joint_position' is declared for fixture actions.",
            )
        )
    for key in sorted(set(profile) - MOCK_PROFILE_KEYS):
        reasons.append(
            _reason(
                "unknown_profile_key",
                f"fixture_action_profile contains undeclared key {key!r}.",
            )
        )

    names = profile.get("names")
    names_valid = isinstance(names, list) and bool(names) and all(
        _is_nonempty_string(name) for name in names
    )
    if not names_valid:
        reasons.append(
            _reason("invalid_names", "names must be a nonempty list of channel names.")
        )
        channel_count = None
    else:
        channel_count = len(names)
        if len(set(names)) != len(names):
            reasons.append(_reason("duplicate_channel_name", "names must be unique."))

    units = profile.get("units")
    if not isinstance(units, list) or not units:
        reasons.append(
            _reason("invalid_units", "units must be a nonempty per-channel list.")
        )
    else:
        for index, unit in enumerate(units):
            if unit not in MOCK_UNITS:
                reasons.append(
                    _reason(
                        "unsupported_unit",
                        (
                            f"units[{index}] must be 'rad' or 'deg'; "
                            "no conversion is performed."
                        ),
                    )
                )
        if channel_count is not None and len(units) != channel_count:
            reasons.append(
                _reason(
                    "units_length_mismatch",
                    "units length must match names length.",
                )
            )

    bounds = profile.get("bounds")
    parsed_bounds: list[tuple[float, float] | None] = []
    if not isinstance(bounds, list) or not bounds:
        reasons.append(
            _reason("invalid_bounds", "bounds must be a nonempty per-channel list.")
        )
    else:
        for index, bound in enumerate(bounds):
            parsed = _parse_bounds(bound)
            parsed_bounds.append(parsed)
            if parsed is None:
                reasons.append(
                    _reason(
                        "invalid_bounds",
                        (
                            f"bounds[{index}] must be a finite [lower, upper] pair "
                            "with lower <= upper."
                        ),
                    )
                )
        if channel_count is not None and len(bounds) != channel_count:
            reasons.append(
                _reason(
                    "bounds_length_mismatch",
                    "bounds length must match names length.",
                )
            )

    values = profile.get("values")
    parsed_values: list[float | None] = []
    if not isinstance(values, list):
        reasons.append(_reason("invalid_values", "values must be a list."))
    else:
        for index, value in enumerate(values):
            parsed = _finite_number(value)
            parsed_values.append(parsed)
            if parsed is None:
                reasons.append(
                    _reason(
                        "non_finite_value",
                        f"values[{index}] must be a finite numeric value.",
                    )
                )
        if channel_count is not None and len(values) != channel_count:
            reasons.append(
                _reason(
                    "values_length_mismatch",
                    "values length must match names length.",
                )
            )

    if (
        channel_count is not None
        and len(parsed_bounds) == channel_count
        and len(parsed_values) == channel_count
    ):
        for index, (parsed_value, parsed_bound) in enumerate(
            zip(parsed_values, parsed_bounds)
        ):
            if parsed_value is None or parsed_bound is None:
                continue
            lower, upper = parsed_bound
            if parsed_value < lower or parsed_value > upper:
                reasons.append(
                    _reason(
                        "value_out_of_bounds",
                        f"values[{index}] is outside its declared bounds.",
                    )
                )

    gripper = profile.get("gripper")
    if not isinstance(gripper, dict):
        reasons.append(
            _reason(
                "invalid_gripper",
                "gripper must be a separate object with kind, unit, value, and bounds.",
            )
        )
    else:
        for key in sorted(set(gripper) - MOCK_GRIPPER_KEYS):
            reasons.append(
                _reason(
                    "unknown_gripper_key",
                    f"gripper contains undeclared key {key!r}.",
                )
            )
        if gripper.get("kind") != "gap":
            reasons.append(
                _reason(
                    "unsupported_gripper_kind",
                    "gripper.kind must be 'gap'.",
                )
            )
        if gripper.get("unit") != "m":
            reasons.append(
                _reason(
                    "unsupported_gripper_unit",
                    "gripper.unit must be 'm'; no conversion is performed.",
                )
            )
        gripper_value = _finite_number(gripper.get("value"))
        if gripper_value is None:
            reasons.append(
                _reason(
                    "non_finite_gripper_value",
                    "gripper.value must be a finite numeric value.",
                )
            )
        gripper_bounds = _parse_bounds(gripper.get("bounds"))
        if gripper_bounds is None:
            reasons.append(
                _reason(
                    "invalid_gripper_bounds",
                    "gripper.bounds must be a finite [lower, upper] pair with lower <= upper.",
                )
            )
        elif gripper_value is not None:
            lower, upper = gripper_bounds
            if gripper_value < lower or gripper_value > upper:
                reasons.append(
                    _reason(
                        "gripper_value_out_of_bounds",
                        "gripper.value is outside its declared bounds.",
                    )
                )

    return {
        "state": "valid" if not reasons else "rejected",
        "reasons": reasons,
    }


def accepted_mock_action(profile: dict[str, Any]) -> dict[str, Any]:
    """Return a clean copy of a profile that passed validation.

    Only declared fields are copied so unrelated/non-finite extras cannot leak
    into output evidence.  The result remains an unmistakable fixture record.
    """

    return {
        "fixture": True,
        "representation": profile["representation"],
        "names": list(profile["names"]),
        "units": list(profile["units"]),
        "bounds": [list(bound) for bound in profile["bounds"]],
        "values": list(profile["values"]),
        "gripper": {
            "kind": profile["gripper"]["kind"],
            "unit": profile["gripper"]["unit"],
            "value": profile["gripper"]["value"],
            "bounds": list(profile["gripper"]["bounds"]),
        },
    }
