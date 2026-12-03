from __future__ import annotations

import asyncio
import copy
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from episode_review import create_app
from episode_review import app as app_module
from tests.fakes import FakeHarness, FakePipeline, FakeValidator, load_fixture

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

        response = self.client.get("/api/episodes", headers={"Host": "evil.example"})
        self.assertEqual(response.status_code, 200)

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
        self.assertNotIn('id="episode-video" controls', response.text)
        self.assertIn('id="episode-video" playsinline', response.text)

        response = self.client.get("/static/app.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response.headers["content-type"])
        self.assertIn("createApp", response.text)
        self.assertIn("if (started) return;", response.text)

        response = self.client.get("/static/styles.css")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/css", response.headers["content-type"])

        self.assert_error(self.client.get("/api/not-a-route"), 404, "not_found")

    def test_create_app_requires_pipeline(self) -> None:
        with self.assertRaises(TypeError):
            create_app(None)


if __name__ == "__main__":
    unittest.main()
