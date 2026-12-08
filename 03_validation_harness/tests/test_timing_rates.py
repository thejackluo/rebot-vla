"""Timing-rate regressions for heterogeneous simulation streams.

Gap expectations must come from each stream's declared ``nominal_rate_hz``.
Camera FPS is metadata for media segments and must not set a shared sample
interval. Missing rates keep order/repeat/finite checks but disable rate-based
gap expectations instead of guessing from another stream.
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
NAMES = ["shoulder_pan.pos", "shoulder_lift.pos", "gripper.pos"]
UNITS = ["deg", "deg", "normalized_percent"]


def _sample(sample_id, frame_index, t_s, channels=3):
    return {
        "sample_id": sample_id,
        "frame_index": frame_index,
        "t_s": t_s,
        "values": [float(frame_index)] * channels,
        "source_ref": {"file_id": "sim-table", "row": frame_index},
    }


def _stream(rate, semantics, samples, *, clock_id="sim-clock"):
    stream = {
        "names": list(NAMES),
        "units": list(UNITS),
        "semantics": semantics,
        "clock_id": clock_id,
        "population": "simulation",
        "samples": samples,
    }
    if rate is not None:
        stream["nominal_rate_hz"] = rate
    return stream


def _camera(fps=30):
    return {
        "camera_id": "front",
        "media_id": "front",
        "segment_start_s": 0.0,
        "segment_end_s": 0.2,
        "availability": "available",
        "mapping": "verified",
        "width": 64,
        "height": 48,
        "fps": fps,
        "has_audio": None,
    }


def _timing(report):
    return next(check for check in report["checks"] if check["check_id"] == "timing")


class TimingRateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        cls.base = fixture["episode_bundle"]

    def heterogeneous_bundle(self):
        bundle = copy.deepcopy(self.base)
        bundle["fps"] = 30
        bundle["duration_s"] = 0.2
        bundle["streams"] = {
            "state": _stream(
                100,
                "measured_position",
                [_sample(f"state-{i}", i, i * 0.01) for i in range(5)],
            ),
            "action": _stream(
                20,
                "commanded_position",
                [_sample(f"action-{i}", i, i * 0.05) for i in range(4)],
            ),
        }
        bundle["cameras"] = [_camera(30)]
        bundle["capabilities"] = {
            **bundle["capabilities"],
            "state": "available",
            "action": "available",
            "video": "available",
        }
        return bundle

    def unknown_rate_bundle(self, timestamps):
        bundle = copy.deepcopy(self.base)
        bundle["fps"] = 30
        bundle["duration_s"] = 1.0
        bundle["streams"] = {
            "state": _stream(
                None,
                "measured_position",
                [_sample(f"state-{i}", i, t_s) for i, t_s in enumerate(timestamps)],
            )
        }
        bundle["cameras"] = []
        bundle["capabilities"] = {
            **bundle["capabilities"],
            "state": "available",
            "action": "missing",
            "video": "missing",
        }
        return bundle

    def test_heterogeneous_rates_use_per_stream_nominal_rate(self):
        bundle = self.heterogeneous_bundle()
        report = validate_episode(bundle)
        timing = _timing(report)
        self.assertEqual(report["integrity_status"], "pass")
        self.assertEqual(timing["severity"], "pass")
        self.assertTrue(timing["metrics"]["rate_metrics_available"])
        self.assertEqual(timing["metrics"]["streams_with_known_rate"], 2)
        self.assertEqual(timing["metrics"]["streams_with_unknown_rate"], 0)
        # A heterogeneous episode has no single shared interval.
        self.assertIsNone(timing["metrics"]["expected_interval_s"])
        self.assertIsNone(timing["metrics"]["gap_threshold_s"])

        state = timing["metrics"]["per_stream"]["state"]
        action = timing["metrics"]["per_stream"]["action"]
        self.assertEqual(state["nominal_rate_hz"], 100.0)
        self.assertAlmostEqual(state["expected_interval_s"], 0.01)
        self.assertAlmostEqual(state["gap_threshold_s"], 0.015)
        self.assertEqual(action["nominal_rate_hz"], 20.0)
        self.assertAlmostEqual(action["expected_interval_s"], 0.05)
        self.assertAlmostEqual(action["gap_threshold_s"], 0.075)
        self.assertEqual(timing["metrics"]["timestamp_gaps"], 0)
        json.dumps(report, allow_nan=False)

    def test_state_gap_uses_100hz_not_camera_fps(self):
        bundle = self.heterogeneous_bundle()
        state_samples = bundle["streams"]["state"]["samples"]
        state_samples[2]["t_s"] = 0.03
        state_samples[3]["t_s"] = 0.04
        state_samples[4]["t_s"] = 0.05

        report = validate_episode(bundle)
        timing = _timing(report)
        gap_findings = [
            finding for finding in timing["findings"] if finding["code"] == "timing.timestamp_gap"
        ]
        self.assertEqual(len(gap_findings), 1)
        self.assertEqual(gap_findings[0]["stream"], "state")
        self.assertAlmostEqual(gap_findings[0]["measured"], 0.02)
        self.assertAlmostEqual(gap_findings[0]["threshold"], 0.015)
        # 0.02 s is below a 30 FPS interval and would be invisible if camera FPS
        # were used as the shared expectation.
        self.assertLess(gap_findings[0]["measured"], 1.0 / 30.0)
        self.assertEqual(timing["metrics"]["per_stream"]["state"]["timestamp_gaps"], 1)
        self.assertEqual(timing["metrics"]["per_stream"]["action"]["timestamp_gaps"], 0)
        self.assertNotIn(
            "timing.non_monotonic", [finding["code"] for finding in timing["findings"]]
        )

    def test_unknown_rate_keeps_order_checks_but_disables_gaps(self):
        ordered = validate_episode(self.unknown_rate_bundle([0.0, 0.5, 1.0]))
        timing = _timing(ordered)
        self.assertEqual(timing["severity"], "pass")
        self.assertFalse(timing["metrics"]["rate_metrics_available"])
        self.assertEqual(timing["metrics"]["streams_missing_nominal_rate"], ["state"])
        self.assertEqual(timing["metrics"]["timestamp_gaps"], 0)
        self.assertIsNone(timing["metrics"]["per_stream"]["state"]["expected_interval_s"])
        self.assertIsNone(timing["metrics"]["per_stream"]["state"]["gap_threshold_s"])
        self.assertIn("rate-based gap checks unavailable", timing["reason"])
        # The 0.5 s spacing is still observed, just not judged against a guessed rate.
        self.assertAlmostEqual(timing["metrics"]["max_gap_s"], 0.5)

        repeated = validate_episode(self.unknown_rate_bundle([0.0, 0.5, 0.5]))
        repeated_timing = _timing(repeated)
        self.assertEqual(repeated_timing["severity"], "fail")
        codes = [finding["code"] for finding in repeated_timing["findings"]]
        self.assertIn("timing.non_monotonic", codes)
        self.assertEqual(repeated_timing["metrics"]["non_monotonic_pairs"], 1)

    def test_within_episode_clock_reset_is_reported_in_original_order(self):
        bundle = copy.deepcopy(self.base)
        bundle["duration_s"] = 0.011
        bundle["streams"] = {
            "state": _stream(
                100,
                "measured_position",
                [
                    _sample("state-0", 0, 0.0),
                    _sample("state-1", 1, 0.01),
                    _sample("state-2", 2, 0.02),
                    _sample("state-3", 3, 0.001),
                    _sample("state-4", 4, 0.011),
                ],
            )
        }
        bundle["cameras"] = []
        bundle["capabilities"] = {
            **bundle["capabilities"],
            "state": "available",
            "action": "missing",
            "video": "missing",
        }
        before = copy.deepcopy(bundle)

        report = validate_episode(bundle)
        timing = _timing(report)
        self.assertEqual(timing["severity"], "fail")
        resets = [
            finding
            for finding in timing["findings"]
            if finding["code"] == "timing.non_monotonic"
        ]
        self.assertEqual(len(resets), 1)
        self.assertEqual(resets[0]["sample_ids"], ["state-2", "state-3"])
        self.assertEqual(timing["metrics"]["clock_reset_pairs"], 1)
        self.assertEqual(timing["metrics"]["per_stream"]["state"]["clock_reset_pairs"], 1)
        self.assertEqual(bundle, before)

    def test_invalid_nominal_rate_is_schema_finding_and_unknown_for_gaps(self):
        bundle = self.unknown_rate_bundle([0.0, 0.5, 1.0])
        bundle["streams"]["state"]["nominal_rate_hz"] = "100"
        report = validate_episode(bundle)
        schema = next(check for check in report["checks"] if check["check_id"] == "schema")
        timing = _timing(report)
        self.assertIn("schema.invalid_shape", [f["code"] for f in schema["findings"]])
        self.assertFalse(timing["metrics"]["rate_metrics_available"])
        self.assertEqual(timing["metrics"]["timestamp_gaps"], 0)


if __name__ == "__main__":
    unittest.main()
