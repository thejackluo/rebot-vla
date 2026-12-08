import tempfile
import unittest
from pathlib import Path

from data_pipeline.exports import load_manifest, rebind_manifest
from data_pipeline.service import PipelineService

from .support import (
    annotation_payload,
    assert_domain_error,
    make_fixture_source,
    shared_fixture,
)


class ExportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "fixture"
        self.workspace = Path(self._tmp.name) / "workspace"
        source = make_fixture_source(self.root)
        self.service = PipelineService(self.workspace, [source])
        self.episode = shared_fixture()["episode_bundle"]["episode_key"]

    def tearDown(self):
        self._tmp.cleanup()

    def _approved_annotation(self, record_id="ann-approved", audio_ref=None):
        stored = self.service.put_audio(self.episode, b"audio-bytes", "audio/webm")
        payload = annotation_payload(
            audio_ref=audio_ref if audio_ref is not None else stored["media_id"],
            review_state="approved",
            reviewer="alice",
        )
        return self.service.save_record("annotation", record_id, self.episode, payload, 0)

    def test_preview_writes_nothing_and_explains_exclusions(self):
        self._approved_annotation()
        self.service.save_record(
            "annotation", "ann-unreviewed", self.episode, annotation_payload(), 0
        )
        records_dir = self.workspace / "records"
        before = sorted(path.name for path in records_dir.iterdir())
        assets_before = sorted(path.name for path in (self.workspace / "assets").iterdir())

        preview = self.service.preview_export(self.episode, "annotation_only")
        self.assertIsNone(preview["export_id"])
        self.assertIsNone(preview["manifest_media_id"])
        self.assertIsNone(preview["manifest_path"])
        self.assertEqual(preview["schema_version"], "rebot.export/1")
        self.assertEqual(
            [ref["record_id"] for ref in preview["included_records"]], ["ann-approved"]
        )
        unreviewed = [
            item for item in preview["excluded_records"] if item["record_id"] == "ann-unreviewed"
        ]
        self.assertEqual(len(unreviewed), 1)
        self.assertEqual(unreviewed[0]["reasons"][0]["code"], "annotation_unreviewed")
        self.assertEqual(preview["eligibility"]["status"], "eligible")
        self.assertFalse(preview["eligibility"]["robot_action_candidate"])
        self.assertIn(
            "annotation_audio",
            [ref["role"] for ref in preview["asset_refs"]],
        )

        self.assertEqual(sorted(path.name for path in records_dir.iterdir()), before)
        self.assertEqual(
            sorted(path.name for path in (self.workspace / "assets").iterdir()), assets_before
        )

    def test_export_registers_manifest_and_is_deterministic(self):
        self._approved_annotation()
        first = self.service.export_episode(self.episode, "annotation_only")
        self.assertIsNotNone(first["export_id"])
        self.assertIsNotNone(first["manifest_media_id"])
        self.assertIsNotNone(first["manifest_path"])
        self.assertIn("manifest", [ref["role"] for ref in first["asset_refs"]])
        self.assertEqual(first["source_ref"], self.service.get_episode(self.episode)["source"])
        self.assertNotIn("root", first["source_ref"])

        resolved = self.service.resolve_media(first["manifest_media_id"])
        self.assertTrue(Path(resolved["path"]).is_file())
        self.assertEqual(resolved["content_type"], "application/json")

        manifest = load_manifest(self.service, first["manifest_media_id"])
        self.assertEqual(manifest["export_id"], first["export_id"])
        self.assertEqual(
            manifest["included_records"], first["included_records"]
        )
        self.assertEqual(manifest["source_ref"], first["source_ref"])

        second = self.service.export_episode(self.episode, "annotation_only")
        self.assertEqual(second["export_id"], first["export_id"])
        self.assertEqual(second["manifest_path"], first["manifest_path"])

    def test_edit_after_export_creates_a_new_manifest_and_keeps_the_old_one(self):
        approved = self._approved_annotation()
        first = self.service.export_episode(self.episode, "annotation_only")

        edited = self.service.save_record(
            "annotation",
            approved["record_id"],
            self.episode,
            dict(approved["payload"], text="Updated wording.", review_state="unreviewed", reviewer=None),
            approved["revision"],
        )
        self.assertEqual(edited["revision"], 2)

        failed = self.service.export_episode(self.episode, "annotation_only")
        self.assertEqual(failed["included_records"], [])
        self.assertEqual(failed["eligibility"]["status"], "undecided")

        reapproved = self.service.save_record(
            "annotation",
            approved["record_id"],
            self.episode,
            dict(edited["payload"], review_state="approved", reviewer="bob"),
            edited["revision"],
        )
        second = self.service.export_episode(self.episode, "annotation_only")
        self.assertNotEqual(second["export_id"], first["export_id"])
        self.assertNotEqual(second["manifest_media_id"], first["manifest_media_id"])
        self.assertEqual(second["included_records"][0]["revision"], reapproved["revision"])
        # The old manifest is still readable and still points at revision 1.
        old = load_manifest(self.service, first["manifest_media_id"])
        self.assertEqual(old["included_records"][0]["revision"], 1)

    def test_rebind_rejects_a_different_source_revision(self):
        self._approved_annotation()
        exported = self.service.export_episode(self.episode, "annotation_only")
        manifest = load_manifest(self.service, exported["manifest_media_id"])

        rebound = rebind_manifest(self.service, manifest)
        self.assertTrue(rebound["rebound"])
        self.assertEqual(rebound["episode_key"], self.episode)

        tampered = dict(manifest)
        tampered["source_ref"] = dict(manifest["source_ref"], revision="other-revision")
        assert_domain_error(self, "not_found", rebind_manifest, self.service, tampered)

        unknown = dict(manifest)
        unknown["episode_key"] = "ep-not-registered"
        assert_domain_error(self, "not_found", rebind_manifest, self.service, unknown)

    def test_robot_action_candidate_is_an_eligibility_report_only(self):
        self._approved_annotation()
        result = self.service.export_episode(self.episode, "robot_action_candidate")
        self.assertEqual(result["included_records"], [])
        self.assertEqual(result["eligibility"]["status"], "blocked")
        self.assertFalse(result["eligibility"]["robot_action_candidate"])
        codes = {reason["code"] for reason in result["eligibility"]["reasons"]}
        self.assertIn("native_conversion_deferred", codes)
        self.assertTrue(all(
            item["reasons"][0]["code"] == "native_conversion_deferred"
            for item in result["excluded_records"]
        ))
        self.assertIsNotNone(result["manifest_media_id"])

    def test_failure_analysis_includes_reviewed_evidence(self):
        self._approved_annotation()
        self.service.save_record(
            "annotation", "ann-unreviewed", self.episode, annotation_payload(), 0
        )
        self.service.save_record(
            "error_event",
            "err-1",
            self.episode,
            {
                "category": "recording",
                "confirmation": "inconclusive",
                "author": "alice",
                "description": "Possible dropped frame.",
                "point_s": 0.1,
            },
            0,
        )
        self.service.save_record(
            "validation_report",
            "run-1",
            self.episode,
            {"schema_version": "rebot.validation/1", "integrity_status": "warn"},
            0,
        )
        preview = self.service.preview_export(self.episode, "failure_analysis")
        included = {(ref["kind"], ref["record_id"]) for ref in preview["included_records"]}
        self.assertIn(("annotation", "ann-approved"), included)
        self.assertIn(("error_event", "err-1"), included)
        self.assertIn(("validation_report", "run-1"), included)
        self.assertNotIn(("annotation", "ann-unreviewed"), included)
        self.assertEqual(preview["eligibility"]["status"], "eligible")

    def test_annotation_with_unregistered_audio_stays_exportable(self):
        audio_ref = "audio-not-uploaded"
        self.service.save_record(
            "annotation",
            "ann-audio",
            self.episode,
            annotation_payload(audio_ref=audio_ref, review_state="approved", reviewer="alice"),
            0,
        )
        preview = self.service.preview_export(self.episode, "annotation_only")
        audio_refs = [ref for ref in preview["asset_refs"] if ref["role"] == "annotation_audio"]
        self.assertEqual(audio_refs[0]["media_id"], audio_ref)
        self.assertEqual(audio_refs[0]["availability"], "unknown")

    def test_unsupported_purpose_and_unknown_episode(self):
        assert_domain_error(
            self, "unsupported_export", self.service.preview_export, self.episode, "everything"
        )
        assert_domain_error(
            self,
            "not_found",
            self.service.preview_export,
            "ep-missing",
            "annotation_only",
        )

    def test_annotation_only_links_immutable_evidence(self):
        self._approved_annotation()
        self.service.save_record(
            "validation_report",
            "run-1",
            self.episode,
            {"schema_version": "rebot.validation/1", "integrity_status": "warn"},
            0,
        )
        self.service.save_record(
            "harness_run",
            "run-2",
            self.episode,
            {"schema_version": "rebot.harness-run/1", "status": "needs_grounding"},
            0,
        )
        export = self.service.export_episode(self.episode, "annotation_only")
        kinds = {ref["kind"] for ref in export["included_records"]}
        self.assertEqual(kinds, {"annotation", "validation_report", "harness_run"})
        self.assertIn("simulation_ref", export)
        self.assertIsNone(export["simulation_ref"])

    def test_reopen_export_returns_exact_archived_revisions(self):
        approved = self._approved_annotation()
        self.service.save_record(
            "validation_report",
            "run-1",
            self.episode,
            {"schema_version": "rebot.validation/1", "integrity_status": "fail"},
            0,
        )
        exported = self.service.export_episode(self.episode, "annotation_only")

        # The active annotation changes after the export.
        edited = self.service.save_record(
            "annotation",
            approved["record_id"],
            self.episode,
            dict(approved["payload"], text="Changed after export.", review_state="unreviewed", reviewer=None),
            approved["revision"],
        )
        self.assertEqual(edited["revision"], 2)

        reopened = self.service.reopen_export(exported["export_id"])
        self.assertEqual(set(reopened), {"manifest", "records", "assets"})
        self.assertEqual(reopened["manifest"]["export_id"], exported["export_id"])
        self.assertEqual(
            reopened["manifest"]["included_records"], exported["included_records"]
        )
        archived = {
            (record["kind"], record["record_id"]): record for record in reopened["records"]
        }
        annotation = archived[("annotation", approved["record_id"])]
        self.assertEqual(annotation["revision"], 1)
        self.assertEqual(annotation["payload"]["text"], "Pick up the vial.")
        self.assertIn(("validation_report", "run-1"), archived)
        self.assertEqual(
            sorted(ref["role"] for ref in reopened["assets"]),
            ["annotation_audio", "manifest", "source_video", "source_video"],
        )
        by_role = {}
        for ref in reopened["assets"]:
            by_role.setdefault(ref["role"], []).append(ref["availability"])
        self.assertEqual(by_role["manifest"], ["available"])
        self.assertEqual(by_role["annotation_audio"], ["available"])
        # The shared fixture declares cameras but registers no media files.
        self.assertEqual(by_role["source_video"], ["unknown", "unknown"])

        assert_domain_error(self, "not_found", self.service.reopen_export, "export-unknown")

    def test_reopen_rejects_malformed_export_ids(self):
        assert_domain_error(self, "invalid_record", self.service.reopen_export, "")
        assert_domain_error(self, "invalid_record", self.service.reopen_export, "../escape")


if __name__ == "__main__":
    unittest.main()
