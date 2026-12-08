import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from .support import make_demo_dataset, make_fixture_source, write_json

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

    def test_prepare_demo_verifies_ten_episodes_and_writes_sources(self):
        from data_pipeline.service import PipelineService

        dataset = make_demo_dataset(self.tmp / "demo-dataset", episodes=10)
        sources_out = self.tmp / "demo-sources.json"
        completed, payload = self._run(
            "prepare-demo",
            "--data-root",
            str(dataset),
            "--sources-out",
            str(sources_out),
            "--revision",
            "975f14991f6d944f8ae418512998a66a0151e40a",
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertTrue(payload["ready"])
        self.assertEqual(payload["episode_count"], 10)
        self.assertEqual(payload["verified_episode_count"], 10)
        self.assertEqual(
            {camera["camera_id"] for camera in payload["cameras"]},
            {"wrist", "external"},
        )
        self.assertTrue(all(camera["availability"] == "available" for camera in payload["cameras"]))

        document = json.loads(sources_out.read_text(encoding="utf-8"))
        self.assertEqual(len(document["sources"]), 1)
        source = document["sources"][0]
        self.assertEqual(source["kind"], "lerobot")
        self.assertEqual(source["population"], "physical")
        self.assertEqual(source["permissions"], "unverified")
        service = PipelineService(self.tmp / "demo-workspace", document["sources"])
        self.assertEqual(len(service.list_episodes()), 10)
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(len(bundle["streams"]["state"]["names"]), 6)
        self.assertEqual(bundle["streams"]["state"]["units"][0], "deg")
        self.assertEqual(bundle["streams"]["state"]["units"][-1], "normalized_percent")
        self.assertEqual(len(bundle["cameras"]), 2)

    def test_prepare_demo_reports_not_ready_but_writes_configuration(self):
        dataset = make_demo_dataset(self.tmp / "short-dataset", episodes=2)
        sources_out = self.tmp / "short-sources.json"
        completed, payload = self._run(
            "prepare-demo",
            "--data-root",
            str(dataset),
            "--sources-out",
            str(sources_out),
        )
        self.assertEqual(completed.returncode, 3, completed.stdout + completed.stderr)
        self.assertFalse(payload["ready"])
        failed = {
            check["check_id"] for check in payload["checks"] if not check["passed"]
        }
        self.assertIn("episode_metadata", failed)
        self.assertTrue(sources_out.is_file())

    def test_prepare_demo_missing_root_is_structured(self):
        completed, payload = self._run(
            "prepare-demo",
            "--data-root",
            str(self.tmp / "absent-dataset"),
            "--sources-out",
            str(self.tmp / "sources.json"),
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
