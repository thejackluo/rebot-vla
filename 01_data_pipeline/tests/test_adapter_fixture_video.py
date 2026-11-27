import json
import tempfile
import unittest
from pathlib import Path

from data_pipeline.service import PipelineService

from .support import (
    annotation_payload,
    assert_domain_error,
    make_fixture_source,
    make_video_only_source,
    registration,
    shared_fixture,
)


class FixtureAdapterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "fixture"
        self.workspace = Path(self._tmp.name) / "workspace"
        self.bundle = shared_fixture()["episode_bundle"]

    def tearDown(self):
        self._tmp.cleanup()

    def test_shared_fixture_bundle_is_returned_unchanged(self):
        source = make_fixture_source(self.root, self.bundle)
        service = PipelineService(self.workspace, [source])
        episodes = service.list_episodes()
        self.assertEqual(len(episodes), 1)
        self.assertEqual(episodes[0]["episode_key"], self.bundle["episode_key"])
        self.assertEqual(episodes[0]["duration_s"], self.bundle["duration_s"])
        self.assertEqual(service.get_episode(self.bundle["episode_key"]), self.bundle)

    def test_fixture_media_map_resolves_registered_files_only(self):
        camera_media_id = self.bundle["cameras"][0]["media_id"]
        (self.root).mkdir(parents=True)
        (self.root / "front.mp4").write_bytes(b"fixture-footage")
        source = make_fixture_source(self.root, self.bundle, {camera_media_id: "front.mp4"})
        service = PipelineService(self.workspace, [source])
        resolved = service.resolve_media(camera_media_id)
        self.assertEqual(Path(resolved["path"]).name, "front.mp4")
        self.assertEqual(resolved["content_type"], "video/mp4")
        assert_domain_error(self, "not_found", service.resolve_media, "media-unregistered")

    def test_media_map_traversal_is_rejected(self):
        make_fixture_source(self.root, self.bundle, {"media-evil": "../outside.mp4"})
        source = registration(
            "fixture",
            self.root,
            source_id=self.bundle["source"]["source_id"],
            revision=self.bundle["source"]["revision"],
        )
        assert_domain_error(self, "unsafe_path", PipelineService, self.workspace, [source])

    def test_registration_must_match_fixture_source(self):
        make_fixture_source(self.root, self.bundle)
        source = registration("fixture", self.root, source_id="other-source", revision="rev-1")
        assert_domain_error(self, "invalid_record", PipelineService, self.workspace, [source])

    def test_missing_fixture_file_is_not_found(self):
        source = registration("fixture", Path(self._tmp.name) / "absent")
        assert_domain_error(self, "not_found", PipelineService, self.workspace, [source])


class VideoOnlyAdapterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "video"
        self.workspace = Path(self._tmp.name) / "workspace"

    def tearDown(self):
        self._tmp.cleanup()

    def _service(self):
        make_video_only_source(self.root)
        source = registration(
            "video_only", self.root, source_id="src-video", population="physical"
        )
        return PipelineService(self.workspace, [source])

    def test_unknown_duration_stays_unknown_and_invents_no_streams(self):
        service = self._service()
        episode = service.list_episodes()[0]
        self.assertIsNone(episode["duration_s"])
        self.assertEqual(episode["task_text"], "Wave the arm")

        bundle = service.get_episode(episode["episode_key"])
        self.assertIsNone(bundle["duration_s"])
        self.assertEqual(bundle["streams"], {})
        self.assertEqual(bundle["capabilities"]["state"], "missing")
        self.assertEqual(bundle["capabilities"]["action"], "missing")
        self.assertEqual(bundle["capabilities"]["video"], "available")
        self.assertEqual(bundle["cameras"][0]["mapping"], "verified")
        self.assertEqual(bundle["cameras"][0]["availability"], "available")
        self.assertIn(
            "missing_value",
            [event["kind"] for event in bundle["quality_events"]],
        )

        # An approved timed annotation cannot exist without a known duration.
        assert_domain_error(
            self,
            "invalid_record",
            service.save_record,
            "annotation",
            "ann-1",
            episode["episode_key"],
            annotation_payload(review_state="approved", reviewer="reviewer"),
            0,
        )

    def test_descriptor_without_video_file_marks_camera_missing(self):
        make_video_only_source(self.root)
        (self.root / "front.mp4").unlink()
        source = registration("video_only", self.root, source_id="src-video")
        service = PipelineService(self.workspace, [source])
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(bundle["cameras"][0]["availability"], "missing")
        self.assertEqual(bundle["capabilities"]["video"], "missing")
        assert_domain_error(
            self, "unavailable", service.resolve_media, bundle["cameras"][0]["media_id"]
        )


if __name__ == "__main__":
    unittest.main()
