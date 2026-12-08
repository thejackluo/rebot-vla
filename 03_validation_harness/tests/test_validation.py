import copy
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from data_checker.validation import validate_episode
from data_checker.harness import make_default_cases, evaluate_cases, json_finite


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture_path = REPO / "docs" / "data" / "parallel-v1.fixture.json"
        cls.fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        cls.bundle = cls.fixture["episode_bundle"]

    def test_shared_fixture_passes_required_checks(self):
        report = validate_episode(self.bundle, self.fixture["validation_config"])
        self.assertEqual(report["integrity_status"], "pass")
        self.assertEqual(report["outcome"], "unknown")
        self.assertEqual(report["training_eligibility"], "undecided")
        self.assertTrue(report["coverage"]["complete"])
        self.assertEqual(report["coverage"]["skipped"], ["media_presence", "joint_limits", "motion", "tracking"])

    def test_harness_has_no_execution_errors_or_control_false_alarms(self):
        cases = make_default_cases(self.bundle)
        report = evaluate_cases(cases)
        self.assertGreaterEqual(report["defect_cases"], 1)
        self.assertEqual(report["execution_errors"], 0)
        self.assertEqual(report["control_false_alarms"], 0)
        self.assertEqual(report["misses"], 0)

    def test_nan_action_fails_finite(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["action"]["samples"][0]["values"][0] = float("nan")
        report = validate_episode(bundle)
        finite = next(c for c in report["checks"] if c["check_id"] == "finite")
        self.assertEqual(finite["severity"], "fail")
        self.assertIn("finite.invalid_action", [f["code"] for f in finite["findings"]])

    def test_wire_null_plus_quality_event_fails_finite(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["action"]["samples"][1]["values"][0] = None
        bundle["quality_events"] = [{
            "stream": "action", "sample_id": "action-1", "field": "values[0]",
            "kind": "nonfinite", "raw_value": "NaN",
        }]
        report = validate_episode(bundle)
        finite = next(c for c in report["checks"] if c["check_id"] == "finite")
        self.assertIn("finite.invalid_action", [f["code"] for f in finite["findings"]])

    def test_nan_timestamp_blocks_timing_but_reports_finite(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["action"]["samples"][0]["t_s"] = float("nan")
        report = validate_episode(bundle)
        finite = next(c for c in report["checks"] if c["check_id"] == "finite")
        timing = next(c for c in report["checks"] if c["check_id"] == "timing")
        self.assertIn("finite.invalid_timestamp", [f["code"] for f in finite["findings"]])
        self.assertIn(timing["state"], ("skipped", "evaluated"))

    def test_duplicate_backward_gap_and_frame_gap_are_retained(self):
        bundle = copy.deepcopy(self.bundle)
        samples = bundle["streams"]["state"]["samples"]
        samples[3]["t_s"] = 0.1
        samples[2]["t_s"] = 0.05
        samples[3]["frame_index"] = 7
        report = validate_episode(bundle)
        timing = next(c for c in report["checks"] if c["check_id"] == "timing")
        codes = {f["code"] for f in timing["findings"]}
        self.assertIn("timing.non_monotonic", codes)
        self.assertIn("timing.frame_index_gap", codes)

    def test_empty_and_one_sample_do_not_crash(self):
        empty = copy.deepcopy(self.bundle)
        empty["streams"] = {}
        empty_report = validate_episode(empty)
        self.assertEqual(empty_report["coverage"]["complete"], False)

        one = copy.deepcopy(self.bundle)
        for stream in one["streams"].values():
            stream["samples"] = stream["samples"][:1]
        one_report = validate_episode(one)
        timing = next(c for c in one_report["checks"] if c["check_id"] == "timing")
        self.assertEqual(timing["state"], "skipped")

    def test_ragged_shape_and_missing_action_stream(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["action"]["samples"][1]["values"] = [1.0, 2.0]
        report = validate_episode(bundle)
        schema = next(c for c in report["checks"] if c["check_id"] == "schema")
        self.assertIn("schema.invalid_shape", [f["code"] for f in schema["findings"]])

        missing = copy.deepcopy(self.bundle)
        missing["streams"].pop("action")
        report = validate_episode(missing)
        schema = next(c for c in report["checks"] if c["check_id"] == "schema")
        self.assertIn("schema.missing_field", [f["code"] for f in schema["findings"]])

    def test_input_is_not_mutated_and_output_is_json_finite(self):
        bundle = copy.deepcopy(self.bundle)
        before = copy.deepcopy(bundle)
        report = validate_episode(bundle)
        self.assertEqual(bundle, before)
        self.assertTrue(json_finite(report))
        json.dumps(report, allow_nan=False)

    def test_run_id_is_stable_across_equal_calls(self):
        first = validate_episode(copy.deepcopy(self.bundle), {"run_id": None})
        second = validate_episode(copy.deepcopy(self.bundle), {"run_id": None})
        self.assertEqual(first["run_id"], second["run_id"])

    def test_run_id_is_stable_with_direct_nan_tokens(self):
        bundle = copy.deepcopy(self.bundle)
        bundle["streams"]["action"]["samples"][0]["values"][0] = float("nan")
        first = validate_episode(copy.deepcopy(bundle))
        second = validate_episode(copy.deepcopy(bundle))
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertTrue(json_finite(first))

    def test_cli_validation_json_shape(self):
        path = REPO / "local_results" / "fake_smoke" / "validation.json"
        if not path.exists():
            self.skipTest("fake CLI validation JSON was not produced in this worktree")
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema_version"], "rebot.validation-batch/1")
        self.assertEqual(len(payload["reports"]), 12)
        self.assertTrue(all(r["training_eligibility"] == "undecided" for r in payload["reports"]))

    def test_legacy_bridge_module_exports_frozen_bundle_shape(self):
        from data_checker.legacy_bridge import bundle_from_legacy_dataset
        import pandas as pd

        class FakeDataset:
            root = Path("fixture-root")
            info = {"codebase_version": "v3.0", "features": {}}
            fps = 10.0
            joint_names = ["joint1", "gripper"]
            state_key = "observation.state"
            action_key = "action"
            video_keys = []
            frames = pd.DataFrame({
                "episode_index": [0, 0, 0, 0],
                "frame_index": [0, 1, 2, 3],
                "timestamp": [0.0, 0.1, 0.2, 0.3],
                "observation.state": [[0.0, 1.0], [1.0, 1.0], [2.0, 1.0], [3.0, 1.0]],
                "action": [[1.0, 1.0], [2.0, 1.0], [3.0, 1.0], [4.0, 1.0]],
            })

        bundle = bundle_from_legacy_dataset(FakeDataset(), 0, outcome="unknown", units="deg")
        self.assertEqual(bundle["schema_version"], "rebot.parallel/1")
        self.assertEqual(set(bundle["streams"]), {"state", "action"})
        self.assertEqual(len(bundle["streams"]["state"]["samples"]), 4)


if __name__ == "__main__":
    unittest.main()
