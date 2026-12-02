import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from data_pipeline.service import PipelineService

from .support import (
    assert_domain_error,
    make_lerobot_dataset,
    registration,
)


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


class LeRobotAdapterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "lerobot"
        self.workspace = Path(self._tmp.name) / "workspace"

    def tearDown(self):
        self._tmp.cleanup()

    def _service(self, profile=None, **dataset_options):
        make_lerobot_dataset(self.root, **dataset_options)
        source = registration(
            "lerobot", self.root, source_id="src-lerobot", population="physical", profile=profile
        )
        return PipelineService(self.workspace, [source])

    def _by_task(self, service) -> dict:
        episodes = service.list_episodes()
        self.assertEqual(len(episodes), 2)
        return {episode["task_text"]: episode for episode in episodes}

    def test_two_episodes_share_one_shard_with_exact_row_selection(self):
        service = self._service(interleave=True)
        by_task = self._by_task(service)
        self.assertEqual(set(by_task), {"pick vial", "place vial"})
        self.assertAlmostEqual(by_task["pick vial"]["duration_s"], 0.3)
        self.assertAlmostEqual(by_task["place vial"]["duration_s"], 0.2)

        first = service.get_episode(by_task["pick vial"]["episode_key"])
        second = service.get_episode(by_task["place vial"]["episode_key"])

        self.assertEqual(first["task"]["text"], "pick vial")
        self.assertEqual(second["task"]["text"], "place vial")
        self.assertEqual(
            [sample["values"] for sample in first["streams"]["state"]["samples"]],
            [[10.0, 50.0], [11.0, 51.0], [12.0, 52.0]],
        )
        self.assertEqual(
            [sample["frame_index"] for sample in first["streams"]["state"]["samples"]],
            [0, 1, 2],
        )
        self.assertEqual(
            [sample["source_ref"]["row"] for sample in first["streams"]["state"]["samples"]],
            [0, 2, 4],
        )
        self.assertEqual(
            [sample["values"] for sample in second["streams"]["state"]["samples"]],
            [[20.0, 60.0], [21.0, 61.0]],
        )
        self.assertEqual(
            [sample["t_s"] for sample in second["streams"]["state"]["samples"]],
            [0.3, 0.4],
        )

        first_camera = first["cameras"][0]
        second_camera = second["cameras"][0]
        self.assertEqual(first_camera["segment_start_s"], 0.0)
        self.assertEqual(first_camera["segment_end_s"], 0.3)
        self.assertEqual(second_camera["segment_start_s"], 0.3)
        self.assertEqual(second_camera["segment_end_s"], 0.5)
        self.assertNotEqual(first_camera["media_id"], second_camera["media_id"])
        self.assertEqual(first_camera["availability"], "available")
        self.assertNotEqual(first_camera["mapping"], "verified")
        self.assertEqual(first_camera["mapping"], "metadata_only")
        self.assertIs(first_camera["has_audio"], False)

        # Media resolution returns the exact registered path for each episode.
        resolved = service.resolve_media(first_camera["media_id"])
        self.assertTrue(Path(resolved["path"]).name.endswith("file-000.mp4"))
        for name in first["source"]["hashes"]:
            self.assertNotIn("\\", name)
            self.assertIn("/", name)

    def test_units_semantics_and_missing_streams_are_explicit(self):
        service = self._service(include_action=False, declare_action=False)
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertNotIn("action", bundle["streams"])
        self.assertEqual(bundle["capabilities"]["action"], "missing")
        self.assertEqual(bundle["capabilities"]["state"], "available")
        self.assertEqual(bundle["streams"]["state"]["units"], ["unknown", "unknown"])
        self.assertEqual(bundle["streams"]["state"]["semantics"], "unknown")

    def test_profile_can_declare_units_and_semantics_without_guessing(self):
        profile = json.dumps(
            {
                "units": {"default": ["fraction", "normalized_percent"]},
                "semantics": {
                    "observation.state": "measured_position",
                    "action": "unknown",
                },
            }
        )
        service = self._service(profile=profile)
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(bundle["streams"]["state"]["units"], ["fraction", "normalized_percent"])
        self.assertEqual(bundle["streams"]["state"]["semantics"], "measured_position")
        self.assertEqual(bundle["streams"]["action"]["semantics"], "unknown")

    def test_missing_fps_and_declared_stream_stay_unknown(self):
        service = self._service(declare_fps=False)
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertIsNone(bundle["fps"])
        self.assertIsNotNone(bundle["duration_s"])

    def test_tasks_parquet_can_declare_task_text_as_the_pandas_index(self):
        import pandas as pd

        service = self._service()
        tasks_path = self.root / "meta" / "tasks.parquet"
        frame = pd.DataFrame(
            [
                {"task": "pick vial", "task_index": 0},
                {"task": "place vial", "task_index": 1},
            ]
        ).set_index("task")
        frame.to_parquet(tasks_path)
        self.assertEqual(
            pd.read_parquet(tasks_path).columns.tolist(), ["task_index"]
        )
        reloaded = PipelineService(
            self.workspace, [registration("lerobot", self.root, source_id="src-lerobot")]
        )
        by_task = self._by_task(reloaded)
        self.assertIn("pick vial", by_task)
        bundle = reloaded.get_episode(by_task["pick vial"]["episode_key"])
        self.assertEqual(bundle["task"]["text"], "pick vial")

    def test_nonfinite_tokens_become_null_with_quality_events_and_hashes(self):
        service = self._service(nonfinite_action=True)
        episode_key = self._by_task(service)["pick vial"]["episode_key"]
        bundle = service.get_episode(episode_key)
        first_sample = bundle["streams"]["action"]["samples"][0]
        self.assertIsNone(first_sample["values"][0])
        events = [
            event
            for event in bundle["quality_events"]
            if event["stream"] == "action" and event["field"] == "values[0]"
        ]
        # Parquet represents NaN as null; either way the position stays
        # diagnosable instead of being silently backfilled.
        self.assertEqual(len(events), 1)
        self.assertIn(events[0]["kind"], ("nonfinite", "missing_value"))

        shard = self.root / "data" / "chunk-000" / "file-000.parquet"
        self.assertEqual(
            bundle["source"]["hashes"]["data/chunk-000/file-000.parquet"], sha256(shard)
        )
        again = service.get_episode(episode_key)
        self.assertEqual(again["source"]["hashes"], bundle["source"]["hashes"])

    def test_registration_failures_are_domain_errors(self):
        source = registration("lerobot", Path(self._tmp.name) / "missing")
        assert_domain_error(self, "not_found", PipelineService, self.workspace, [source])

        empty = Path(self._tmp.name) / "empty"
        empty.mkdir()
        assert_domain_error(
            self, "not_found", PipelineService, self.workspace, [registration("lerobot", empty)]
        )

    def test_unknown_episode_and_media(self):
        service = self._service()
        assert_domain_error(self, "not_found", service.get_episode, "ep-does-not-exist")
        assert_domain_error(self, "not_found", service.get_records, "ep-does-not-exist")
        assert_domain_error(self, "not_found", service.resolve_media, "media-does-not-exist")


if __name__ == "__main__":
    unittest.main()
