"""Real composed-demo integration tests.

Only ``run_integration_tests.py`` should run this module.  It requires the real
sibling implementations and a real registered public source; there is no fake
fallback.  Evidence JSON is written to ``REBOT_INTEGRATION_EVIDENCE``.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent


def _ensure_import_paths() -> None:
    for path in (
        ROOT,
        REPO_ROOT / "01_data_pipeline",
        REPO_ROOT / "03_validation_harness",
        REPO_ROOT / "04_vla_harness",
    ):
        text = str(path.resolve())
        if text not in sys.path:
            sys.path.insert(0, text)


def _is_path_field(key: str) -> bool:
    lowered = key.lower()
    return lowered == "path" or lowered.endswith("_path")


_ensure_import_paths()

from fastapi.testclient import TestClient  # noqa: E402

from data_checker.validation import run_fault_suite, validate_episode  # noqa: E402
from data_pipeline.service import PipelineService  # noqa: E402
from episode_review import create_app  # noqa: E402
from vla_harness.service import run_harness  # noqa: E402

BASE_URL = "http://127.0.0.1:8765"


class DemoPipelineIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        sources_path = os.environ.get("REBOT_INTEGRATION_SOURCES")
        workspace = os.environ.get("REBOT_INTEGRATION_WORKSPACE")
        evidence = os.environ.get("REBOT_INTEGRATION_EVIDENCE")
        if not sources_path or not workspace or not evidence:
            raise RuntimeError(
                "integration tests require run_integration_tests.py with "
                "--sources, --workspace, and --evidence-dir"
            )
        cls.sources_path = Path(sources_path)
        cls.workspace = Path(workspace)
        cls.evidence = Path(evidence)
        cls.evidence.mkdir(parents=True, exist_ok=True)

        document = json.loads(cls.sources_path.read_text(encoding="utf-8"))
        sources = document.get("sources") if isinstance(document, dict) else document
        if not isinstance(sources, list) or not sources:
            raise RuntimeError("sources file must contain at least one source registration")
        cls.sources = sources

        cls.pipeline = PipelineService(cls.workspace, sources)
        cls.app = create_app(
            cls.pipeline,
            validator=validate_episode,
            harness=run_harness,
            fault_runner=run_fault_suite,
        )
        cls.client = TestClient(cls.app, base_url=BASE_URL)
        cls.episodes = cls.pipeline.list_episodes()
        cls.state: dict = {}
        cls.project_task_id = "project-task-so101-vial"
        cls.project_instruction_id = "project-instruction-so101-vial"

        candidate = None
        for summary in cls.episodes:
            episode_key = summary.get("episode_key")
            if not isinstance(episode_key, str):
                continue
            bundle = cls.pipeline.get_episode(episode_key)
            source = bundle.get("source") or {}
            cameras = bundle.get("cameras") or []
            if source.get("population") != "physical":
                continue
            media_ids = {
                camera.get("media_id")
                for camera in cameras
                if isinstance(camera, dict)
                and camera.get("availability") == "available"
                and isinstance(camera.get("media_id"), str)
            }
            if len(media_ids) >= 2:
                candidate = (episode_key, bundle, sorted(media_ids))
                break
        if candidate is None:
            raise RuntimeError(
                "no physical episode with at least two available camera media files was found"
            )
        cls.episode_key, cls.bundle, cls.media_ids = candidate

    def _evidence(self, name: str, payload) -> None:
        path = self.evidence / name
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )

    def _assert_no_path_fields(self, value, trail: str = "$") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                self.assertFalse(
                    _is_path_field(key),
                    f"resolved path field leaked at {trail}.{key}",
                )
                self._assert_no_path_fields(item, f"{trail}.{key}")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                self._assert_no_path_fields(item, f"{trail}[{index}]")

    def _annotation_payload(self, **overrides) -> dict:
        task = self.bundle.get("task") or {}
        payload = {
            "annotation_kind": "instruction",
            "interval": None,
            "text": task.get("text") or "",
            "phase": None,
            "meaning": "intended",
            "outcome": "unknown",
            "task_id": self.project_task_id,
            "instruction_id": self.project_instruction_id,
            "instruction_revision": 1,
            "audio_ref": None,
            "capture_context": "post_hoc",
            "review_state": "unreviewed",
            "author": "integration-test",
            "reviewer": None,
            "plan_step_ref": None,
        }
        payload.update(overrides)
        return payload

    def _put_record(self, kind: str, record_id: str, payload: dict, revision: int):
        return self.client.put(
            f"/api/episodes/{self.episode_key}/records/{kind}/{record_id}",
            json={"payload": payload, "expected_revision": revision},
        )

    def _latest_record(self, record_id: str) -> dict | None:
        records = self.pipeline.get_records(self.episode_key)
        for record in records:
            if record["record_id"] == record_id:
                return record
        return None

    # -- 1 ---------------------------------------------------------------
    def test_01_public_source_media_and_validation(self) -> None:
        self.assertEqual(
            len(self.episodes),
            10,
            f"pinned public demo expected 10 episodes, found {len(self.episodes)}",
        )
        task = self.bundle.get("task") or {}
        self.assertEqual((self.bundle.get("source") or {}).get("population"), "physical")
        self.assertTrue((task.get("text") or "").strip(), "publisher task text is missing")
        self.assertIsNone(
            task.get("task_id"),
            "the pinned native LeRobot task table is expected to have no semantic task_id",
        )

        streams = self.bundle.get("streams") or {}
        for stream_id in ("state", "action"):
            stream = streams.get(stream_id)
            self.assertIsInstance(stream, dict, f"missing {stream_id} stream")
            names = stream.get("names")
            units = stream.get("units")
            self.assertEqual(len(names), 6, f"{stream_id} should expose six named channels")
            self.assertEqual(len(units), 6, f"{stream_id} should expose six units")
            self.assertTrue(stream.get("samples"), f"{stream_id} should contain samples")
        mixed_units = set(streams["state"]["units"]) | set(streams["action"]["units"])
        self.assertIn("deg", mixed_units)
        self.assertIn("normalized_percent", mixed_units)

        cameras = self.bundle.get("cameras") or []
        self.assertGreaterEqual(len(self.media_ids), 2)
        self.assertEqual(len(set(self.media_ids)), len(self.media_ids))
        media_evidence = []
        for media_id in self.media_ids:
            resolved = self.pipeline.resolve_media(media_id)
            path = Path(resolved["path"])
            self.assertTrue(path.is_file(), f"{media_id} did not resolve to a file")
            size = path.stat().st_size
            self.assertGreater(size, 0)

            response = self.client.get(
                f"/api/media/{media_id}", headers={"Range": "bytes=0-1023"}
            )
            self.assertEqual(response.status_code, 206, response.text)
            with path.open("rb") as handle:
                expected = handle.read(min(1024, size))
            self.assertEqual(response.content, expected)
            self.assertEqual(response.headers["accept-ranges"], "bytes")

            tail_start = max(0, size - 512)
            response = self.client.get(
                f"/api/media/{media_id}", headers={"Range": f"bytes={tail_start}-"}
            )
            self.assertEqual(response.status_code, 206, response.text)
            with path.open("rb") as handle:
                handle.seek(tail_start)
                self.assertEqual(response.content, handle.read())
            media_evidence.append(
                {
                    "media_id": media_id,
                    "role": next(
                        camera.get("camera_id")
                        for camera in cameras
                        if camera.get("media_id") == media_id
                    ),
                    "byte_length": size,
                    "content_type": resolved.get("content_type"),
                    "range_checks": ["bytes=0-1023", f"bytes={tail_start}-"],
                }
            )

        report_response = self.client.post(
            f"/api/episodes/{self.episode_key}/validate",
            json={"config": {"run_id": "integration-validation-1"}},
        )
        self.assertEqual(report_response.status_code, 200, report_response.text)
        report = report_response.json()
        self.assertEqual(report["schema_version"], "rebot.validation/1")
        self.assertEqual(report["run_id"], "integration-validation-1")
        self.assertEqual(report["episode_key"], self.episode_key)
        self.assertEqual(report["training_eligibility"], "undecided")
        self.assertEqual(report["outcome"], "unknown")
        self.assertEqual(
            {check["check_id"] for check in report["checks"]},
            {
                "schema",
                "finite",
                "timing",
                "media_presence",
                "joint_limits",
                "motion",
                "tracking",
            },
        )
        skipped = [
            check for check in report["checks"] if check["state"] == "skipped"
        ]
        self.assertTrue(skipped, "real checker should report unsupported checks as skipped")
        sample_ids = {
            sample["sample_id"]
            for stream in streams.values()
            for sample in stream.get("samples", [])
        }
        for check in report["checks"]:
            for finding in check["findings"]:
                for sample_id in finding.get("sample_ids", []):
                    self.assertIn(sample_id, sample_ids)

        stored = self._latest_record("integration-validation-1")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["kind"], "validation_report")
        self.assertEqual(stored["revision"], 1)
        self.assertEqual(stored["payload"], report)

        self.state["validation_ref"] = {
            "kind": "validation_report",
            "record_id": report["run_id"],
            "revision": 1,
        }
        self._evidence("validation-report.json", report)
        self._evidence(
            "source-media.json",
            {
                "episode_key": self.episode_key,
                "episode_count": len(self.episodes),
                "source": self.bundle.get("source"),
                "task": task,
                "media": media_evidence,
                "streams": {
                    stream_id: {
                        "names": stream.get("names"),
                        "units": stream.get("units"),
                        "sample_count": len(stream.get("samples", [])),
                    }
                    for stream_id, stream in streams.items()
                },
            },
        )

    # -- 2 ---------------------------------------------------------------
    def test_02_records_approval_reapproval_and_stale_revision(self) -> None:
        task = self.bundle.get("task") or {}
        instruction_id = "integration-instruction-1"

        payload = self._annotation_payload()
        response = self._put_record("annotation", instruction_id, payload, 0)
        self.assertEqual(response.status_code, 200, response.text)
        saved = response.json()
        self.assertEqual(saved["revision"], 1)
        self.assertEqual(saved["payload"]["review_state"], "unreviewed")
        self.assertEqual(saved["payload"]["task_id"], self.project_task_id)

        approved_payload = self._annotation_payload(
            review_state="approved", reviewer="integration-reviewer"
        )
        response = self._put_record("annotation", instruction_id, approved_payload, 1)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["revision"], 2)
        self.assertEqual(response.json()["payload"]["review_state"], "approved")
        self.assertEqual(response.json()["payload"]["reviewer"], "integration-reviewer")

        edited_payload = self._annotation_payload(
            text=(task.get("text") or "") + " (integration wording edit)",
            review_state="approved",
            reviewer="integration-reviewer",
        )
        response = self._put_record("annotation", instruction_id, edited_payload, 2)
        self.assertEqual(response.status_code, 200, response.text)
        edited = response.json()
        self.assertEqual(edited["revision"], 3)
        self.assertEqual(edited["payload"]["review_state"], "unreviewed")
        self.assertIsNone(edited["payload"]["reviewer"])
        self.assertEqual(
            edited["payload"]["instruction_revision"],
            2,
            "pipeline should increment the semantic instruction revision for wording edits",
        )

        restored_payload = self._annotation_payload(
            text=task.get("text") or "",
            review_state="unreviewed",
            reviewer=None,
            instruction_revision=edited["payload"]["instruction_revision"],
        )
        response = self._put_record("annotation", instruction_id, restored_payload, 3)
        self.assertEqual(response.status_code, 200, response.text)
        restored = response.json()
        self.assertEqual(restored["revision"], 4)
        self.assertEqual(restored["payload"]["review_state"], "unreviewed")

        reapproved_payload = self._annotation_payload(
            text=restored["payload"]["text"],
            review_state="approved",
            reviewer="integration-reviewer",
            instruction_revision=restored["payload"]["instruction_revision"],
        )
        response = self._put_record("annotation", instruction_id, reapproved_payload, 4)
        self.assertEqual(response.status_code, 200, response.text)
        reapproved = response.json()
        self.assertEqual(reapproved["revision"], 5)
        self.assertEqual(reapproved["payload"]["review_state"], "approved")

        stale_payload = dict(reapproved_payload)
        stale_payload["text"] = "stale write"
        response = self._put_record("annotation", instruction_id, stale_payload, 4)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["error"]["code"], "revision_conflict")
        latest = self._latest_record(instruction_id)
        self.assertEqual(latest["revision"], 5)
        self.assertEqual(latest["payload"]["text"], reapproved["payload"]["text"])

        invalid_interval = self._annotation_payload(
            annotation_kind="note",
            interval={"start_s": 5.0, "end_s": 1.0},
            text="invalid interval must fail",
        )
        response = self._put_record("annotation", "integration-bad-interval", invalid_interval, 0)
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIsNone(self._latest_record("integration-bad-interval"))

        note_payload = self._annotation_payload(
            annotation_kind="note",
            interval={"start_s": 0.25, "end_s": 0.75},
            text="INTEGRATION TEST CONTENT - automated note, not ground-truth action annotation.",
            meaning="observed",
            phase=None,
        )
        response = self._put_record("annotation", "integration-test-note", note_payload, 0)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["revision"], 1)
        self.assertEqual(response.json()["payload"]["review_state"], "unreviewed")

        records = self.pipeline.get_records(self.episode_key)
        self.assertTrue(
            any(record["record_id"] == instruction_id and record["revision"] == 5 for record in records)
        )
        self.state["instruction_ref"] = {
            "record_id": instruction_id,
            "revision": 5,
            "payload": reapproved["payload"],
        }
        self._evidence(
            "records-summary.json",
            {
                "instruction_record_id": instruction_id,
                "instruction_revision": 5,
                "instruction_text": reapproved["payload"]["text"],
                "timed_note_record_id": "integration-test-note",
                "timed_note_revision": 1,
                "stale_revision_status": 409,
                "invalid_interval_status": 422,
            },
        )

    # -- 3 ---------------------------------------------------------------
    def test_03_controlled_faults_detect_cases_without_touching_source(self) -> None:
        before_hashes = json.loads(json.dumps(self.bundle["source"].get("hashes", {})))
        media_paths = [Path(self.pipeline.resolve_media(media_id)["path"]) for media_id in self.media_ids]
        before_media = {
            str(path): {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "size": path.stat().st_size,
            }
            for path in media_paths
        }
        before_record_count = len(self.pipeline.get_records(self.episode_key))

        response = self.client.post(
            f"/api/episodes/{self.episode_key}/fault-tests",
            json={"config": {"run_id": "integration-faults-1"}},
        )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["test_mode"], "controlled_faults")
        self.assertFalse(result["training_eligible"])
        self.assertEqual(result["run_id"], "integration-faults-1")
        self.assertEqual(result["episode_key"], self.episode_key)

        cases = result["cases"]
        self.assertEqual(len(cases), 3)
        expected_codes = {
            "timing.non_monotonic",
            "finite.invalid_action",
            "schema.invalid_shape",
        }
        self.assertEqual(
            {case["expected_code"] for case in cases},
            expected_codes,
            "real fault suite must emit the three required controlled cases",
        )
        for case in cases:
            self.assertEqual(case["outcome"], "detected", case)
            self.assertIn(case["expected_code"], case["observed_codes"])
            self.assertTrue(case["injected_sample_ids"])
            self.assertIsNotNone(case["report"])
        detected = sum(1 for case in cases if case["outcome"] == "detected")
        missed = sum(1 for case in cases if case["outcome"] == "missed")
        skipped = sum(1 for case in cases if case["outcome"] == "skipped")
        errors = sum(1 for case in cases if case["outcome"] == "error")
        self.assertEqual(
            result["summary"],
            {
                "eligible": detected + missed,
                "detected": detected,
                "missed": missed,
                "skipped": skipped,
                "errors": errors,
            },
        )
        self.assertEqual(result["summary"]["missed"], 0)
        self.assertEqual(result["summary"]["errors"], 0)

        after_bundle = self.pipeline.get_episode(self.episode_key)
        self.assertEqual(after_bundle["source"].get("hashes", {}), before_hashes)
        after_media = {
            str(path): {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "size": path.stat().st_size,
            }
            for path in media_paths
        }
        self.assertEqual(after_media, before_media)
        self.assertEqual(
            len(self.pipeline.get_records(self.episode_key)), before_record_count
        )

        self._evidence("fault-suite.json", result)
        self._evidence(
            "fault-source-integrity.json",
            {
                "source_hashes_unchanged": True,
                "source_hashes": before_hashes,
                "media_hashes_unchanged": True,
                "media": before_media,
            },
        )

    # -- 4 ---------------------------------------------------------------
    def test_04_harness_binds_exact_approved_instruction(self) -> None:
        instruction_ref = self.state["instruction_ref"]
        payload = instruction_ref["payload"]
        request = {
            "schema_version": "rebot.parallel/1",
            "run_id": "integration-harness-1",
            "mode": "mock",
            "prompt": payload["text"],
            "task_id": self.project_task_id,
            "instruction_ref": {
                "record_id": instruction_ref["record_id"],
                "revision": instruction_ref["revision"],
                "instruction_id": payload["instruction_id"],
                "instruction_revision": payload["instruction_revision"],
            },
        }
        response = self.client.post(f"/api/episodes/{self.episode_key}/harness", json=request)
        self.assertEqual(response.status_code, 200, response.text)
        run = response.json()
        self.assertEqual(run["mode"], "mock")
        self.assertFalse(run["execution_allowed"])
        self.assertEqual(run["episode_key"], self.episode_key)
        self.assertEqual(run["run_id"], "integration-harness-1")
        self.assertEqual(run["instruction_ref"]["record_id"], instruction_ref["record_id"])
        self.assertEqual(run["instruction_ref"]["revision"], instruction_ref["revision"])
        self.assertEqual(run["plan"]["status"], "needs_grounding")
        self.assertEqual(run["plan"]["request_id"], "integration-harness-1")
        self.assertEqual(run["plan"]["plan_id"], "integration-harness-1-plan")
        self.assertTrue(run["blockers"], "needs_grounding run must expose blockers")
        self.assertIsNone(run["mock_action"])
        semantic_ref = run["plan"].get("instruction_ref") or {}
        self.assertEqual(semantic_ref.get("instruction_id"), payload["instruction_id"])
        self.assertEqual(
            semantic_ref.get("instruction_revision"), payload["instruction_revision"]
        )

        stored = self._latest_record("integration-harness-1")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["kind"], "harness_run")
        self.assertEqual(stored["revision"], 1)
        self.assertEqual(stored["payload"], run)
        self.state["harness_ref"] = {
            "kind": "harness_run",
            "record_id": run["run_id"],
            "revision": 1,
        }
        self._evidence("harness-run.json", run)

    # -- 5 ---------------------------------------------------------------
    def test_05_export_and_reopen_archived_revisions(self) -> None:
        instruction_ref = self.state["instruction_ref"]
        validation_ref = self.state["validation_ref"]
        harness_ref = self.state["harness_ref"]

        response = self.client.post(
            f"/api/episodes/{self.episode_key}/exports", json={"purpose": "annotation_only"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        export = response.json()
        self.assertIsNone(export["manifest_path"])
        self.assertIsNotNone(export["export_id"])
        self.assertIsNotNone(export["manifest_media_id"])
        included = {
            (item["kind"], item["record_id"], item["revision"])
            for item in export["included_records"]
        }
        self.assertIn(
            ("annotation", instruction_ref["record_id"], instruction_ref["revision"]), included
        )
        self.assertIn(
            (validation_ref["kind"], validation_ref["record_id"], validation_ref["revision"]),
            included,
        )
        self.assertIn(
            (harness_ref["kind"], harness_ref["record_id"], harness_ref["revision"]), included
        )
        excluded = {
            (item["kind"], item["record_id"]): item
            for item in export["excluded_records"]
        }
        self.assertIn(("annotation", "integration-test-note"), excluded)
        self.assertTrue(
            any(
                reason["code"] == "annotation_unreviewed"
                for reason in excluded[("annotation", "integration-test-note")]["reasons"]
            )
        )

        response = self.client.get(f"/api/exports/{export['export_id']}")
        self.assertEqual(response.status_code, 200, response.text)
        reopened = response.json()
        self.assertEqual(set(reopened), {"manifest", "records", "assets"})
        self.assertEqual(reopened["manifest"]["export_id"], export["export_id"])
        self._assert_no_path_fields(reopened)
        archived = {
            (record["kind"], record["record_id"], record["revision"])
            for record in reopened["records"]
        }
        self.assertIn(
            ("annotation", instruction_ref["record_id"], instruction_ref["revision"]), archived
        )
        self.assertIn(
            (validation_ref["kind"], validation_ref["record_id"], validation_ref["revision"]),
            archived,
        )
        self.assertIn(
            (harness_ref["kind"], harness_ref["record_id"], harness_ref["revision"]), archived
        )
        self.assertTrue(reopened["assets"])

        manifest_response = self.client.get(f"/api/media/{export['manifest_media_id']}")
        self.assertEqual(manifest_response.status_code, 200, manifest_response.text)
        manifest_document = manifest_response.json()
        self.assertEqual(manifest_document["export_id"], export["export_id"])
        self._assert_no_path_fields(manifest_document)

        latest_instruction = self._latest_record(instruction_ref["record_id"])
        self.assertEqual(latest_instruction["revision"], instruction_ref["revision"])
        edited_payload = dict(latest_instruction["payload"])
        edited_payload["text"] = edited_payload["text"] + " (edited after export)"
        edited_payload["review_state"] = "unreviewed"
        edited_payload["reviewer"] = None
        response = self._put_record(
            "annotation",
            instruction_ref["record_id"],
            edited_payload,
            instruction_ref["revision"],
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["revision"], instruction_ref["revision"] + 1)

        response = self.client.get(f"/api/exports/{export['export_id']}")
        self.assertEqual(response.status_code, 200, response.text)
        reopened_again = response.json()
        archived_again = [
            record
            for record in reopened_again["records"]
            if record["kind"] == "annotation"
            and record["record_id"] == instruction_ref["record_id"]
        ]
        self.assertEqual(len(archived_again), 1)
        self.assertEqual(archived_again[0]["revision"], instruction_ref["revision"])
        self.assertEqual(archived_again[0]["payload"]["review_state"], "approved")
        latest_instruction = self._latest_record(instruction_ref["record_id"])
        self.assertEqual(latest_instruction["revision"], instruction_ref["revision"] + 1)
        self.assertEqual(latest_instruction["payload"]["review_state"], "unreviewed")

        self.assertEqual(self.client.get("/api/exports/no-such-export").status_code, 404)
        self.assertEqual(self.client.get("/api/exports/%2E%2E%5Csecret").status_code, 422)

        self._evidence("export-result.json", export)
        self._evidence("reopened-export.json", reopened_again)
        self._evidence("export-manifest.json", manifest_document)

    # -- 6 ---------------------------------------------------------------
    def test_06_invalid_paths_fail_visibly(self) -> None:
        self.assertEqual(
            self.client.get(f"/api/episodes/{self.episode_key}").status_code, 200
        )
        self.assertEqual(self.client.get("/api/episodes/no-such-episode").status_code, 404)
        self.assertEqual(self.client.get("/api/media/media-does-not-exist").status_code, 404)
        self.assertEqual(self.client.get("/api/exports/no-such-export").status_code, 404)

        partial_client = TestClient(create_app(self.pipeline), base_url=BASE_URL)
        response = partial_client.post(
            f"/api/episodes/{self.episode_key}/fault-tests", json={"config": None}
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "unavailable")

        bad_source = dict(self.sources[0])
        bad_source["root"] = str(Path(tempfile.mkdtemp(prefix="rebot-missing-source-")) / "missing")
        bad_workspace = Path(tempfile.mkdtemp(prefix="rebot-bad-source-workspace-"))
        failure = None
        try:
            PipelineService(bad_workspace, [bad_source])
        except ValueError as exc:
            failure = exc
        self.assertIsNotNone(failure, "missing source root must fail visibly")
        details = failure.args[0] if failure.args else {}
        self.assertIn(details.get("code"), {"not_found", "invalid_record", "unavailable"})
        self._evidence(
            "invalid-path-checks.json",
            {
                "missing_episode_status": 404,
                "missing_media_status": 404,
                "missing_export_status": 404,
                "missing_fault_runner_status": 503,
                "missing_source_error": {
                    "code": details.get("code"),
                    "message": details.get("message"),
                },
            },
        )

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            (cls.evidence / "run-summary.json").write_text(
                json.dumps(
                    {
                        "schema_version": "rebot.integration-evidence/1",
                        "episode_key": cls.episode_key,
                        "episode_count": len(cls.episodes),
                        "sources_file": str(cls.sources_path),
                        "workspace": str(cls.workspace),
                        "note": (
                            "Integration-test notes are automated test content, "
                            "not ground-truth action annotation."
                        ),
                    },
                    indent=2,
                    sort_keys=True,
                    allow_nan=False,
                )
                + "\n",
                encoding="utf-8",
            )
        except Exception:
            pass


if __name__ == "__main__":
    unittest.main()
