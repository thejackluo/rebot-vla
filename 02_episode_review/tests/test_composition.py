from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import run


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
        for entry in list(sys.path):
            if str(self.tempdir) in entry:
                sys.path.remove(entry)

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
        pipeline, validator, harness = run.compose(
            sources, self.tempdir / "workspace", repo_root=self.tempdir
        )
        self.assertEqual(pipeline.sources, sources)
        self.assertEqual(str(pipeline.workspace_root), str(self.tempdir / "workspace"))
        self.assertIsNone(validator)
        self.assertIsNone(harness)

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
            "    return {'run_id': 'v1', 'bundle': bundle, 'config': config}\n",
        )
        self._write("04_vla_harness/vla_harness/__init__.py", "")
        self._write(
            "04_vla_harness/vla_harness/service.py",
            "def run_harness(request, bundle=None, annotations=None):\n"
            "    return {'run_id': request['run_id']}\n",
        )
        pipeline, validator, harness = run.compose(
            [self._source_entry()], self.tempdir / "workspace", repo_root=self.tempdir
        )
        self.assertIsNotNone(pipeline)
        self.assertTrue(callable(validator))
        self.assertTrue(callable(harness))
        self.assertEqual(validator({"episode_key": "e"}, {"run_id": "r"})["config"], {"run_id": "r"})
        self.assertEqual(harness({"run_id": "h"})["run_id"], "h")

    def test_parse_args_defaults_and_loopback_guard(self) -> None:
        args = run.parse_args(["--sources", "s.json", "--workspace", "w"])
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 8765)
        with self.assertRaises(SystemExit):
            run.parse_args(["--sources", "s.json", "--workspace", "w", "--host", "0.0.0.0"])
        with self.assertRaises(SystemExit):
            run.parse_args(["--sources", "s.json", "--workspace", "w", "--port", "0"])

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
