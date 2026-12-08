from __future__ import annotations

import asyncio
import copy
import re
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from episode_review import create_app
from episode_review import app as app_module
from tests.fakes import FakeFaultRunner, FakeHarness, FakePipeline, FakeValidator, load_fixture

BASE_URL = "http://127.0.0.1:8765"


class ApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = load_fixture()
        self.bundle = copy.deepcopy(self.fixture["episode_bundle"])
        self.key = self.bundle["episode_key"]
        self.pipeline = FakePipeline(self.bundle)
        self.pipeline.register_media("fixture-wrist", b"0123456789", "video/mp4")
        self.validator = FakeValidator()
        self.harness = FakeHarness()
        self.app = create_app(self.pipeline, validator=self.validator, harness=self.harness)
        self.client = TestClient(self.app, base_url=BASE_URL)

    def seed_approved_annotation(self) -> dict:
        return self.pipeline.seed_record(copy.deepcopy(self.fixture["approved_annotation"]))

    def assert_error(self, response, status: int, code: str) -> dict:
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        self.assertEqual(set(body), {"error"})
        self.assertIn("code", body["error"])
        self.assertIn("message", body["error"])
        self.assertIn("details", body["error"])
        self.assertEqual(body["error"]["code"], code)
        return body

    def test_episode_routes_return_boundary_shapes(self) -> None:
        response = self.client.get("/api/episodes")
        self.assertEqual(response.status_code, 200)
        episodes = response.json()
        self.assertIsInstance(episodes, list)
        self.assertEqual(episodes[0]["episode_key"], self.key)
        self.assertEqual(episodes[0]["source_id"], "fixture-source")
        self.assertEqual(episodes[0]["outcome"], "unknown")

        response = self.client.get(f"/api/episodes/{self.key}")
        self.assertEqual(response.status_code, 200)
        bundle = response.json()
        self.assertEqual(bundle["schema_version"], "rebot.parallel/1")
        self.assertEqual(bundle["task"]["text"], "Pick up the vial and place it in the rack.")
        self.assertEqual(bundle["source"]["population"], "synthetic_fixture")

        response = self.client.get(f"/api/episodes/{self.key}/records")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

        self.assert_error(self.client.get("/api/episodes/missing"), 404, "not_found")
        self.assert_error(self.client.get("/api/episodes/missing/records"), 404, "not_found")

    def test_record_create_update_stale_and_validation(self) -> None:
        payload = copy.deepcopy(self.fixture["phase_draft_payload"])
        url = f"/api/episodes/{self.key}/records/annotation/ann-phase-1"

        response = self.client.put(url, json={"payload": payload, "expected_revision": 0})
        self.assertEqual(response.status_code, 200, response.text)
        record = response.json()
        self.assertEqual(record["revision"], 1)
        self.assertEqual(record["kind"], "annotation")
        self.assertEqual(record["payload"]["review_state"], "unreviewed")
        self.assertEqual(record["payload"]["interval"], {"start_s": 0.1, "end_s": 0.3})

        changed = copy.deepcopy(payload)
        changed["text"] = "Grasping the vial."
        response = self.client.put(url, json={"payload": changed, "expected_revision": 1})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["revision"], 2)

        stale = copy.deepcopy(payload)
        stale["text"] = "Stale write."
        self.assert_error(
            self.client.put(url, json={"payload": stale, "expected_revision": 1}),
            409,
            "revision_conflict",
        )
        latest = self.pipeline.latest(self.key, "ann-phase-1")
        self.assertEqual(latest["revision"], 2)
        self.assertEqual(latest["payload"]["text"], "Grasping the vial.")

        self.assert_error(
            self.client.put(
                f"/api/episodes/{self.key}/records/not_a_kind/ann-x",
                json={"payload": payload, "expected_revision": 0},
            ),
            422,
            "invalid_record",
        )
        for immutable_kind in ("validation_report", "harness_run"):
            self.assert_error(
                self.client.put(
                    f"/api/episodes/{self.key}/records/{immutable_kind}/evidence-x",
                    json={"payload": {}, "expected_revision": 0},
                ),
                422,
                "invalid_record",
            )
            self.assertIsNone(self.pipeline.latest(self.key, "evidence-x"))
        self.assert_error(
            self.client.put(url, json={"payload": "not-an-object", "expected_revision": 0}),
            422,
            "invalid_record",
        )
        self.assert_error(
            self.client.put(
                f"/api/episodes/{self.key}/records/annotation/ann%5Cbad",
                json={"payload": payload, "expected_revision": 0},
            ),
            422,
            "invalid_record",
        )
        self.assert_error(
            self.client.put(url, json={"payload": payload}),
            422,
            "invalid_record",
        )
        self.assert_error(
            self.client.put(url, json={"payload": payload, "expected_revision": -1}),
            422,
            "invalid_record",
        )
        self.assert_error(
            self.client.put(url, content=b"{not json", headers={"content-type": "application/json"}),
            422,
            "invalid_request",
        )

    def test_record_interval_validation_is_mapped(self) -> None:
        payload = copy.deepcopy(self.fixture["phase_draft_payload"])
        payload["interval"] = {"start_s": 0.3, "end_s": 0.1}
        self.assert_error(
            self.client.put(
                f"/api/episodes/{self.key}/records/annotation/ann-bad-interval",
                json={"payload": payload, "expected_revision": 0},
            ),
            422,
            "invalid_record",
        )
        self.assertIsNone(self.pipeline.latest(self.key, "ann-bad-interval"))

    def test_audio_upload_media_read_and_range(self) -> None:
        response = self.client.post(
            f"/api/episodes/{self.key}/audio",
            files={"file": ("clip.webm", b"abcdef", "audio/webm;codecs=opus")},
        )
        self.assertEqual(response.status_code, 200, response.text)
        audio = response.json()
        self.assertEqual(audio["media_id"], "audio-1")
        self.assertEqual(audio["content_type"], "audio/webm;codecs=opus")
        self.assertEqual(audio["byte_length"], 6)

        response = self.client.get("/api/media/audio-1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"abcdef")
        self.assertTrue(response.headers["content-type"].startswith("audio/webm"))

        response = self.client.get("/api/media/audio-1", headers={"Range": "bytes=0-2"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, b"abc")
        self.assertEqual(response.headers["content-range"], "bytes 0-2/6")

        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/audio",
                files={"file": ("clip.txt", b"abc", "text/plain")},
            ),
            422,
            "unsupported_media",
        )
        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/audio",
                files={"file": ("empty.webm", b"", "audio/webm")},
            ),
            422,
            "invalid_record",
        )
        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/audio"),
            422,
            "invalid_request",
        )
        self.assert_error(self.client.get("/api/media/missing"), 404, "not_found")
        self.assert_error(self.client.get("/api/media/%2E%2E%5Csecret"), 403, "unsafe_path")

    def test_audio_upload_size_limit(self) -> None:
        with mock.patch.object(app_module, "MAX_AUDIO_BYTES", 4):
            self.assert_error(
                self.client.post(
                    f"/api/episodes/{self.key}/audio",
                    files={"file": ("big.webm", b"abcde", "audio/webm")},
                ),
                413,
                "payload_too_large",
            )
        self.assertEqual(self.pipeline.audio_writes, [])

        with mock.patch.object(app_module, "MAX_AUDIO_BYTES", 4), mock.patch.object(
            app_module, "MAX_MULTIPART_OVERHEAD", 0
        ):
            self.assert_error(
                self.client.post(
                    f"/api/episodes/{self.key}/audio",
                    content=b"abcde",
                    headers={"content-type": "application/json"},
                ),
                413,
                "payload_too_large",
            )
        self.assertEqual(self.pipeline.audio_writes, [])

    def test_chunked_audio_body_is_bounded_before_parsing(self) -> None:
        messages = [
            {"type": "http.request", "body": b"abc", "more_body": True},
            {"type": "http.request", "body": b"de", "more_body": False},
        ]

        async def receive():
            return messages.pop(0)

        async def app(_scope, _receive, _send):
            raise AssertionError("oversized body reached the application")

        async def scenario():
            sent = []

            async def send(message):
                sent.append(message)

            middleware = app_module._AudioBodyLimitMiddleware(app)
            scope = {
                "type": "http",
                "method": "POST",
                "path": f"/api/episodes/{self.key}/audio",
                "headers": [],
            }
            with mock.patch.object(app_module, "MAX_AUDIO_BYTES", 4), mock.patch.object(
                app_module, "MAX_MULTIPART_OVERHEAD", 0
            ):
                await middleware(scope, receive, send)
            return sent

        sent = asyncio.run(scenario())
        self.assertEqual(sent[0]["type"], "http.response.start")
        self.assertEqual(sent[0]["status"], 413)

    def test_validation_persists_immutable_report(self) -> None:
        config = copy.deepcopy(self.fixture["validation_config"])
        response = self.client.post(f"/api/episodes/{self.key}/validate", json={"config": config})
        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertEqual(report["run_id"], "validation-fixture-1")
        self.assertEqual(report["schema_version"], "rebot.validation/1")
        self.assertEqual(report["integrity_status"], "pass")
        self.assertEqual(report["training_eligibility"], "undecided")
        self.assertEqual(self.validator.calls[-1]["bundle"]["episode_key"], self.key)
        self.assertEqual(self.validator.calls[-1]["config"], config)

        stored = self.pipeline.latest(self.key, "validation-fixture-1")
        self.assertEqual(stored["kind"], "validation_report")
        self.assertEqual(stored["revision"], 1)
        self.assertEqual(stored["payload"], report)

        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/validate", json={"config": config}),
            409,
            "revision_conflict",
        )
        self.assertEqual(self.pipeline.latest(self.key, "validation-fixture-1")["revision"], 1)

        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/validate", json={"config": []}),
            422,
            "invalid_request",
        )

    def test_validation_unavailable_and_injected_errors(self) -> None:
        client = TestClient(create_app(self.pipeline), base_url=BASE_URL)
        self.assert_error(
            client.post(f"/api/episodes/{self.key}/validate", json={"config": None}),
            503,
            "unavailable",
        )

        unavailable = FakeValidator(
            error=ValueError({"code": "unavailable", "message": "checker missing", "details": {}})
        )
        client = TestClient(create_app(self.pipeline, validator=unavailable), base_url=BASE_URL)
        self.assert_error(
            client.post(f"/api/episodes/{self.key}/validate", json={"config": None}),
            503,
            "unavailable",
        )

        invalid = FakeValidator(
            error=ValueError({"code": "invalid_record", "message": "bad bundle", "details": {}})
        )
        client = TestClient(create_app(self.pipeline, validator=invalid), base_url=BASE_URL)
        self.assert_error(
            client.post(f"/api/episodes/{self.key}/validate", json={"config": None}),
            422,
            "invalid_record",
        )

    def test_export_preview_and_export_scrub_paths(self) -> None:
        approved = self.seed_approved_annotation()
        draft = copy.deepcopy(self.fixture["phase_draft_payload"])
        self.pipeline.seed_record(
            {
                "schema_version": "rebot.parallel/1",
                "kind": "annotation",
                "record_id": "ann-phase-draft",
                "revision": 1,
                "episode_key": self.key,
                "payload": draft,
            }
        )

        response = self.client.post(
            f"/api/episodes/{self.key}/export-preview", json={"purpose": "annotation_only"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        preview = response.json()
        self.assertIsNone(preview["manifest_path"])
        self.assertIsNone(preview["export_id"])
        self.assertEqual(
            preview["included_records"],
            [{"kind": "annotation", "record_id": approved["record_id"], "revision": approved["revision"]}],
        )
        self.assertEqual(preview["excluded_records"][0]["record_id"], "ann-phase-draft")
        self.assertEqual(preview["excluded_records"][0]["reasons"][0]["code"], "unreviewed")
        self.assertIn("eligibility", preview)
        self.assertEqual(self.pipeline.record_writes, [])

        response = self.client.post(f"/api/episodes/{self.key}/exports", json={"purpose": "annotation_only"})
        self.assertEqual(response.status_code, 200, response.text)
        exported = response.json()
        self.assertIsNone(exported["manifest_path"])
        self.assertIsNotNone(exported["manifest_media_id"])
        self.assertIsNotNone(exported["export_id"])
        manifest = self.client.get(f"/api/media/{exported['manifest_media_id']}")
        self.assertEqual(manifest.status_code, 200)
        self.assertEqual(manifest.json()["export_id"], exported["export_id"])

        response = self.client.post(
            f"/api/episodes/{self.key}/export-preview", json={"purpose": "robot_action_candidate"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["eligibility"]["status"], "blocked")
        self.assertFalse(response.json()["eligibility"]["robot_action_candidate"])

        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/export-preview", json={"purpose": "native_dataset"}),
            422,
            "unsupported_export",
        )
        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/export-preview", json={}),
            422,
            "invalid_record",
        )

    def test_harness_persists_mock_run_and_rejects_bad_runs(self) -> None:
        self.seed_approved_annotation()
        request = copy.deepcopy(self.fixture["harness_request"])

        response = self.client.post(f"/api/episodes/{self.key}/harness", json=request)
        self.assertEqual(response.status_code, 200, response.text)
        run = response.json()
        self.assertEqual(run["mode"], "mock")
        self.assertFalse(run["execution_allowed"])
        self.assertEqual(run["plan"]["status"], "needs_grounding")
        self.assertEqual(run["plan"]["request_id"], request["run_id"])
        self.assertEqual(run["plan"]["plan_id"], f"{request['run_id']}-plan")
        self.assertEqual(self.harness.calls[-1]["annotations"][0]["record_id"], "ann-instruction-1")

        stored = self.pipeline.latest(self.key, request["run_id"])
        self.assertEqual(stored["kind"], "harness_run")
        self.assertEqual(stored["revision"], 1)
        self.assertEqual(stored["payload"], run)

        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/harness", json=request),
            409,
            "revision_conflict",
        )
        self.assertEqual(self.pipeline.latest(self.key, request["run_id"])["revision"], 1)

        wrong_mode = copy.deepcopy(request)
        wrong_mode["run_id"] = "harness-wrong-mode"
        wrong_mode["mode"] = "execute"
        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/harness", json=wrong_mode),
            422,
            "invalid_record",
        )

        bad_ref = copy.deepcopy(request)
        bad_ref["run_id"] = "harness-bad-ref"
        bad_ref["instruction_ref"] = {"record_id": "missing", "revision": 1}
        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/harness", json=bad_ref),
            422,
            "invalid_record",
        )

    def test_harness_unavailable_and_unsafe_result(self) -> None:
        self.seed_approved_annotation()
        request = copy.deepcopy(self.fixture["harness_request"])
        client = TestClient(create_app(self.pipeline), base_url=BASE_URL)
        self.assert_error(
            client.post(f"/api/episodes/{self.key}/harness", json=request),
            503,
            "unavailable",
        )

        class UnsafeHarness(FakeHarness):
            def __call__(self, request, bundle=None, annotations=None):
                run = super().__call__(request, bundle, annotations)
                run["execution_allowed"] = True
                return run

        client = TestClient(create_app(self.pipeline, harness=UnsafeHarness()), base_url=BASE_URL)
        self.assert_error(
            client.post(f"/api/episodes/{self.key}/harness", json=request),
            422,
            "invalid_record",
        )
        self.assertIsNone(self.pipeline.latest(self.key, request["run_id"]))

    def test_origin_and_host_guard_on_writes(self) -> None:
        config = copy.deepcopy(self.fixture["validation_config"])

        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/validate",
                json={"config": config},
                headers={"Origin": "http://evil.example"},
            ),
            403,
            "unsafe_origin",
        )
        self.assertEqual(self.validator.calls, [])

        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/validate",
                json={"config": config},
                headers={"Origin": "http://127.0.0.1:9999"},
            ),
            403,
            "unsafe_origin",
        )
        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/validate",
                json={"config": config},
                headers={"Origin": "https://127.0.0.1:8765"},
            ),
            403,
            "unsafe_origin",
        )
        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/validate",
                json={"config": config},
                headers={"Origin": "http://localhost:8765"},
            ),
            403,
            "unsafe_origin",
        )
        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/validate",
                json={"config": config},
                headers={"Origin": "http://127.0.0.1:99999"},
            ),
            403,
            "unsafe_origin",
        )
        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/validate",
                json={"config": config},
                headers={"Origin": "null"},
            ),
            403,
            "unsafe_origin",
        )
        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/validate",
                json={"config": config},
                headers={"Host": "evil.example"},
            ),
            403,
            "unsafe_origin",
        )

        response = self.client.post(
            f"/api/episodes/{self.key}/validate",
            json={"config": config},
            headers={"Origin": "http://127.0.0.1:8765"},
        )
        self.assertEqual(response.status_code, 200, response.text)

        with mock.patch.object(app_module, "MAX_AUDIO_BYTES", 4), mock.patch.object(
            app_module, "MAX_MULTIPART_OVERHEAD", 0
        ):
            self.assert_error(
                self.client.post(
                    f"/api/episodes/{self.key}/audio",
                    content=b"abcde",
                    headers={
                        "Origin": "http://evil.example",
                        "content-type": "application/json",
                    },
                ),
                403,
                "unsafe_origin",
            )

        self.assert_error(
            self.client.get("/api/episodes", headers={"Host": "evil.example"}),
            403,
            "unsafe_origin",
        )
        self.assert_error(
            self.client.get("/static/app.js", headers={"Host": "evil.example"}),
            403,
            "unsafe_origin",
        )

    def test_unexpected_errors_are_sanitized(self) -> None:
        class ExplodingPipeline(FakePipeline):
            def get_episode(self, episode_key: str):
                raise RuntimeError("secret internal detail")

        client = TestClient(
            create_app(ExplodingPipeline(self.bundle)),
            base_url=BASE_URL,
            raise_server_exceptions=False,
        )
        response = client.get(f"/api/episodes/{self.key}")
        self.assertEqual(response.status_code, 500)
        body = response.json()
        self.assertEqual(body["error"]["code"], "internal_error")
        self.assertNotIn("secret internal detail", response.text)

        class PlainValuePipeline(FakePipeline):
            def list_episodes(self):
                raise ValueError("plain failure")

        client = TestClient(
            create_app(PlainValuePipeline(self.bundle)),
            base_url=BASE_URL,
            raise_server_exceptions=False,
        )
        response = client.get("/api/episodes")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "internal_error")

    def test_static_ui_and_unknown_api_route(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("episode-review", response.text)
        self.assertIn("/static/app.js", response.text)
        self.assertIn("Capabilities &amp; quality", response.text)
        self.assertIn("Simulation provenance", response.text)
        self.assertIn("Controlled fault tests", response.text)
        self.assertIn("Reopen archived export", response.text)
        self.assertIn("Project task ID", response.text)
        self.assertIn("Label validity (pipeline-enforced)", response.text)
        self.assertNotIn('id="episode-video" controls', response.text)
        self.assertIn('id="episode-video" playsinline', response.text)

        response = self.client.get("/static/app.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response.headers["content-type"])
        self.assertIn("createApp", response.text)
        self.assertIn("if (started) return;", response.text)
        self.assertIn("function renderDirtyUi", response.text)
        self.assertNotIn("updateDirtyUi(", response.text)
        self.assertIn("/fault-tests", response.text)
        self.assertIn("/api/exports/", response.text)

        response = self.client.get("/static/styles.css")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/css", response.headers["content-type"])

        self.assert_error(self.client.get("/api/not-a-route"), 404, "not_found")

    def test_json_body_rejects_nonfinite_and_oversized(self) -> None:
        url = f"/api/episodes/{self.key}/records/annotation/ann-json-guard"
        prefix = (
            b'{"payload":{"annotation_kind":"note","text":"x","outcome":"unknown",'
            b'"review_state":"unreviewed","author":"a","extra":'
        )
        for token in (b"NaN", b"Infinity", b"-Infinity"):
            self.assert_error(
                self.client.put(
                    url,
                    content=prefix + token + b'},"expected_revision":0}',
                    headers={"content-type": "application/json"},
                ),
                422,
                "invalid_request",
            )
            self.assertIsNone(self.pipeline.latest(self.key, "ann-json-guard"))

        with mock.patch.object(app_module, "MAX_JSON_BYTES", 64):
            self.assert_error(
                self.client.put(
                    url,
                    content=b'{"payload":"' + b"x" * 128 + b'","expected_revision":0}',
                    headers={"content-type": "application/json"},
                ),
                413,
                "payload_too_large",
            )
        self.assertEqual(self.pipeline.record_writes, [])

    def test_export_scrub_recurses_through_nested_manifest_paths(self) -> None:
        class NestedPathPipeline(FakePipeline):
            def preview_export(self, episode_key: str, purpose: str):
                result = super().preview_export(episode_key, purpose)
                result["nested"] = {
                    "manifest_path": "C:/secret/export.json",
                    "items": [{"manifest_path": "C:/nested/export.json"}],
                }
                return result

        client = TestClient(create_app(NestedPathPipeline(self.bundle)), base_url=BASE_URL)
        response = client.post(
            f"/api/episodes/{self.key}/export-preview", json={"purpose": "annotation_only"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertIsNone(body["manifest_path"])
        self.assertIsNone(body["nested"]["manifest_path"])
        self.assertIsNone(body["nested"]["items"][0]["manifest_path"])
        self.assertNotIn("C:/secret", response.text)
        self.assertNotIn("C:/nested", response.text)

    def test_media_content_type_is_header_safe(self) -> None:
        media_path = self.pipeline.tempdir / "header-safe.bin"
        media_path.write_bytes(b"abcdef")
        self.pipeline.media["ct-newline"] = (media_path, "video/mp4\r\nX-Evil: 1")
        self.pipeline.media["ct-nul"] = (media_path, "video/mp4\x00evil")

        for media_id in ("ct-newline", "ct-nul"):
            response = self.client.get(f"/api/media/{media_id}")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers["content-type"], "video/mp4")
            self.assertNotIn("\r", response.headers["content-type"])
            self.assertNotIn("\n", response.headers["content-type"])
            self.assertNotIn("\x00", response.headers["content-type"])
            self.assertNotIn("x-evil", response.headers)
            self.assertEqual(response.headers["x-content-type-options"], "nosniff")

        self.assert_error(
            self.client.post(
                f"/api/episodes/{self.key}/audio",
                files={"file": ("clip.webm", b"abc", "audio/webm; x=\x01")},
            ),
            422,
            "unsupported_media",
        )
        self.assertEqual(self.pipeline.audio_writes, [])

        response = self.client.post(
            f"/api/episodes/{self.key}/audio",
            files={"file": ("clip.WEBM", b"abc", "AUDIO/WEBM; Codecs=opus")},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["content_type"], "AUDIO/WEBM; Codecs=opus")
        stored = self.client.get(f"/api/media/{response.json()['media_id']}")
        self.assertEqual(stored.status_code, 200)
        self.assertIn("audio/webm", stored.headers["content-type"].lower())

    def test_validator_report_shape_is_enforced(self) -> None:
        def report_for(run_id: str) -> dict:
            return {
                "schema_version": "rebot.parallel/1",
                "run_id": run_id,
                "episode_key": self.key,
                "integrity_status": "pass",
                "outcome": "unknown",
                "training_eligibility": "undecided",
                "checks": [
                    {
                        "check_id": "schema",
                        "required": True,
                        "state": "evaluated",
                        "severity": "pass",
                        "reason": "ok",
                        "metrics": {},
                        "findings": [],
                    }
                ],
            }

        missing_checks = report_for("shape-missing-checks")
        missing_checks.pop("checks")
        checks_not_list = report_for("shape-checks-not-list")
        checks_not_list["checks"] = "schema"
        bad_check_state = report_for("shape-bad-check-state")
        bad_check_state["checks"][0]["state"] = "mystery"
        bad_severity = report_for("shape-bad-severity")
        bad_severity["checks"][0]["severity"] = "great"
        nonfinite_metric = report_for("shape-nonfinite")
        nonfinite_metric["checks"][0]["metrics"] = {"value": float("nan")}
        wrong_episode = report_for("shape-wrong-episode")
        wrong_episode["episode_key"] = "another-episode"

        for report in (
            missing_checks,
            checks_not_list,
            bad_check_state,
            bad_severity,
            nonfinite_metric,
            wrong_episode,
        ):
            client = TestClient(
                create_app(self.pipeline, validator=FakeValidator(report=copy.deepcopy(report))),
                base_url=BASE_URL,
            )
            self.assert_error(
                client.post(f"/api/episodes/{self.key}/validate", json={"config": None}),
                422,
                "invalid_record",
            )
            self.assertIsNone(self.pipeline.latest(self.key, report["run_id"]))
        self.assertEqual(self.pipeline.record_writes, [])

    def test_harness_run_shape_is_enforced(self) -> None:
        def request_for(run_id: str) -> dict:
            return {
                "schema_version": "rebot.parallel/1",
                "run_id": run_id,
                "mode": "mock",
                "prompt": "x",
                "task_id": "task-1",
                "instruction_ref": None,
            }

        class MutatingHarness(FakeHarness):
            def __init__(self, mutate):
                super().__init__()
                self.mutate = mutate

            def __call__(self, request, bundle=None, annotations=None):
                run = super().__call__(request, bundle, annotations)
                self.mutate(run)
                return run

        def drop_plan(run):
            run.pop("plan")

        def bad_action_validation(run):
            run["action_validation"] = {"state": "mystery", "reasons": []}

        def bad_blockers(run):
            run["blockers"] = "none"

        def wrong_episode(run):
            run["episode_key"] = "another-episode"

        def missing_instruction_ref(run):
            run.pop("instruction_ref")

        def nonfinite_plan(run):
            run["plan"]["bad_value"] = float("nan")

        for index, mutate in enumerate(
            (
                drop_plan,
                bad_action_validation,
                bad_blockers,
                wrong_episode,
                missing_instruction_ref,
                nonfinite_plan,
            )
        ):
            run_id = f"shape-harness-{index}"
            client = TestClient(
                create_app(self.pipeline, harness=MutatingHarness(mutate)), base_url=BASE_URL
            )
            self.assert_error(
                client.post(f"/api/episodes/{self.key}/harness", json=request_for(run_id)),
                422,
                "invalid_record",
            )
            self.assertIsNone(self.pipeline.latest(self.key, run_id))

        mismatch_request = request_for("shape-harness-request")
        mismatch_client = TestClient(
            create_app(
                self.pipeline,
                harness=MutatingHarness(lambda run: run.update({"run_id": "different-run"})),
            ),
            base_url=BASE_URL,
        )
        self.assert_error(
            mismatch_client.post(f"/api/episodes/{self.key}/harness", json=mismatch_request),
            422,
            "invalid_record",
        )
        self.assertIsNone(self.pipeline.latest(self.key, "shape-harness-request"))
        self.assertIsNone(self.pipeline.latest(self.key, "different-run"))
        self.assertEqual(self.pipeline.record_writes, [])

    def test_duplicate_create_conflicts_and_keeps_first_record(self) -> None:
        url = f"/api/episodes/{self.key}/records/annotation/ann-double-create"
        payload = copy.deepcopy(self.fixture["phase_draft_payload"])
        first = self.client.put(url, json={"payload": payload, "expected_revision": 0})
        self.assertEqual(first.status_code, 200, first.text)
        changed = copy.deepcopy(payload)
        changed["text"] = "A second create must not overwrite the first."
        self.assert_error(
            self.client.put(url, json={"payload": changed, "expected_revision": 0}),
            409,
            "revision_conflict",
        )
        latest = self.pipeline.latest(self.key, "ann-double-create")
        self.assertEqual(latest["revision"], 1)
        self.assertEqual(latest["payload"]["text"], payload["text"])
        self.assertEqual(len(self.pipeline.record_writes), 1)

    def test_wrong_json_field_types_are_rejected(self) -> None:
        payload = copy.deepcopy(self.fixture["phase_draft_payload"])
        record_url = f"/api/episodes/{self.key}/records/annotation/ann-wrong-types"
        for expected in ("0", True, 1.5):
            self.assert_error(
                self.client.put(record_url, json={"payload": payload, "expected_revision": expected}),
                422,
                "invalid_record",
            )
        for purpose in (5, True, ""):
            self.assert_error(
                self.client.post(
                    f"/api/episodes/{self.key}/export-preview", json={"purpose": purpose}
                ),
                422,
                "invalid_record",
            )
        self.assert_error(
            self.client.post(f"/api/episodes/{self.key}/validate", json={"config": True}),
            422,
            "invalid_request",
        )
        self.assertEqual(self.pipeline.record_writes, [])

    def test_media_range_edge_cases(self) -> None:
        response = self.client.get("/api/media/fixture-wrist", headers={"Range": "bytes=4-"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, b"456789")
        self.assertEqual(response.headers["content-range"], "bytes 4-9/10")

        response = self.client.get("/api/media/fixture-wrist", headers={"Range": "bytes=-3"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, b"789")
        self.assertEqual(response.headers["content-range"], "bytes 7-9/10")

        response = self.client.get("/api/media/fixture-wrist", headers={"Range": "bytes=100-200"})
        self.assertEqual(response.status_code, 416)
        self.assertEqual(response.headers["content-range"], "*/10")
        self.assertEqual(response.content, b"")

        response = self.client.get(
            "/api/media/fixture-wrist", headers={"Range": "bytes=0-1,4-5"}
        )
        self.assertEqual(response.status_code, 206)
        self.assertTrue(response.headers["content-type"].startswith("multipart/byteranges"))
        self.assertNotIn("content-range", response.headers)
        self.assertIn(b"01", response.content)
        self.assertIn(b"45", response.content)

        response = self.client.get("/api/media/fixture-wrist", headers={"Range": "bytes=5-3"})
        self.assertEqual(response.status_code, 400)

    def test_static_ids_and_no_inline_handlers(self) -> None:
        html = (app_module.STATIC_DIR / "index.html").read_text(encoding="utf-8")
        script = (app_module.STATIC_DIR / "app.js").read_text(encoding="utf-8")
        ids = set(re.findall(r'id="([^"]+)"', html))
        used = set(re.findall(r'\$\("([^"]+)"\)', script))
        self.assertEqual(used - ids, set())
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", html))
        self.assertNotIn("javascript:", html.lower())
        self.assertIn("if (started) return;", script)

    def test_fault_tests_route_deep_copies_and_validates_result(self) -> None:
        runner = FakeFaultRunner()
        client = TestClient(
            create_app(self.pipeline, fault_runner=runner), base_url=BASE_URL
        )
        response = client.post(
            f"/api/episodes/{self.key}/fault-tests",
            json={"config": {"run_id": "fault-api-1"}},
        )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["run_id"], "fault-api-1")
        self.assertEqual(result["test_mode"], "controlled_faults")
        self.assertEqual(result["summary"], {"eligible": 3, "detected": 3, "missed": 0, "skipped": 0, "errors": 0})
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(self.pipeline.record_writes, [])

        class SharedBundlePipeline(FakePipeline):
            def get_episode(self, episode_key: str):
                return self.bundle

        shared = SharedBundlePipeline(self.bundle)
        original_duration = shared.bundle["duration_s"]
        original_streams = copy.deepcopy(shared.bundle["streams"])
        mutating = FakeFaultRunner(mutate_bundle=True)
        client = TestClient(create_app(shared, fault_runner=mutating), base_url=BASE_URL)
        response = client.post(f"/api/episodes/{self.key}/fault-tests", json={"config": None})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(shared.bundle["duration_s"], original_duration)
        self.assertEqual(shared.bundle["streams"], original_streams)

        missing = TestClient(create_app(self.pipeline), base_url=BASE_URL)
        self.assert_error(
            missing.post(f"/api/episodes/{self.key}/fault-tests", json={"config": None}),
            503,
            "unavailable",
        )
        self.assert_error(
            client.post(f"/api/episodes/{self.key}/fault-tests", json={"config": []}),
            422,
            "invalid_request",
        )

        class MutatingFaultRunner(FakeFaultRunner):
            def __init__(self, mutate):
                super().__init__()
                self.mutate = mutate

            def __call__(self, bundle, config=None):
                result = super().__call__(bundle, config)
                self.mutate(result)
                return result

        mutations = [
            lambda result: result.update({"cases": "none"}),
            lambda result: result.update({"episode_key": "another-episode"}),
            lambda result: result["summary"].update({"detected": 99}),
            lambda result: result.update({"training_eligible": True}),
            lambda result: result.update({"test_mode": "production"}),
            lambda result: result["baseline_report"].update({"integrity_status": "mystery"}),
        ]
        for index, mutate in enumerate(mutations):
            client = TestClient(
                create_app(self.pipeline, fault_runner=MutatingFaultRunner(mutate)),
                base_url=BASE_URL,
            )
            self.assert_error(
                client.post(
                    f"/api/episodes/{self.key}/fault-tests",
                    json={"config": {"run_id": f"fault-bad-{index}"}},
                ),
                422,
                "invalid_record",
            )
        self.assertEqual(self.pipeline.record_writes, [])

    def test_reopen_export_returns_archived_records_and_scrubs_paths(self) -> None:
        class NestedPathPipeline(FakePipeline):
            def reopen_export(self, export_id: str):
                result = super().reopen_export(export_id)
                result["manifest"]["nested"] = {
                    "path": "C:/secret/manifest.json",
                    "bundle_path": "C:/secret/episode.json",
                }
                result["records"][0]["payload"]["path"] = "C:/secret/annotation.json"
                return result

        pipeline = NestedPathPipeline(self.bundle)
        client = TestClient(create_app(pipeline), base_url=BASE_URL)
        approved = pipeline.seed_record(copy.deepcopy(self.fixture["approved_annotation"]))
        response = client.post(
            f"/api/episodes/{self.key}/exports", json={"purpose": "annotation_only"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        export_id = response.json()["export_id"]

        response = client.get(f"/api/exports/{export_id}")
        self.assertEqual(response.status_code, 200, response.text)
        reopened = response.json()
        self.assertEqual(set(reopened), {"manifest", "records", "assets"})
        self.assertIsNone(reopened["manifest"]["manifest_path"])
        self.assertIsNone(reopened["manifest"]["nested"]["path"])
        self.assertIsNone(reopened["manifest"]["nested"]["bundle_path"])
        self.assertIsNone(reopened["records"][0]["payload"]["path"])
        self.assertNotIn("C:/secret", response.text)
        self.assertEqual(reopened["manifest"]["export_id"], export_id)
        archived = [
            record for record in reopened["records"] if record["record_id"] == approved["record_id"]
        ]
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0]["revision"], approved["revision"])
        self.assertEqual(archived[0]["payload"]["review_state"], "approved")

        changed = copy.deepcopy(approved["payload"])
        changed["text"] = "Edited after export; archived revision must stay stable."
        changed["review_state"] = "unreviewed"
        changed["reviewer"] = None
        edited = client.put(
            f"/api/episodes/{self.key}/records/annotation/{approved['record_id']}",
            json={"payload": changed, "expected_revision": approved["revision"]},
        )
        self.assertEqual(edited.status_code, 200, edited.text)

        response = client.get(f"/api/exports/{export_id}")
        self.assertEqual(response.status_code, 200, response.text)
        still_archived = [
            record
            for record in response.json()["records"]
            if record["record_id"] == approved["record_id"]
        ]
        self.assertEqual(still_archived[0]["revision"], approved["revision"])
        self.assertEqual(still_archived[0]["payload"]["review_state"], "approved")

        self.assert_error(client.get("/api/exports/export-does-not-exist"), 404, "not_found")
        self.assert_error(
            client.get("/api/exports/%2E%2E%5Csecret"), 422, "invalid_record"
        )

    def test_create_app_requires_pipeline(self) -> None:
        with self.assertRaises(TypeError):
            create_app(None)


if __name__ == "__main__":
    unittest.main()
