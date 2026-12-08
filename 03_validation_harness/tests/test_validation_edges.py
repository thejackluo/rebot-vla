"""Focused malformed-input and aggregate-contract regression tests.

These cases are independent of the CLI smoke and of the default harness. Each
test starts from a deep copy of the shared fixture and mutates only what it
needs, so a failure identifies one boundary condition.
"""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from data_checker.validation import validate_episode

FIXTURE_PATH = REPO / "docs" / "data" / "parallel-v1.fixture.json"


def _load_fixture():
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _check(report, check_id):
    return next(check for check in report["checks"] if check["check_id"] == check_id)


def _codes(check):
    return [finding["code"] for finding in check["findings"]]


class ValidationMalformedInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = _load_fixture()
        cls.bundle = cls.fixture["episode_bundle"]

    def assert_finite_report(self, bundle, config=None):
        report = validate_episode(bundle, config)
        json.dumps(report, allow_nan=False)
        self.assertNotIn(
            "error",
            [check["state"] for check in report["checks"]],
            report["errors"],
        )
        return report

    def test_envelope_and_stream_shape_variants_never_crash(self):
        variants = [
            None,
            [],
            "not-a-bundle",
            42,
            {**self.bundle, "streams": None},
            {**self.bundle, "streams": ["state", "action"]},
        ]
        for bundle in variants:
            with self.subTest(bundle=type(bundle).__name__):
                report = self.assert_finite_report(bundle)
                self.assertEqual(_check(report, "schema")["severity"], "fail")

        stream_variants = [None, "abc", [1, 2], 7]
        for value in stream_variants:
            bundle = copy.deepcopy(self.bundle)
            bundle["streams"]["state"] = value
            with self.subTest(stream=type(value).__name__):
                report = self.assert_finite_report(bundle)
                schema = _check(report, "schema")
                self.assertEqual(schema["severity"], "fail")
                self.assertIn("schema.invalid_shape", _codes(schema))

    def test_samples_wrong_type_and_non_dict_samples_never_crash(self):
        for value in (None, {}, "abc", 3):
            bundle = copy.deepcopy(self.bundle)
            bundle["streams"]["state"]["samples"] = value
            with self.subTest(samples=type(value).__name__):
                report = self.assert_finite_report(bundle)
                self.assertIn("schema.invalid_shape", _codes(_check(report, "schema")))

        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["state"]["samples"] = [1, "x", None, 3.5]
        report = self.assert_finite_report(bundle)
        schema = _check(report, "schema")
        self.assertEqual(schema["severity"], "fail")
        self.assertGreaterEqual(schema["metrics"]["invalid_shape_findings"], 4)

    def test_missing_sample_keys_and_wrong_values_types_are_reported(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["state"]["samples"] = [{"sample_id": "state-0"}] * 2
        report = self.assert_finite_report(bundle)
        schema = _check(report, "schema")
        self.assertIn("schema.missing_field", _codes(schema))
        self.assertNotEqual(report["integrity_status"], "pass")

        for value in (None, "123", {"a": 1}, 5.0, []):
            bundle = copy.deepcopy(self.bundle)
            bundle["streams"]["state"]["samples"][1]["values"] = value
            with self.subTest(values=type(value).__name__):
                report = self.assert_finite_report(bundle)
                self.assertIn(
                    "schema.invalid_shape", _codes(_check(report, "schema"))
                )

    def test_huge_integer_tokens_return_finite_reports(self):
        huge = 10**5000
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["state"]["samples"][0]["t_s"] = huge
        bundle["streams"]["state"]["samples"][1]["values"][0] = huge
        bundle["streams"]["state"]["samples"][2]["frame_index"] = huge
        bundle["streams"]["state"]["samples"][0]["sample_id"] = huge
        bundle["duration_s"] = huge
        bundle["fps"] = huge
        bundle["episode_index"] = huge

        first = self.assert_finite_report(bundle)
        second = self.assert_finite_report(copy.deepcopy(bundle))
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertEqual(first, second)
        self.assertIn("finite.invalid_state", _codes(_check(first, "finite")))
        self.assertIn("finite.invalid_timestamp", _codes(_check(first, "finite")))
        self.assertEqual(_check(first, "schema")["severity"], "fail")

    def test_huge_gap_factor_config_does_not_escape(self):
        report = self.assert_finite_report(self.bundle, {"gap_factor": 10**5000})
        timing = _check(report, "timing")
        self.assertEqual(timing["state"], "evaluated")
        self.assertEqual(timing["severity"], "pass")

    def test_non_dict_config_and_wrong_types_are_ignored_safely(self):
        for config in (None, [], "schema", 3, {"required_checks": {"schema": 1}}):
            with self.subTest(config=type(config).__name__):
                report = self.assert_finite_report(self.bundle, config)
                self.assertEqual(report["integrity_status"], "pass")

    def test_set_required_checks_is_order_independent(self):
        first = self.assert_finite_report(
            copy.deepcopy(self.bundle), {"required_checks": {"schema", "timing", "finite"}}
        )
        second = self.assert_finite_report(
            copy.deepcopy(self.bundle), {"required_checks": {"finite", "schema", "timing"}}
        )
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertEqual(first["coverage"]["required_checks"], ["finite", "schema", "timing"])
        self.assertEqual(first, second)

    def test_unknown_required_check_is_visible_and_blocks_complete_coverage(self):
        report = self.assert_finite_report(
            self.bundle,
            {"required_checks": ["schema", "finite", "timing", "not_a_check"]},
        )
        self.assertEqual(report["integrity_status"], "incomplete")
        self.assertFalse(report["coverage"]["complete"])
        self.assertEqual(report["coverage"]["unknown_required_checks"], ["not_a_check"])
        self.assertEqual(report["errors"][0]["code"], "config.unknown_required_check")
        self.assertEqual(report["errors"][0]["check_id"], "not_a_check")

    def test_duplicate_required_checks_are_deduplicated(self):
        report = self.assert_finite_report(
            self.bundle, {"required_checks": ["schema", "schema", "timing"]}
        )
        self.assertEqual(report["coverage"]["required_checks"], ["schema", "timing"])
        self.assertTrue(report["coverage"]["complete"])

    def test_duplicate_sample_ids_are_schema_findings_per_stream(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["state"]["samples"][2] = copy.deepcopy(
            bundle["streams"]["state"]["samples"][1]
        )
        report = self.assert_finite_report(bundle)
        schema = _check(report, "schema")
        self.assertEqual(schema["severity"], "fail")
        self.assertEqual(schema["metrics"]["duplicate_sample_ids"], 1)
        self.assertTrue(
            any("duplicate sample_id" in finding["message"] for finding in schema["findings"])
        )

        # The same opaque ID in two different streams is not a duplicate.
        bundle = copy.deepcopy(self.bundle)
        for sample in bundle["streams"]["action"]["samples"]:
            sample["sample_id"] = sample["sample_id"].replace("action", "state")
        report = self.assert_finite_report(bundle)
        self.assertEqual(_check(report, "schema")["severity"], "pass")

    def test_camera_field_types_and_enums_are_schema_findings(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["cameras"] = [
            {
                "camera_id": 3,
                "media_id": "",
                "segment_start_s": "start",
                "segment_end_s": -1,
                "availability": ["available"],
                "mapping": {"verified": True},
                "width": "wide",
                "height": 0,
                "fps": "fast",
                "has_audio": "no",
            }
        ]
        report = self.assert_finite_report(bundle)
        schema = _check(report, "schema")
        self.assertEqual(schema["severity"], "fail")
        self.assertGreaterEqual(schema["metrics"]["invalid_shape_findings"], 8)
        # Media presence must stay declaration-only and must not crash on the
        # malformed descriptor.
        media = _check(report, "media_presence")
        self.assertIn(media["state"], ("skipped", "evaluated"))

    def test_camera_has_audio_accepts_boolean_or_null(self):
        for value in (None, False, True):
            bundle = copy.deepcopy(self.bundle)
            bundle["cameras"][0]["has_audio"] = value
            with self.subTest(has_audio=value):
                report = self.assert_finite_report(bundle)
                schema = _check(report, "schema")
                self.assertEqual(schema["severity"], "pass")
                self.assertEqual(schema["metrics"]["invalid_shape_findings"], 0)

        for value in ("no", 0, 1, [], {"known": False}):
            bundle = copy.deepcopy(self.bundle)
            bundle["cameras"][0]["has_audio"] = value
            with self.subTest(has_audio=repr(value)):
                report = self.assert_finite_report(bundle)
                schema = _check(report, "schema")
                self.assertEqual(schema["severity"], "fail")
                self.assertIn("schema.invalid_shape", _codes(schema))
                self.assertTrue(
                    any("has_audio" in finding["message"] for finding in schema["findings"])
                )

    def test_malformed_quality_events_are_schema_findings(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["quality_events"] = [
            None,
            3,
            "event",
            {"stream": "state"},
            {
                "stream": "state",
                "sample_id": "state-0",
                "field": "values[0]",
                "kind": "nonfinite",
                "raw_value": {"nested": "object"},
            },
        ]
        report = self.assert_finite_report(bundle)
        schema = _check(report, "schema")
        self.assertEqual(schema["severity"], "fail")
        self.assertEqual(schema["metrics"]["malformed_quality_events"], 5)

    def test_episode_key_non_string_is_flagged_and_not_echoed(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["episode_key"] = 5
        report = self.assert_finite_report(bundle)
        self.assertIsNone(report["episode_key"])
        self.assertIn(
            "schema.invalid_shape", _codes(_check(report, "schema"))
        )


class ValidationAggregateContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = _load_fixture()
        cls.bundle = cls.fixture["episode_bundle"]

    def test_physical_checks_are_skipped_with_null_severity(self):
        report = validate_episode(copy.deepcopy(self.bundle))
        for check_id in ("joint_limits", "motion", "tracking"):
            check = _check(report, check_id)
            self.assertEqual(check["state"], "skipped")
            self.assertIsNone(check["severity"])
            self.assertIn("prerequisite.missing_profile", _codes(check))
        self.assertNotIn("joint_limits", report["coverage"]["evaluated"])

    def test_required_physical_check_makes_aggregate_incomplete(self):
        report = validate_episode(
            copy.deepcopy(self.bundle),
            {"required_checks": ["schema", "finite", "timing", "joint_limits"]},
        )
        self.assertEqual(report["integrity_status"], "incomplete")
        self.assertFalse(report["coverage"]["complete"])
        joint_limits = _check(report, "joint_limits")
        self.assertTrue(joint_limits["required"])
        self.assertIsNone(joint_limits["severity"])

    def test_missing_media_and_unknown_media_are_different(self):
        missing = copy.deepcopy(self.bundle)
        missing["cameras"][0]["availability"] = "missing"
        missing_report = validate_episode(missing)
        self.assertEqual(_check(missing_report, "media_presence")["severity"], "fail")
        self.assertIn("media.missing", _codes(_check(missing_report, "media_presence")))

        unknown = copy.deepcopy(self.bundle)
        unknown_report = validate_episode(unknown)
        media = _check(unknown_report, "media_presence")
        self.assertEqual(media["state"], "skipped")
        self.assertIsNone(media["severity"])
        self.assertIn("prerequisite.media_unknown", _codes(media))

    def test_outcome_is_preserved_when_integrity_fails(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["outcome"] = "success"
        bundle["streams"]["state"]["samples"] = []
        report = validate_episode(bundle)
        self.assertEqual(report["integrity_status"], "fail")
        self.assertEqual(report["outcome"], "success")
        self.assertEqual(report["training_eligibility"], "undecided")

    def test_non_finite_report_is_byte_identical_across_calls(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["action"]["samples"][0]["values"][0] = float("nan")
        bundle["streams"]["state"]["samples"][1]["t_s"] = float("-inf")
        first = validate_episode(bundle)
        second = validate_episode(copy.deepcopy(bundle))
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertEqual(
            json.dumps(first, sort_keys=True, allow_nan=False),
            json.dumps(second, sort_keys=True, allow_nan=False),
        )


if __name__ == "__main__":
    unittest.main()
