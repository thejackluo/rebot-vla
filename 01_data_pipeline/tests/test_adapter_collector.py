import tempfile
import unittest
from pathlib import Path

from data_pipeline.service import PipelineService

from .support import (
    assert_domain_error,
    make_collector_source,
    registration,
)


class CollectorCsvAdapterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "collector"
        self.workspace = Path(self._tmp.name) / "workspace"

    def tearDown(self):
        self._tmp.cleanup()

    def _service(self):
        make_collector_source(self.root)
        source = registration(
            "collector_csv",
            self.root,
            source_id="src-collector",
            revision="record-1",
            population="physical",
        )
        return PipelineService(self.workspace, [source])

    def test_unequal_rates_and_reordered_joints_are_preserved(self):
        service = self._service()
        episodes = service.list_episodes()
        self.assertEqual(len(episodes), 1)
        summary = episodes[0]
        self.assertEqual(summary["task_text"], "Fold the cloth")
        self.assertEqual(summary["outcome"], "success")
        self.assertEqual(summary["duration_s"], 3.0)

        bundle = service.get_episode(summary["episode_key"])
        self.assertEqual(bundle["outcome"], "success")
        self.assertEqual(bundle["fps"], 20.0)
        self.assertEqual(bundle["task"]["provenance"], "collector_metadata")

        state = bundle["streams"]["state"]
        action = bundle["streams"]["action"]
        leader = bundle["streams"]["leader"]
        self.assertEqual(state["names"], ["shoulder.pan", "shoulder.lift"])
        self.assertEqual(state["units"], ["deg", "deg"])
        self.assertEqual(state["semantics"], "measured_position")
        self.assertEqual(len(state["samples"]), 3)
        self.assertEqual([sample["t_s"] for sample in state["samples"]], [0.0, 0.1, 0.2])
        self.assertEqual(
            [sample["values"] for sample in state["samples"]],
            [[1.5, 2.5], [1.6, 2.6], [1.7, 2.7]],
        )

        self.assertEqual(action["names"], ["shoulder.lift", "shoulder.pan"])
        self.assertEqual(action["semantics"], "commanded_position")
        self.assertEqual(len(action["samples"]), 2)
        self.assertEqual(
            [sample["values"] for sample in action["samples"]],
            [[20.0, 10.0], [21.0, 11.0]],
        )

        self.assertEqual(leader["semantics"], "relative_leader_position")
        self.assertEqual(leader["names"], ["shoulder.lift", "shoulder.pan", "grip"])
        self.assertEqual(len(leader["names"]), 3)  # never padded to six joints
        self.assertEqual(len(leader["samples"]), 4)
        self.assertIsNone(leader["samples"][1]["values"][0])
        self.assertIsNone(leader["samples"][2]["values"][2])

    def test_source_clocks_are_preserved_as_exact_strings(self):
        service = self._service()
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        state = bundle["streams"]["state"]
        clocks = [sample["source_ref"]["source_clock"] for sample in state["samples"]]
        self.assertEqual(clocks[0]["receive_stamp_ns"], "1700000000000000000")
        self.assertEqual(clocks[1]["receive_stamp_ns"], "1700000000000000000")
        self.assertEqual(clocks[2]["receive_stamp_ns"], "0")
        for sample in state["samples"]:
            self.assertIn("elapsed_seconds", sample["source_ref"])

    def test_nonfinite_csv_tokens_are_diagnosable_not_dropped(self):
        service = self._service()
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        events = [
            event for event in bundle["quality_events"]
            if event["stream"] == "leader" and event["kind"] == "nonfinite"
        ]
        self.assertEqual(sorted(event["raw_value"] for event in events), ["NaN", "inf"])
        fields = sorted(event["field"] for event in events)
        self.assertEqual(fields, ["values[0]", "values[2]"])

    def test_capabilities_remain_explicit_and_conservative(self):
        service = self._service()
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        capabilities = bundle["capabilities"]
        self.assertEqual(capabilities["clock_alignment"], "unverified")
        self.assertEqual(capabilities["calibration"], "unknown")
        self.assertEqual(capabilities["video"], "missing")
        self.assertEqual(capabilities["audio"], "missing")
        self.assertEqual(capabilities["state"], "available")
        self.assertEqual(capabilities["action"], "available")
        self.assertEqual(capabilities["leader"], "available")
        self.assertEqual(capabilities["task"], "available")

        assert_domain_error(
            self, "not_found", service.resolve_media, "media-does-not-exist"
        )

    def test_source_metadata_and_hashes_are_preserved(self):
        service = self._service()
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        hashes = bundle["source"]["hashes"]
        for filename in ("metadata.json", "feedback.csv", "target.csv", "leader.csv", "calibration.json"):
            self.assertIn(filename, hashes)
            self.assertTrue(hashes[filename].startswith("sha256:"))

        again = service.get_episode(bundle["episode_key"])
        self.assertEqual(again["source"]["hashes"], hashes)
        self.assertEqual(
            bundle["source_metadata"]["recording_metadata"]["episode_id"], "rec-1"
        )

    def test_recording_without_csv_streams_is_unavailable(self):
        self.root.mkdir(parents=True)
        (self.root / "metadata.json").write_text("{}", encoding="utf-8")
        source = registration("collector_csv", self.root, source_id="src-collector")
        assert_domain_error(
            self, "unavailable", PipelineService, self.workspace, [source]
        )

    def test_stream_file_traversal_is_rejected(self):
        make_collector_source(self.root)
        import json

        profile = json.dumps({"files": {"leader.csv": "../outside.csv"}})
        source = registration(
            "collector_csv", self.root, source_id="src-collector", profile=profile
        )
        assert_domain_error(
            self, "unsafe_path", PipelineService, self.workspace, [source]
        )


if __name__ == "__main__":
    unittest.main()
