import json
import tempfile
import unittest
from pathlib import Path

from data_pipeline.service import PipelineService

from .support import (
    annotation_payload,
    assert_domain_error,
    make_fixture_source,
    shared_fixture,
)


class RecordLifecycleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "fixture"
        self.workspace = Path(self._tmp.name) / "workspace"
        self.service = PipelineService(self.workspace, [make_fixture_source(self.root)])
        self.episode = shared_fixture()["episode_bundle"]["episode_key"]

    def tearDown(self):
        self._tmp.cleanup()

    def _history_revisions(self, kind: str, record_id: str) -> list[int]:
        path = self.workspace / "records" / f"{self.episode}.jsonl"
        revisions = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if record["kind"] == kind and record["record_id"] == record_id:
                revisions.append(record["revision"])
        return revisions

    def test_save_approve_edit_reapprove_with_instruction_revision(self):
        first = self.service.save_record(
            "annotation", "ann-1", self.episode, annotation_payload(), 0
        )
        self.assertEqual(first["revision"], 1)
        self.assertEqual(first["payload"]["review_state"], "unreviewed")
        self.assertEqual(first["payload"]["instruction_revision"], 1)

        approved = self.service.save_record(
            "annotation",
            "ann-1",
            self.episode,
            annotation_payload(review_state="approved", reviewer="alice"),
            1,
        )
        self.assertEqual(approved["revision"], 2)
        self.assertEqual(approved["payload"]["review_state"], "approved")
        # No wording change, so the semantic instruction revision is untouched.
        self.assertEqual(approved["payload"]["instruction_revision"], 1)

        edited = self.service.save_record(
            "annotation",
            "ann-1",
            self.episode,
            annotation_payload(
                text="Pick up the vial carefully.",
                review_state="approved",
                reviewer="alice",
            ),
            2,
        )
        self.assertEqual(edited["revision"], 3)
        self.assertEqual(edited["payload"]["review_state"], "unreviewed")
        self.assertIsNone(edited["payload"]["reviewer"])
        self.assertEqual(edited["payload"]["instruction_revision"], 2)

        reapproved = self.service.save_record(
            "annotation",
            "ann-1",
            self.episode,
            dict(edited["payload"], review_state="approved", reviewer="bob"),
            3,
        )
        self.assertEqual(reapproved["revision"], 4)
        self.assertEqual(reapproved["payload"]["review_state"], "approved")
        self.assertEqual(reapproved["payload"]["instruction_revision"], 2)

        self.assertEqual(
            self._history_revisions("annotation", "ann-1"), [1, 2, 3, 4]
        )
        latest = self.service.get_records(self.episode)
        self.assertEqual(len(latest), 1)
        self.assertEqual(latest[0]["revision"], 4)

    def test_stale_write_fails_without_touching_history(self):
        self.service.save_record("annotation", "ann-1", self.episode, annotation_payload(), 0)
        detail = assert_domain_error(
            self,
            "revision_conflict",
            self.service.save_record,
            "annotation",
            "ann-1",
            self.episode,
            annotation_payload(text="stale"),
            0,
        )
        self.assertEqual(detail["details"]["current_revision"], 1)
        self.assertEqual(self._history_revisions("annotation", "ann-1"), [1])
        latest = self.service.get_records(self.episode)[0]
        self.assertEqual(latest["payload"]["text"], "Pick up the vial.")

    def test_evidence_kinds_are_revisioned_but_reports_are_immutable(self):
        review = {"decision": "accepted", "author": "alice", "note": None, "finding_ref": "finding-1"}
        saved = self.service.save_record("finding_review", "review-1", self.episode, review, 0)
        self.assertEqual(saved["revision"], 1)
        updated = self.service.save_record(
            "finding_review", "review-1", self.episode, dict(review, decision="needs_review"), 1
        )
        self.assertEqual(updated["revision"], 2)

        error = {
            "category": "recording",
            "confirmation": "confirmed",
            "author": "alice",
            "description": "Dropped frames during the grasp.",
            "interval": {"start_s": 0.0, "end_s": 0.1},
        }
        self.service.save_record("error_event", "err-1", self.episode, error, 0)

        report = {"schema_version": "rebot.validation/1", "integrity_status": "fail"}
        self.service.save_record("validation_report", "run-1", self.episode, report, 0)
        assert_domain_error(
            self,
            "invalid_record",
            self.service.save_record,
            "validation_report",
            "run-1",
            self.episode,
            report,
            1,
        )

        harness = {"schema_version": "rebot.harness-run/1", "status": "accepted"}
        self.service.save_record("harness_run", "run-2", self.episode, harness, 0)
        assert_domain_error(
            self,
            "invalid_record",
            self.service.save_record,
            "harness_run",
            "run-2",
            self.episode,
            harness,
            1,
        )

    def test_payload_validation_rejects_bad_shapes(self):
        assert_domain_error(
            self,
            "invalid_record",
            self.service.save_record,
            "annotation",
            "ann-bad",
            self.episode,
            annotation_payload(annotation_kind="teleport"),
            0,
        )
        assert_domain_error(
            self,
            "invalid_record",
            self.service.save_record,
            "annotation",
            "ann-timed",
            self.episode,
            annotation_payload(interval={"start_s": 0.0, "end_s": 9.0}),
            0,
        )
        assert_domain_error(
            self,
            "invalid_record",
            self.service.save_record,
            "finding_review",
            "review-bad",
            self.episode,
            {"decision": "maybe", "author": "alice"},
            0,
        )
        assert_domain_error(
            self,
            "invalid_record",
            self.service.save_record,
            "annotation",
            "../escape",
            self.episode,
            annotation_payload(),
            0,
        )
        assert_domain_error(
            self,
            "invalid_record",
            self.service.save_record,
            "unknown_kind",
            "rec-1",
            self.episode,
            {},
            0,
        )
        assert_domain_error(
            self,
            "not_found",
            self.service.save_record,
            "annotation",
            "ann-1",
            "ep-unknown",
            annotation_payload(),
            0,
        )

    def test_audio_is_stored_before_linking_and_validated(self):
        stored = self.service.put_audio(
            self.episode, b"fake-webm-bytes", "audio/webm; codecs=opus"
        )
        self.assertEqual(stored["byte_length"], len(b"fake-webm-bytes"))
        self.assertEqual(stored["content_type"], "audio/webm; codecs=opus")

        deduped = self.service.put_audio(self.episode, b"fake-webm-bytes", "audio/webm")
        self.assertEqual(deduped["media_id"], stored["media_id"])

        # Identical bytes declared as a different base type are a different asset.
        other = self.service.put_audio(self.episode, b"fake-webm-bytes", "audio/wav")
        self.assertNotEqual(other["media_id"], stored["media_id"])
        self.assertIn("audio/wav", other["content_type"])

        payload = annotation_payload(
            audio_ref=stored["media_id"], capture_context="during_collection"
        )
        saved = self.service.save_record("annotation", "ann-audio", self.episode, payload, 0)
        self.assertEqual(saved["payload"]["audio_ref"], stored["media_id"])

        resolved = self.service.resolve_media(stored["media_id"])
        self.assertTrue(Path(resolved["path"]).is_file())
        self.assertIn("audio/webm", resolved["content_type"])

        assert_domain_error(
            self, "invalid_record", self.service.put_audio, self.episode, b"", "audio/wav"
        )
        assert_domain_error(
            self,
            "unsupported_media",
            self.service.put_audio,
            self.episode,
            b"data",
            "video/mp4",
        )
        assert_domain_error(
            self,
            "payload_too_large",
            self.service.put_audio,
            self.episode,
            b"x" * (25 * 1024 * 1024 + 1),
            "audio/wav",
        )
        assert_domain_error(
            self,
            "not_found",
            self.service.put_audio,
            "ep-unknown",
            b"data",
            "audio/wav",
        )

    def test_list_episodes_shape_is_frozen(self):
        episodes = self.service.list_episodes()
        self.assertEqual(
            set(episodes[0]),
            {"episode_key", "source_id", "task_text", "duration_s", "outcome"},
        )
        self.assertEqual(episodes[0]["source_id"], "fixture-source")
        self.assertEqual(episodes[0]["outcome"], "unknown")


if __name__ == "__main__":
    unittest.main()
