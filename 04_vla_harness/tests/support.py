"""Shared immutable-fixture helpers for the Milestone 4 test suite."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_PATH = REPO_ROOT / "docs" / "data" / "parallel-v1.fixture.json"


def load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def fixture_bundle() -> dict[str, Any]:
    return copy.deepcopy(load_fixture()["episode_bundle"])


def approved_annotations() -> list[dict[str, Any]]:
    return [copy.deepcopy(load_fixture()["approved_annotation"])]


def harness_request(**overrides: Any) -> dict[str, Any]:
    request = copy.deepcopy(load_fixture()["harness_request"])
    request.update(copy.deepcopy(overrides))
    return request


def valid_profile() -> dict[str, Any]:
    return copy.deepcopy(load_fixture()["fixture_action_profile_example"])


def assert_json_finite(testcase: Any, value: Any) -> None:
    """Assert that a result can be serialized under strict JSON rules."""

    testcase.assertIsInstance(
        json.dumps(value, allow_nan=False, ensure_ascii=False), str
    )
