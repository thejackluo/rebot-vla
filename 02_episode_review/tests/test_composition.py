from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import run
from fastapi.testclient import TestClient

from episode_review import create_app


def _clean_sibling_modules() -> None:
    for name in list(sys.modules):
        if name.split(".", 1)[0] in {"data_pipeline", "data_checker", "vla_harness"}:
            del sys.modules[name]


class CompositionTestCase(unittest.TestCase):
    def setUp(self) -> None:
        _clean_sibling_modules()
        self.tempdir = Path(tempfile.mkdtemp(prefix="episode-review-compose-"))

    def tearDown(self) -> None:
        _clean_sibling_modules()
        root = self.tempdir.resolve()
        for entry in list(sys.path):
            try:
                if entry and Path(entry).resolve().is_relative_to(root):
                    sys.path.remove(entry)
            except (OSError, RuntimeError):
                continue

    def _write(self, relative: str, text: str) -> Path:
        path = self.tempdir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _write_sources(self, data) -> Path:
        path = self.tempdir / "sources.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def _source_entry(self) -> dict:
        return {
            "source_id": "fixture-source",
            "kind": "fixture",
            "root": str(self.tempdir / "source"),
            "revision": "fixture-v1",
            "population": "synthetic_fixture",
            "permissions": "permitted",
            "profile": None,
        }

    def test_load_sources_accepts_list_and_wrapper(self) -> None:
        entry = self._source_entry()
        path = self._write_sources([entry])
        self.assertEqual(run.load_sources(path), [entry])

        path = self._write_sources({"sources": [entry]})
        self.assertEqual(run.load_sources(path), [entry])

        simulation = {**entry, "kind": "simulation_export", "population": "simulation"}
        path = self._write_sources([simulation])
        self.assertEqual(run.load_sources(path), [simulation])

    def test_load_sources_rejects_invalid_files(self) -> None:
        path = self.tempdir / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(run.StartupError):
            run.load_sources(path)

        path = self._write_sources({"not_sources": []})
        with self.assertRaises(run.StartupError):
            run.load_sources(path)

        path = self._write_sources([])
        with self.assertRaises(run.StartupError):
            run.load_sources(path)

        path = self._write_sources([{"source_id": "x"}])
        with self.assertRaises(run.StartupError):
            run.load_sources(path)

        with self.assertRaises(run.StartupError):
            run.load_sources(self.tempdir / "missing.json")

    def test_load_sources_rejects_invalid_semantics(self) -> None:
        binary = self.tempdir / "binary.json"
        binary.write_bytes(b"\xff\xfe\x00")
        with self.assertRaises(run.StartupError):
            run.load_sources(binary)

        base = self._source_entry()
        invalid_entries = [
            {**base, "kind": "unknown_kind"},
            {**base, "kind": []},
            {**base, "population": "robot"},
            {**base, "population": []},
            {**base, "permissions": "anyone"},
            {**base, "permissions": {}},
            {**base, "source_id": 5},
            {**base, "root": ""},
            {**base, "revision": "   "},
            {**base, "profile": 5},
            [base, dict(base)],
        ]
        for index, data in enumerate(invalid_entries):
            path = self.tempdir / f"invalid-{index}.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(run.StartupError):
                run.load_sources(path)

    def test_compose_avoids_case_variant_duplicate_sys_path(self) -> None:
        self._write("01_data_pipeline/data_pipeline/__init__.py", "")
        self._write(
            "01_data_pipeline/data_pipeline/service.py",
            "class PipelineService:\n"
            "    def __init__(self, workspace_root, sources):\n"
            "        self.workspace_root = workspace_root\n",
        )
        pipeline_root = (self.tempdir / "01_data_pipeline").resolve()
        normalized = os.path.normcase(str(pipeline_root))
        sys.path.insert(0, os.path.normcase(str(pipeline_root)))
        try:
            run.compose(
                [self._source_entry()],
                self.tempdir / "workspace",
                repo_root=self.tempdir,
            )
            matches = [
                entry
                for entry in sys.path
                if os.path.normcase(os.path.abspath(entry or os.curdir)) == normalized
            ]
            self.assertEqual(len(matches), 1)
        finally:
            sys.path[:] = [
                entry
                for entry in sys.path
                if os.path.normcase(os.path.abspath(entry or os.curdir)) != normalized
            ]

    def test_resolve_sibling_roots(self) -> None:
        roots = run.resolve_sibling_roots(self.tempdir)
        self.assertEqual(roots["pipeline"], self.tempdir / "01_data_pipeline")
        self.assertEqual(roots["validator"], self.tempdir / "03_validation_harness")
        self.assertEqual(roots["harness"], self.tempdir / "04_vla_harness")

    def test_compose_missing_pipeline_is_clear_startup_error(self) -> None:
        with self.assertRaises(run.StartupError) as caught:
            run.compose([self._source_entry()], self.tempdir / "workspace", repo_root=self.tempdir)
        self.assertIn("Data pipeline is unavailable", str(caught.exception))
        self.assertIn("PipelineService", str(caught.exception))

    def test_compose_with_real_sibling_shapes_and_optional_missing(self) -> None:
        self._write(
            "01_data_pipeline/data_pipeline/__init__.py",
            "",
        )
        self._write(
            "01_data_pipeline/data_pipeline/service.py",
            "class PipelineService:\n"
            "    def __init__(self, workspace_root, sources):\n"
            "        self.workspace_root = workspace_root\n"
            "        self.sources = sources\n",
        )
        sources = [self._source_entry()]
        pipeline, validator, harness, fault_runner = run.compose(
            sources, self.tempdir / "workspace", repo_root=self.tempdir
        )
        self.assertEqual(pipeline.sources, sources)
        self.assertEqual(str(pipeline.workspace_root), str(self.tempdir / "workspace"))
        self.assertIsNone(validator)
        self.assertIsNone(harness)
        self.assertIsNone(fault_runner)

    def test_compose_refuses_module_from_wrong_root(self) -> None:
        foreign = Path(tempfile.mkdtemp(prefix="episode-review-foreign-"))
        try:
            foreign_package = foreign / "data_pipeline"
            foreign_package.mkdir(parents=True)
            (foreign_package / "__init__.py").write_text("", encoding="utf-8")
            (foreign_package / "service.py").write_text(
                "class PipelineService:\n"
                "    def __init__(self, workspace_root, sources):\n"
                "        self.workspace_root = workspace_root\n",
                encoding="utf-8",
            )
            sys.path.insert(0, str(foreign))
            importlib.import_module("data_pipeline.service")

            self._write("01_data_pipeline/data_pipeline/__init__.py", "")
            self._write(
                "01_data_pipeline/data_pipeline/service.py",
                "class PipelineService:\n"
                "    def __init__(self, workspace_root, sources):\n"
                "        self.workspace_root = workspace_root\n",
            )
            with self.assertRaises(run.StartupError) as caught:
                run.compose(
                    [self._source_entry()],
                    self.tempdir / "workspace",
                    repo_root=self.tempdir,
                )
            self.assertIn("outside its assigned root", str(caught.exception))
        finally:
            if str(foreign) in sys.path:
                sys.path.remove(str(foreign))
            _clean_sibling_modules()

    def test_compose_loads_optional_validator_and_harness(self) -> None:
        self._write("01_data_pipeline/data_pipeline/__init__.py", "")
        self._write(
            "01_data_pipeline/data_pipeline/service.py",
            "class PipelineService:\n"
            "    def __init__(self, workspace_root, sources):\n"
            "        self.workspace_root = workspace_root\n"
            "        self.sources = sources\n",
        )
        self._write("03_validation_harness/data_checker/__init__.py", "")
        self._write(
            "03_validation_harness/data_checker/validation.py",
            "def validate_episode(bundle, config=None):\n"
            "    return {'run_id': 'v1', 'bundle': bundle, 'config': config}\n"
            "def run_fault_suite(bundle, config=None):\n"
            "    return {'run_id': 'f1', 'bundle': bundle, 'config': config}\n",
        )
        self._write("04_vla_harness/vla_harness/__init__.py", "")
        self._write(
            "04_vla_harness/vla_harness/service.py",
            "def run_harness(request, bundle=None, annotations=None):\n"
            "    return {'run_id': request['run_id']}\n",
        )
        pipeline, validator, harness, fault_runner = run.compose(
            [self._source_entry()], self.tempdir / "workspace", repo_root=self.tempdir
        )
        self.assertIsNotNone(pipeline)
        self.assertTrue(callable(validator))
        self.assertTrue(callable(harness))
        self.assertTrue(callable(fault_runner))
        self.assertEqual(validator({"episode_key": "e"}, {"run_id": "r"})["config"], {"run_id": "r"})
        self.assertEqual(harness({"run_id": "h"})["run_id"], "h")
        self.assertEqual(fault_runner({"episode_key": "e"}, {"run_id": "f"})["config"], {"run_id": "f"})

    def test_demo_composition_requires_all_real_services(self) -> None:
        self._write("01_data_pipeline/data_pipeline/__init__.py", "")
        self._write(
            "01_data_pipeline/data_pipeline/service.py",
            "class PipelineService:\n"
            "    def __init__(self, workspace_root, sources):\n"
            "        self.workspace_root = workspace_root\n"
            "        self.sources = sources\n",
        )
        with self.assertRaises(run.StartupError) as caught:
            run.compose(
                [self._source_entry()],
                self.tempdir / "workspace",
                repo_root=self.tempdir,
                demo=True,
            )
        message = str(caught.exception)
        self.assertIn("--demo requires", message)
        self.assertIn("validate_episode", message)
        self.assertIn("run_fault_suite", message)
        self.assertIn("run_harness", message)

    def test_demo_composition_requires_physical_media(self) -> None:
        self._write("03_validation_harness/data_checker/__init__.py", "")
        self._write(
            "03_validation_harness/data_checker/validation.py",
            "def validate_episode(bundle, config=None):\n    return {}\n"
            "def run_fault_suite(bundle, config=None):\n    return {}\n",
        )
        self._write("04_vla_harness/vla_harness/__init__.py", "")
        self._write(
            "04_vla_harness/vla_harness/service.py",
            "def run_harness(request, bundle=None, annotations=None):\n    return {}\n",
        )

        media_one = self.tempdir / "one.mp4"
        media_two = self.tempdir / "two.mp4"
        media_one.write_bytes(b"one")
        media_two.write_bytes(b"two")

        def write_pipeline(population: str, camera_count: int, paths: list[Path]) -> None:
            cameras = ", ".join(
                "{'media_id': 'media-%d', 'availability': 'available'}" % index
                for index in range(camera_count)
            )
            resolver = ", ".join(
                "'media-%d': %r" % (index, str(paths[index % len(paths)]))
                for index in range(camera_count)
            )
            self._write("01_data_pipeline/data_pipeline/__init__.py", "")
            self._write(
                "01_data_pipeline/data_pipeline/service.py",
                "class PipelineService:\n"
                "    def __init__(self, workspace_root, sources):\n"
                "        self.workspace_root = workspace_root\n"
                "    def list_episodes(self):\n"
                "        return [{'episode_key': 'ep-demo'}]\n"
                "    def get_episode(self, episode_key):\n"
                "        return {'episode_key': 'ep-demo',\n"
                "                'source': {'population': %r},\n"
                "                'cameras': [%s]}\n"
                "    def resolve_media(self, media_id):\n"
                "        paths = {%s}\n"
                "        return {'path': paths[media_id], 'content_type': 'video/mp4'}\n"
                % (population, cameras, resolver),
            )
            _clean_sibling_modules()

        write_pipeline("synthetic_fixture", 2, [media_one, media_two])
        with self.assertRaises(run.StartupError) as caught:
            run.compose(
                [self._source_entry()],
                self.tempdir / "workspace-one",
                repo_root=self.tempdir,
                demo=True,
            )
        self.assertIn("physical", str(caught.exception))

        write_pipeline("physical", 1, [media_one])
        with self.assertRaises(run.StartupError) as caught:
            run.compose(
                [self._source_entry()],
                self.tempdir / "workspace-two",
                repo_root=self.tempdir,
                demo=True,
            )
        self.assertIn("two available", str(caught.exception))

        missing = self.tempdir / "missing.mp4"
        write_pipeline("physical", 2, [media_one, missing])
        with self.assertRaises(run.StartupError) as caught:
            run.compose(
                [self._source_entry()],
                self.tempdir / "workspace-three",
                repo_root=self.tempdir,
                demo=True,
            )
        self.assertIn("does not exist", str(caught.exception))

        write_pipeline("physical", 2, [media_one, media_two])
        pipeline, validator, harness, fault_runner = run.compose(
            [self._source_entry()],
            self.tempdir / "workspace-ok",
            repo_root=self.tempdir,
            demo=True,
        )
        self.assertIsNotNone(pipeline)
        self.assertTrue(callable(validator))
        self.assertTrue(callable(fault_runner))
        self.assertTrue(callable(harness))

    def test_composed_launcher_and_app_serve_requests_together(self) -> None:
        self._write("01_data_pipeline/data_pipeline/__init__.py", "")
        self._write(
            "01_data_pipeline/data_pipeline/service.py",
            "class PipelineService:\n"
            "    def __init__(self, workspace_root, sources):\n"
            "        self.workspace_root = workspace_root\n"
            "        self.sources = sources\n"
            "        self.records = []\n"
            "    def list_episodes(self):\n"
            "        return [{'episode_key': 'ep-fixture', 'source_id': 'fixture-source',\n"
            "                 'task_text': 'Pick up the vial and place it in the rack.',\n"
            "                 'duration_s': 5.0, 'outcome': 'unknown'}]\n"
            "    def get_episode(self, episode_key):\n"
            "        if episode_key != 'ep-fixture':\n"
            "            raise ValueError({'code': 'not_found', 'message': 'missing', 'details': {}})\n"
            "        return {'schema_version': 'rebot.parallel/1', 'episode_key': 'ep-fixture',\n"
            "                'source': {'source_id': 'fixture-source', 'revision': 'r1',\n"
            "                           'kind': 'fixture', 'population': 'synthetic_fixture',\n"
            "                           'permissions': 'permitted', 'hashes': {}},\n"
            "                'episode_index': 0, 'duration_s': 5.0, 'fps': 30.0,\n"
            "                'task': {'task_id': 'task-1', 'instruction_id': 'i1',\n"
            "                         'instruction_revision': 1,\n"
            "                         'text': 'Pick up the vial and place it in the rack.',\n"
            "                         'native_task_index': None, 'provenance': 'fixture'},\n"
            "                'outcome': 'unknown', 'streams': {}, 'cameras': [],\n"
            "                'capabilities': {}, 'quality_events': []}\n"
            "    def get_records(self, episode_key):\n"
            "        return list(self.records)\n"
            "    def save_record(self, kind, record_id, episode_key, payload, expected_revision):\n"
            "        record = {'schema_version': 'rebot.parallel/1', 'kind': kind,\n"
            "                  'record_id': record_id, 'revision': expected_revision + 1,\n"
            "                  'episode_key': episode_key, 'payload': payload}\n"
            "        self.records.append(record)\n"
            "        return record\n",
        )
        self._write("03_validation_harness/data_checker/__init__.py", "")
        self._write(
            "03_validation_harness/data_checker/validation.py",
            "def validate_episode(bundle, config=None):\n"
            "    return {'schema_version': 'rebot.validation/1',\n"
            "            'run_id': 'v1', 'episode_key': bundle['episode_key'],\n"
            "            'integrity_status': 'pass', 'outcome': 'unknown',\n"
            "            'training_eligibility': 'undecided', 'checks': []}\n",
        )
        self._write("04_vla_harness/vla_harness/__init__.py", "")
        self._write(
            "04_vla_harness/vla_harness/service.py",
            "def run_harness(request, bundle=None, annotations=None):\n"
            "    return {'schema_version': 'rebot.parallel/1', 'run_id': request['run_id'],\n"
            "            'episode_key': bundle['episode_key'], 'mode': 'mock',\n"
            "            'instruction_ref': None,\n"
            "            'plan': {'status': 'unsupported', 'blockers': []},\n"
            "            'action_validation': {'state': 'skipped', 'reasons': []},\n"
            "            'mock_action': None, 'execution_allowed': False, 'blockers': []}\n",
        )

        pipeline, validator, harness, fault_runner = run.compose(
            [self._source_entry()], self.tempdir / "workspace", repo_root=self.tempdir
        )
        client = TestClient(
            create_app(pipeline, validator=validator, harness=harness, fault_runner=fault_runner),
            base_url="http://127.0.0.1:8765",
        )

        self.assertEqual(client.get("/").status_code, 200)
        episodes = client.get("/api/episodes")
        self.assertEqual(episodes.status_code, 200)
        self.assertEqual(episodes.json()[0]["episode_key"], "ep-fixture")

        validation = client.post("/api/episodes/ep-fixture/validate", json={"config": None})
        self.assertEqual(validation.status_code, 200, validation.text)
        self.assertEqual(validation.json()["run_id"], "v1")
        self.assertEqual(pipeline.records[0]["kind"], "validation_report")

        run_request = {
            "schema_version": "rebot.parallel/1",
            "run_id": "harness-composed-1",
            "mode": "mock",
            "prompt": "unsupported prompt",
            "task_id": "task-1",
            "instruction_ref": None,
        }
        harness_response = client.post("/api/episodes/ep-fixture/harness", json=run_request)
        self.assertEqual(harness_response.status_code, 200, harness_response.text)
        self.assertFalse(harness_response.json()["execution_allowed"])
        self.assertEqual(pipeline.records[-1]["kind"], "harness_run")

    def test_parse_args_defaults_and_loopback_guard(self) -> None:
        args = run.parse_args(["--sources", "s.json", "--workspace", "w"])
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 8765)
        self.assertFalse(args.demo)
        args = run.parse_args(["--sources", "s.json", "--workspace", "w", "--demo"])
        self.assertTrue(args.demo)
        with self.assertRaises(SystemExit):
            run.parse_args(["--sources", "s.json", "--workspace", "w", "--host", "0.0.0.0"])
        with self.assertRaises(SystemExit):
            run.parse_args(["--sources", "s.json", "--workspace", "w", "--port", "0"])

    def test_main_reports_app_construction_failure_without_traceback(self) -> None:
        path = self._write_sources([self._source_entry()])
        stderr = io.StringIO()
        with mock.patch.object(run, "compose", return_value=(object(), None, None, None)), mock.patch(
            "episode_review.create_app", side_effect=RuntimeError("boom")
        ), contextlib.redirect_stderr(stderr):
            code = run.main(
                [
                    "--sources",
                    str(path),
                    "--workspace",
                    str(self.tempdir / "workspace"),
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("episode-review startup error", stderr.getvalue())
        self.assertIn("boom", stderr.getvalue())

    def test_main_reports_missing_pipeline_without_traceback(self) -> None:
        path = self._write_sources([self._source_entry()])
        stderr = io.StringIO()
        with mock.patch.object(run, "REPO_ROOT", self.tempdir), contextlib.redirect_stderr(stderr):
            code = run.main(
                [
                    "--sources",
                    str(path),
                    "--workspace",
                    str(self.tempdir / "workspace"),
                    "--port",
                    "8765",
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("episode-review startup error", stderr.getvalue())
        self.assertIn("Data pipeline is unavailable", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
