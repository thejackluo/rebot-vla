"""Legacy bridge regression tests for awkward pandas inputs.

The bridge must surface invalid selectors and unreadable frames as the documented
``ValueError({code,message,details})`` envelope, and must never turn an invalid or
absent source cell into an apparently measured value.
"""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from data_checker.legacy_bridge import bundle_from_legacy_dataset
from data_checker.validation import validate_episode


class FakeDataset:
    def __init__(self, frames, **overrides):
        self.root = Path("fixture-root")
        self.info = {"codebase_version": "v3.0", "features": {}}
        self.fps = 10.0
        self.joint_names = ["joint1", "gripper"]
        self.state_key = "observation.state"
        self.action_key = "action"
        self.video_keys = []
        self.frames = frames
        for key, value in overrides.items():
            setattr(self, key, value)


def _base_frames():
    return pd.DataFrame(
        {
            "episode_index": [0, 0, 0, 0, 1, 1, 1, 1],
            "frame_index": [0, 1, 2, 3, 0, 1, 2, 3],
            "timestamp": [0.0, 0.1, 0.2, 0.3, 0.0, 0.1, 0.2, 0.3],
            "observation.state": [[0.0, 1.0]] * 8,
            "action": [[1.0, 1.0]] * 8,
        }
    )


def _assert_domain_error(testcase, fn):
    with testcase.assertRaises(ValueError) as raised:
        fn()
    payload = raised.exception.args[0]
    testcase.assertIsInstance(payload, dict)
    testcase.assertEqual(set(("code", "message", "details")) - set(payload), set())
    testcase.assertIsInstance(payload["code"], str)
    testcase.assertIsInstance(payload["message"], str)
    testcase.assertIsInstance(payload["details"], dict)
    return payload


class LegacyBridgeSelectorTests(unittest.TestCase):
    def test_invalid_episode_selectors_raise_domain_error(self):
        dataset = FakeDataset(_base_frames())
        for selector in (None, -1, 0.5, "abc", True, 10**5000):
            with self.subTest(selector=type(selector).__name__):
                payload = _assert_domain_error(
                    self, lambda selector=selector: bundle_from_legacy_dataset(dataset, selector)
                )
                self.assertEqual(payload["code"], "invalid_episode_index")

    def test_integral_numeric_string_selector_is_a_selector_not_a_measurement(self):
        dataset = FakeDataset(_base_frames())
        bundle = bundle_from_legacy_dataset(dataset, "1")
        self.assertEqual(bundle["episode_index"], 1)
        self.assertEqual(len(bundle["streams"]["state"]["samples"]), 4)

    def test_missing_or_null_frames_raise_domain_error(self):
        cases = [object(), {"frames": None}, {"frames": pd.Series([1, 2, 3])}]
        for case in cases:
            if isinstance(case, dict):
                dataset = type("Dataset", (), case)()
            else:
                dataset = case
            with self.subTest(case=type(case).__name__):
                payload = _assert_domain_error(
                    self, lambda dataset=dataset: bundle_from_legacy_dataset(dataset, 0)
                )
                self.assertEqual(payload["code"], "invalid_legacy_dataset")


class LegacyBridgeCellTests(unittest.TestCase):
    def test_present_null_cells_emit_quality_events(self):
        frames = _base_frames()
        for column in ("observation.state", "action", "timestamp"):
            frames[column] = frames[column].astype(object)
        frames.loc[0, "observation.state"] = [None, 1.0]
        frames.loc[1, "timestamp"] = None
        frames.loc[2, "frame_index"] = None

        bundle = bundle_from_legacy_dataset(FakeDataset(frames), 0)
        fields = {(event["stream"], event["sample_id"], event["field"]) for event in bundle["quality_events"]}
        self.assertIn(("state", "state-0", "values[0]"), fields)
        self.assertIn(("state", "state-1", "t_s"), fields)
        self.assertIn(("state", "state-2", "frame_index"), fields)
        self.assertTrue(
            all(
                event["kind"] in ("invalid_token", "nonfinite")
                for event in bundle["quality_events"]
            )
        )
        self.assertIsNone(bundle["streams"]["state"]["samples"][0]["values"][0])
        self.assertIsNone(bundle["streams"]["state"]["samples"][1]["t_s"])
        self.assertIsNone(bundle["streams"]["state"]["samples"][2]["frame_index"])

        report = validate_episode(bundle)
        json.dumps(report, allow_nan=False)
        finite = next(check for check in report["checks"] if check["check_id"] == "finite")
        self.assertIn("finite.invalid_state", [f["code"] for f in finite["findings"]])

    def test_missing_timestamp_column_does_not_invent_timestamps(self):
        frames = _base_frames().drop(columns=["timestamp"])
        bundle = bundle_from_legacy_dataset(FakeDataset(frames), 0)
        self.assertTrue(
            all(sample["t_s"] is None for sample in bundle["streams"]["state"]["samples"])
        )
        self.assertFalse(
            any(event["field"] == "t_s" for event in bundle["quality_events"])
        )
        report = validate_episode(bundle)
        timing = next(check for check in report["checks"] if check["check_id"] == "timing")
        self.assertEqual(timing["state"], "skipped")
        self.assertEqual(report["integrity_status"], "incomplete")

    def test_string_and_nan_cells_become_null_plus_events(self):
        frames = _base_frames()
        for column in ("observation.state", "action", "timestamp"):
            frames[column] = frames[column].astype(object)
        frames.loc[1, "observation.state"] = ["1.0", float("nan")]
        frames.loc[2, "action"] = [float("inf"), None]
        frames.loc[3, "timestamp"] = "0.3"

        bundle = bundle_from_legacy_dataset(FakeDataset(frames), 0)
        self.assertTrue(bundle["quality_events"])
        self.assertTrue(
            all(event["kind"] in ("invalid_token", "nonfinite") for event in bundle["quality_events"])
        )
        self.assertIsNone(bundle["streams"]["state"]["samples"][1]["values"][0])
        self.assertIsNone(bundle["streams"]["action"]["samples"][2]["values"][0])
        self.assertIsNone(bundle["streams"]["action"]["samples"][2]["values"][1])
        self.assertIsNone(bundle["streams"]["state"]["samples"][3]["t_s"])

        report = validate_episode(bundle)
        finite = next(check for check in report["checks"] if check["check_id"] == "finite")
        self.assertEqual(finite["severity"], "fail")
        self.assertIn("finite.invalid_timestamp", [f["code"] for f in finite["findings"]])

    def test_unordered_source_rows_are_restored(self):
        frames = pd.DataFrame(
            {
                "episode_index": [0, 0, 0, 0],
                "frame_index": [2, 0, 3, 1],
                "timestamp": [0.2, 0.0, 0.3, 0.1],
                "observation.state": [[2.0, 1.0], [0.0, 1.0], [3.0, 1.0], [1.0, 1.0]],
                "action": [[2.0, 1.0], [0.0, 1.0], [3.0, 1.0], [1.0, 1.0]],
                "_source_row": [2, 0, 3, 1],
            }
        )
        bundle = bundle_from_legacy_dataset(FakeDataset(frames), 0)
        samples = bundle["streams"]["state"]["samples"]
        self.assertEqual([sample["t_s"] for sample in samples], [0.0, 0.1, 0.2, 0.3])
        self.assertEqual([sample["values"][0] for sample in samples], [0.0, 1.0, 2.0, 3.0])
        report = validate_episode(bundle)
        timing = next(check for check in report["checks"] if check["check_id"] == "timing")
        self.assertEqual(timing["severity"], "pass")

    def test_missing_action_column_is_absent_not_zero_filled(self):
        frames = _base_frames().drop(columns=["action"])
        bundle = bundle_from_legacy_dataset(FakeDataset(frames), 0)
        self.assertNotIn("action", bundle["streams"])
        self.assertEqual(bundle["capabilities"]["action"], "missing")

    def test_numpy_scalars_and_array_cells_are_projected(self):
        frames = _base_frames()
        frames["frame_index"] = frames["frame_index"].astype(np.int64)
        frames["timestamp"] = frames["timestamp"].astype(np.float32)
        frames["observation.state"] = [np.array([0.0, 1.0]) for _ in range(8)]
        bundle = bundle_from_legacy_dataset(FakeDataset(frames), 0)
        self.assertEqual(len(bundle["streams"]["state"]["samples"]), 4)
        self.assertTrue(all(sample["t_s"] is not None for sample in bundle["streams"]["state"]["samples"]))
        report = validate_episode(bundle)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["integrity_status"], "pass")

    def test_bridge_does_not_mutate_frames(self):
        frames = _base_frames()
        before = frames.copy(deep=True)
        bundle_from_legacy_dataset(FakeDataset(frames), 0)
        pd.testing.assert_frame_equal(frames, before)

    def test_empty_frame_with_columns_is_reported_not_crashed(self):
        frames = _base_frames().iloc[0:0].copy()
        bundle = bundle_from_legacy_dataset(FakeDataset(frames), 0)
        report = validate_episode(bundle)
        schema = next(check for check in report["checks"] if check["check_id"] == "schema")
        self.assertIn("schema.empty_stream", [f["code"] for f in schema["findings"]])
        json.dumps(report, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
