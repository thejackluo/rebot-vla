"""Explicit fixture action-profile validation tests."""

from __future__ import annotations

import copy
import math
import unittest

from tests.support import (
    approved_annotations,
    assert_json_finite,
    fixture_bundle,
    harness_request,
    valid_profile,
)
from vla_harness.mock_policy import validate_mock_action
from vla_harness.service import run_harness


class MockActionValidationTests(unittest.TestCase):
    def run_profile(self, profile: object):
        request = harness_request(fixture_action_profile=profile)
        return request, run_harness(request, fixture_bundle(), approved_annotations())

    def assert_rejected(self, code: str, mutate) -> dict:
        profile = valid_profile()
        mutate(profile)
        _, result = self.run_profile(profile)

        self.assertEqual(result["action_validation"]["state"], "rejected")
        self.assertIn(
            code,
            {reason["code"] for reason in result["action_validation"]["reasons"]},
        )
        self.assertIsNone(result["mock_action"])
        self.assertIs(result["execution_allowed"], False)
        self.assertEqual(result["plan"]["status"], "needs_grounding")
        self.assertTrue(result["blockers"])
        assert_json_finite(self, result)
        for reason in result["action_validation"]["reasons"]:
            self.assertIsInstance(reason["code"], str)
            self.assertIsInstance(reason["message"], str)
            self.assertNotIn("nan", reason["message"].lower())
            self.assertNotIn("infinity", reason["message"].lower())
        return result

    def test_absent_profile_skips_validation_and_invents_no_action(self) -> None:
        result = run_harness(
            harness_request(), fixture_bundle(), approved_annotations()
        )
        self.assertEqual(result["action_validation"]["state"], "skipped")
        self.assertEqual(
            [reason["code"] for reason in result["action_validation"]["reasons"]],
            ["fixture_action_profile_absent"],
        )
        self.assertIsNone(result["mock_action"])
        self.assertIs(result["execution_allowed"], False)
        assert_json_finite(self, result)

    def test_explicit_null_profile_is_treated_as_absent(self) -> None:
        result = run_harness(
            harness_request(fixture_action_profile=None),
            fixture_bundle(),
            approved_annotations(),
        )
        self.assertEqual(result["action_validation"]["state"], "skipped")
        self.assertIsNone(result["mock_action"])

    def test_valid_fixture_profile_is_copied_without_clearing_grounding(self) -> None:
        profile = valid_profile()
        request, result = self.run_profile(profile)

        self.assertEqual(result["action_validation"], {"state": "valid", "reasons": []})
        self.assertEqual(result["mock_action"], profile)
        self.assertIsNot(result["mock_action"], profile)
        self.assertEqual(result["plan"]["status"], "needs_grounding")
        self.assertTrue(result["blockers"])
        self.assertIs(result["execution_allowed"], False)
        assert_json_finite(self, result)

        result["mock_action"]["values"][0] = 99.0
        self.assertEqual(request["fixture_action_profile"], profile)

    def test_direct_validator_agrees_with_service(self) -> None:
        profile = valid_profile()
        _, result = self.run_profile(profile)
        self.assertEqual(validate_mock_action(profile), result["action_validation"])

    def test_non_finite_value_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["values"][0] = float("nan")

        self.assert_rejected("non_finite_value", mutate)

    def test_infinite_value_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["values"][1] = float("inf")

        self.assert_rejected("non_finite_value", mutate)

    def test_boolean_value_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["values"][0] = True

        self.assert_rejected("non_finite_value", mutate)

    def test_value_out_of_bounds_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["values"][0] = 1.5

        self.assert_rejected("value_out_of_bounds", mutate)

    def test_value_length_mismatch_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            del profile["values"][1]

        self.assert_rejected("values_length_mismatch", mutate)

    def test_unit_length_mismatch_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            del profile["units"][1]

        self.assert_rejected("units_length_mismatch", mutate)

    def test_bounds_length_mismatch_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            del profile["bounds"][1]

        self.assert_rejected("bounds_length_mismatch", mutate)

    def test_unknown_unit_rejected_without_conversion(self) -> None:
        def mutate(profile: dict) -> None:
            profile["units"][1] = "m"

        self.assert_rejected("unsupported_unit", mutate)

    def test_mixed_rad_and_deg_units_are_allowed(self) -> None:
        profile = valid_profile()
        profile["units"] = ["rad", "deg"]
        profile["values"] = [0.1, 0.2]
        _, result = self.run_profile(profile)
        self.assertEqual(result["action_validation"]["state"], "valid")

    def test_duplicate_channel_name_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["names"][1] = profile["names"][0]

        self.assert_rejected("duplicate_channel_name", mutate)

    def test_empty_names_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["names"] = []

        self.assert_rejected("invalid_names", mutate)

    def test_missing_fixture_flag_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            del profile["fixture"]

        self.assert_rejected("profile_not_fixture", mutate)

    def test_false_fixture_flag_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["fixture"] = False

        self.assert_rejected("profile_not_fixture", mutate)

    def test_unsupported_representation_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["representation"] = "cartesian_delta"

        self.assert_rejected("unsupported_representation", mutate)

    def test_inverted_bounds_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["bounds"][0] = [1.0, -1.0]

        self.assert_rejected("invalid_bounds", mutate)

    def test_non_finite_bounds_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["bounds"][0] = [-math.inf, 1.0]

        self.assert_rejected("invalid_bounds", mutate)

    def test_malformed_bounds_pair_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["bounds"][0] = [1.0]

        self.assert_rejected("invalid_bounds", mutate)

    def test_missing_gripper_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            del profile["gripper"]

        self.assert_rejected("invalid_gripper", mutate)

    def test_unsupported_gripper_kind_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["gripper"]["kind"] = "torque"

        self.assert_rejected("unsupported_gripper_kind", mutate)

    def test_unsupported_gripper_unit_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["gripper"]["unit"] = "rad"

        self.assert_rejected("unsupported_gripper_unit", mutate)

    def test_non_finite_gripper_value_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["gripper"]["value"] = float("nan")

        self.assert_rejected("non_finite_gripper_value", mutate)

    def test_gripper_value_out_of_bounds_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["gripper"]["value"] = 0.5

        self.assert_rejected("gripper_value_out_of_bounds", mutate)

    def test_invalid_gripper_bounds_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["gripper"]["bounds"] = [0.1, 0.0]

        self.assert_rejected("invalid_gripper_bounds", mutate)

    def test_unknown_profile_key_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["extra"] = 1.0

        self.assert_rejected("unknown_profile_key", mutate)

    def test_unknown_gripper_key_rejected(self) -> None:
        def mutate(profile: dict) -> None:
            profile["gripper"]["torque"] = 1.0

        self.assert_rejected("unknown_gripper_key", mutate)

    def test_non_object_profile_rejected_as_valid_run(self) -> None:
        _, result = self.run_profile("not-a-profile")
        self.assertEqual(result["action_validation"]["state"], "rejected")
        self.assertEqual(
            [reason["code"] for reason in result["action_validation"]["reasons"]],
            ["profile_not_object"],
        )
        self.assertIsNone(result["mock_action"])
        self.assertIs(result["execution_allowed"], False)
        assert_json_finite(self, result)

    def test_rejected_profile_does_not_mutate_input(self) -> None:
        profile = valid_profile()
        profile["values"][0] = 2.0
        request = harness_request(fixture_action_profile=profile)
        before = copy.deepcopy(request)
        result = run_harness(request, fixture_bundle(), approved_annotations())
        self.assertEqual(result["action_validation"]["state"], "rejected")
        self.assertEqual(request, before)

    def test_rejected_profile_is_deterministic(self) -> None:
        profile = valid_profile()
        profile["values"][0] = 2.0
        first = run_harness(
            harness_request(fixture_action_profile=copy.deepcopy(profile)),
            fixture_bundle(),
            approved_annotations(),
        )
        second = run_harness(
            harness_request(fixture_action_profile=copy.deepcopy(profile)),
            fixture_bundle(),
            approved_annotations(),
        )
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
