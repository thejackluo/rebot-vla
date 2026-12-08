"""Controlled fault-suite regressions.

The suite is an injected-copy experiment: baseline plus three independent
perturbations, all through the same validator. Detection requires the expected
code to be attached to the injected sample, not merely present from some other
pre-existing finding.
"""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from data_checker.validation import run_fault_suite, validate_episode

FIXTURE_PATH = REPO / "docs" / "data" / "parallel-v1.fixture.json"
EXPECTED_CASES = {
    ("duplicate-timestamp", "timing.non_monotonic"),
    ("wire-null-action", "finite.invalid_action"),
    ("truncated-action-vector", "schema.invalid_shape"),
}


class FaultSuiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        cls.bundle = fixture["episode_bundle"]

    def test_shared_fixture_detects_all_three_controlled_faults(self):
        bundle = copy.deepcopy(self.bundle)
        before = copy.deepcopy(bundle)
        result = run_fault_suite(bundle)

        self.assertEqual(result["schema_version"], "rebot.fault-suite/1")
        self.assertEqual(result["test_mode"], "controlled_faults")
        self.assertFalse(result["training_eligible"])
        self.assertEqual(result["episode_key"], "ep-fixture-000")
        self.assertIsInstance(result["run_id"], str)
        self.assertEqual(
            result["summary"],
            {"eligible": 3, "detected": 3, "missed": 0, "skipped": 0, "errors": 0},
        )
        self.assertEqual(len(result["cases"]), 3)
        self.assertEqual(bundle, before)
        json.dumps(result, allow_nan=False)

        self.assertEqual(
            {(case["case_id"], case["expected_code"]) for case in result["cases"]},
            EXPECTED_CASES,
        )
        for case in result["cases"]:
            with self.subTest(case=case["case_id"]):
                self.assertEqual(case["outcome"], "detected")
                self.assertIn(case["expected_code"], case["observed_codes"])
                self.assertTrue(case["injected_sample_ids"])
                self.assertIsInstance(case["report"], dict)
                self.assertTrue(case["reason"])

        baseline_checks = {
            check["check_id"]: check["state"] for check in result["baseline_report"]["checks"]
        }
        self.assertEqual(baseline_checks["schema"], "evaluated")
        self.assertEqual(baseline_checks["finite"], "evaluated")
        self.assertEqual(baseline_checks["timing"], "evaluated")

    def test_fault_suite_is_deterministic(self):
        first = run_fault_suite(copy.deepcopy(self.bundle))
        second = run_fault_suite(copy.deepcopy(self.bundle))
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertEqual(first, second)
        self.assertEqual(
            json.dumps(first, sort_keys=True, allow_nan=False),
            json.dumps(second, sort_keys=True, allow_nan=False),
        )

    def test_explicit_run_id_preserves_baseline_and_separates_case_reports(self):
        config = {
            "run_id": "suite-explicit",
            "required_checks": ["schema", "finite", "timing"],
            "gap_factor": 1.5,
        }
        result = run_fault_suite(copy.deepcopy(self.bundle), config)
        self.assertEqual(result["run_id"], "suite-explicit")
        self.assertEqual(
            result["baseline_report"],
            validate_episode(copy.deepcopy(self.bundle), copy.deepcopy(config)),
        )
        case_run_ids = [case["report"]["run_id"] for case in result["cases"]]
        self.assertEqual(len(set(case_run_ids)), 3)
        self.assertEqual(
            case_run_ids,
            [
                "suite-explicit:duplicate-timestamp",
                "suite-explicit:wire-null-action",
                "suite-explicit:truncated-action-vector",
            ],
        )
        self.assertEqual(result["baseline_report"]["run_id"], "suite-explicit")

    def test_partial_bundle_skips_missing_action_cases_honestly(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"].pop("action")
        bundle["capabilities"] = {**bundle["capabilities"], "action": "missing"}
        result = run_fault_suite(bundle)
        by_id = {case["case_id"]: case for case in result["cases"]}
        self.assertEqual(by_id["duplicate-timestamp"]["outcome"], "detected")
        self.assertEqual(by_id["wire-null-action"]["outcome"], "skipped")
        self.assertEqual(by_id["truncated-action-vector"]["outcome"], "skipped")
        self.assertIsNone(by_id["wire-null-action"]["report"])
        self.assertIsNone(by_id["truncated-action-vector"]["report"])
        self.assertTrue(by_id["wire-null-action"]["reason"])
        self.assertEqual(
            result["summary"],
            {"eligible": 1, "detected": 1, "missed": 0, "skipped": 2, "errors": 0},
        )

        empty = run_fault_suite({})
        self.assertEqual(
            empty["summary"],
            {"eligible": 0, "detected": 0, "missed": 0, "skipped": 3, "errors": 0},
        )
        self.assertTrue(all(case["outcome"] == "skipped" for case in empty["cases"]))
        json.dumps(empty, allow_nan=False)

    def test_pre_existing_action_failure_is_not_credited_or_blocks_another_sample(self):
        bundle = copy.deepcopy(self.bundle)
        action_samples = bundle["streams"]["action"]["samples"]
        action_samples[0]["values"] = [None, 11.0, 70.0]
        bundle["quality_events"] = [
            {
                "stream": "action",
                "sample_id": "action-0",
                "field": "values[0]",
                "kind": "nonfinite",
                "raw_value": "NaN",
            }
        ]
        result = run_fault_suite(bundle)
        wire_case = next(case for case in result["cases"] if case["case_id"] == "wire-null-action")
        self.assertEqual(wire_case["outcome"], "detected")
        self.assertEqual(wire_case["injected_sample_ids"], ["action-1"])
        self.assertEqual(wire_case["injected_sample_ids"][0], "action-1")
        finite_check = next(
            check
            for check in result["baseline_report"]["checks"]
            if check["check_id"] == "finite"
        )
        self.assertEqual(
            [
                finding["sample_ids"]
                for finding in finite_check["findings"]
                if finding["code"] == "finite.invalid_action"
            ],
            [["action-0"]],
        )

        all_bad = copy.deepcopy(self.bundle)
        for sample in all_bad["streams"]["action"]["samples"]:
            sample["values"] = [None, None, None]
        result = run_fault_suite(all_bad)
        wire_case = next(case for case in result["cases"] if case["case_id"] == "wire-null-action")
        self.assertEqual(wire_case["outcome"], "skipped")
        self.assertIn("no action sample", wire_case["reason"])

    def test_fault_suite_reports_are_json_finite_for_malformed_bundles(self):
        for bundle in (None, [], "bundle", {}, {**self.bundle, "streams": None}):
            with self.subTest(bundle=type(bundle).__name__):
                result = run_fault_suite(bundle)
                json.dumps(result, allow_nan=False)
                self.assertEqual(result["summary"]["detected"], 0)
                self.assertEqual(result["summary"]["errors"], 0)
                self.assertEqual(len(result["cases"]), 3)


if __name__ == "__main__":
    unittest.main()
