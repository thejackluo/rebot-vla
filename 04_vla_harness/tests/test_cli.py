"""CLI evidence, error-preservation, and overwrite-refusal tests."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import (
    approved_annotations,
    fixture_bundle,
    harness_request,
)
from vla_harness.service import run_harness

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "run.py"


def write_json(path: Path, value: object) -> bytes:
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path.write_bytes(raw)
    return raw


class CliTests(unittest.TestCase):
    def invoke(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RUNNER), *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

    def test_success_preserves_raw_inputs_and_result(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            request = harness_request()
            bundle = fixture_bundle()
            annotations = approved_annotations()
            request_path = base / "request.json"
            episode_path = base / "episode.json"
            annotations_path = base / "annotations.json"
            request_raw = write_json(request_path, request)
            episode_raw = write_json(episode_path, bundle)
            annotations_raw = write_json(annotations_path, annotations)
            out = base / "runs"

            completed = self.invoke(
                "--request",
                str(request_path),
                "--episode",
                str(episode_path),
                "--annotations",
                str(annotations_path),
                "--out",
                str(out),
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            run_dir = out / "harness-fixture-1"
            self.assertTrue(run_dir.is_dir())
            self.assertFalse((run_dir / "errors.json").exists())

            self.assertEqual((run_dir / "request.json").read_bytes(), request_raw)
            self.assertEqual((run_dir / "episode.json").read_bytes(), episode_raw)
            self.assertEqual(
                (run_dir / "annotations.json").read_bytes(), annotations_raw
            )

            result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(
                result, run_harness(request, bundle=bundle, annotations=annotations)
            )
            self.assertEqual(result["plan"]["status"], "needs_grounding")
            self.assertEqual(result["action_validation"]["state"], "skipped")
            self.assertIs(result["execution_allowed"], False)

            config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(config["mode"], "mock")
            self.assertEqual(config["run_id"], "harness-fixture-1")
            self.assertEqual(
                config["service"], "vla_harness.service.run_harness"
            )
            self.assertIs(config["execution_allowed"], False)
            self.assertEqual(config["inputs"]["episode"], str(episode_path))

            log = (run_dir / "run.log").read_text(encoding="utf-8")
            self.assertIn("mode: mock", log)
            self.assertIn("plan.status=needs_grounding", log)
            self.assertIn("execution_allowed=false", log)
            self.assertNotIn("latency", log.lower())
            self.assertNotIn("inference", log.lower())

    def test_existing_run_directory_is_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            request_path = base / "request.json"
            write_json(request_path, harness_request(instruction_ref=None))
            out = base / "runs"

            first = self.invoke(
                "--request", str(request_path), "--out", str(out)
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            run_dir = out / "harness-fixture-1"
            result_before = (run_dir / "result.json").read_bytes()
            log_before = (run_dir / "run.log").read_bytes()

            second = self.invoke(
                "--request", str(request_path), "--out", str(out)
            )

            self.assertEqual(second.returncode, 3)
            self.assertIn("refusing to overwrite", second.stderr)
            self.assertEqual((run_dir / "result.json").read_bytes(), result_before)
            self.assertEqual((run_dir / "run.log").read_bytes(), log_before)

    def test_domain_error_is_preserved_without_result(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            request = harness_request(mode="offline_model", instruction_ref=None)
            request_path = base / "request.json"
            request_raw = write_json(request_path, request)
            out = base / "runs"

            completed = self.invoke(
                "--request", str(request_path), "--out", str(out)
            )

            self.assertEqual(completed.returncode, 1)
            self.assertIn("unsupported_mode", completed.stderr)
            run_dir = out / "harness-fixture-1"
            self.assertFalse((run_dir / "result.json").exists())
            error = json.loads((run_dir / "errors.json").read_text(encoding="utf-8"))
            self.assertEqual(error["error"]["code"], "unsupported_mode")
            self.assertEqual((run_dir / "request.json").read_bytes(), request_raw)
            log = (run_dir / "run.log").read_text(encoding="utf-8")
            self.assertIn("error: unsupported_mode", log)

    def test_binding_requires_context_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            request_path = base / "request.json"
            write_json(request_path, harness_request())
            out = base / "runs"

            completed = self.invoke(
                "--request", str(request_path), "--out", str(out)
            )

            self.assertEqual(completed.returncode, 1)
            self.assertIn("missing_context", completed.stderr)
            run_dir = out / "harness-fixture-1"
            self.assertFalse((run_dir / "result.json").exists())
            error = json.loads((run_dir / "errors.json").read_text(encoding="utf-8"))
            self.assertEqual(error["error"]["code"], "missing_context")
            self.assertEqual(
                error["error"]["details"]["missing"], ["episode", "annotations"]
            )

    def test_invalid_context_json_preserves_raw_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            request_path = base / "request.json"
            annotations_path = base / "annotations.json"
            write_json(request_path, harness_request(instruction_ref=None))
            bad_raw = b"{not valid json\n"
            annotations_path.write_bytes(bad_raw)
            out = base / "runs"

            completed = self.invoke(
                "--request",
                str(request_path),
                "--annotations",
                str(annotations_path),
                "--out",
                str(out),
            )

            self.assertEqual(completed.returncode, 1)
            run_dir = out / "harness-fixture-1"
            self.assertFalse((run_dir / "result.json").exists())
            error = json.loads((run_dir / "errors.json").read_text(encoding="utf-8"))
            self.assertEqual(error["error"]["code"], "invalid_input_json")
            self.assertEqual((run_dir / "annotations.json").read_bytes(), bad_raw)

    def test_invalid_request_json_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            request_path = base / "request.json"
            request_path.write_text("{not valid json", encoding="utf-8")
            out = base / "runs"

            completed = self.invoke(
                "--request", str(request_path), "--out", str(out)
            )

            self.assertEqual(completed.returncode, 2)
            self.assertFalse(out.exists())

    def test_unsafe_run_id_refused_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            request = harness_request(instruction_ref=None, run_id="../escape")
            request_path = base / "request.json"
            write_json(request_path, request)
            out = base / "runs"

            completed = self.invoke(
                "--request", str(request_path), "--out", str(out)
            )

            self.assertEqual(completed.returncode, 2)
            self.assertFalse(out.exists())
            self.assertFalse((base / "escape").exists())

    def test_distinct_run_ids_create_separate_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            out = base / "runs"
            for run_id in ("run-a", "run-b"):
                request_path = base / f"{run_id}.json"
                write_json(
                    request_path,
                    harness_request(instruction_ref=None, run_id=run_id),
                )
                completed = self.invoke(
                    "--request", str(request_path), "--out", str(out)
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)

            self.assertTrue((out / "run-a" / "result.json").is_file())
            self.assertTrue((out / "run-b" / "result.json").is_file())


if __name__ == "__main__":
    unittest.main()
