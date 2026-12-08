import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .support import make_fixture_source, write_json

COMPONENT = Path(__file__).resolve().parents[1]
RUN = COMPONENT / "run.py"


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.workspace = self.tmp / "workspace"
        self.fixture = self.tmp / "fixture"
        self.source = make_fixture_source(self.fixture)
        self.sources_file = write_json(self.tmp / "sources.json", {"sources": [self.source]})

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *args):
        completed = subprocess.run(
            [sys.executable, str(RUN), *args],
            cwd=str(self.tmp),
            capture_output=True,
            text=True,
            timeout=180,
        )
        payload = None
        if completed.stdout.strip():
            payload = json.loads(completed.stdout)
        return completed, payload

    def test_inspect_lists_sources_and_episodes_without_local_paths(self):
        completed, payload = self._run(
            "inspect", "--sources", str(self.sources_file), "--workspace", str(self.workspace)
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["command"], "inspect")
        self.assertEqual(payload["episode_count"], 1)
        self.assertEqual(payload["sources"][0]["kind"], "fixture")
        self.assertNotIn("root", payload["sources"][0])
        self.assertNotIn("path", payload["sources"][0])

    def test_export_command_writes_a_manifest(self):
        completed, payload = self._run(
            "inspect", "--sources", str(self.sources_file), "--workspace", str(self.workspace)
        )
        episode_key = payload["episodes"][0]["episode_key"]

        export, result = self._run(
            "export",
            "--sources",
            str(self.sources_file),
            "--workspace",
            str(self.workspace),
            "--episode",
            episode_key,
            "--purpose",
            "annotation_only",
        )
        self.assertEqual(export.returncode, 0, export.stderr)
        self.assertTrue(result["ok"])
        self.assertEqual(result["export"]["purpose"], "annotation_only")
        self.assertTrue(Path(result["export"]["manifest_path"]).is_file())

    def test_missing_sources_file_and_bad_shape_are_structured_errors(self):
        completed, payload = self._run(
            "inspect", "--sources", str(self.tmp / "absent.json"), "--workspace", str(self.workspace)
        )
        self.assertEqual(completed.returncode, 2)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "not_found")

        bad = write_json(self.tmp / "bad.json", {"not_sources": []})
        completed, payload = self._run(
            "inspect", "--sources", str(bad), "--workspace", str(self.workspace)
        )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(payload["error"]["code"], "invalid_record")

    def test_unknown_episode_is_a_structured_not_found(self):
        completed, payload = self._run(
            "export",
            "--sources",
            str(self.sources_file),
            "--workspace",
            str(self.workspace),
            "--episode",
            "ep-unknown",
            "--purpose",
            "annotation_only",
        )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(payload["error"]["code"], "not_found")


class ImportIsolationTests(unittest.TestCase):
    def test_pipeline_imports_no_sibling_milestone(self):
        import data_pipeline  # noqa: F401
        import data_pipeline.exports  # noqa: F401
        import data_pipeline.service  # noqa: F401
        import sys

        for sibling in ("episode_review", "data_checker", "vla_harness"):
            self.assertNotIn(sibling, sys.modules)


if __name__ == "__main__":
    unittest.main()
