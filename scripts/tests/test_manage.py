from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import socket
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import manage


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rebot launcher with spaces ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.python = manage.environment_python(self.root)
        self.python.parent.mkdir(parents=True)
        self.python.touch()
        self.cli = self.root / "01_data_pipeline" / "run.py"
        self.cli.parent.mkdir()
        self.cli.touch()
        self.sources = self.root / "local_data" / "sources.json"
        self.data = self.root / "local_data" / "dataset"

    def result(self, command, ready, code=0):
        pending = Path(command[command.index("--sources-out") + 1])
        pending.write_text('{"sources": ["new registration"]}', encoding="utf-8")
        return subprocess.CompletedProcess(
            command, code, json.dumps({"ready": ready, "ok": ready, "episode_count": 10}), "",
        )

    def test_environment_paths_on_both_platforms(self):
        self.assertEqual(manage.environment_python(self.root, True), self.root / ".venv/Scripts/python.exe")
        self.assertEqual(manage.environment_python(self.root, False), self.root / ".venv/bin/python")

    def test_relative_options_are_repo_relative_not_cwd_relative(self):
        self.assertEqual(manage.local_path(self.root, "data with spaces"), self.root / "data with spaces")

    def test_absolute_paths_are_preserved(self):
        self.assertEqual(manage.local_path(self.root, str(self.data)), self.data)

    def test_missing_environment_is_actionable(self):
        self.python.unlink()
        with self.assertRaisesRegex(manage.LauncherError, "setup"):
            manage.require_environment(self.root)

    def test_setup_refuses_existing_non_environment(self):
        self.python.unlink()
        with self.assertRaisesRegex(manage.LauncherError, "will not be deleted"):
            manage.setup(self.root)
        self.assertTrue((self.root / ".venv").is_dir())

    def test_setup_checks_existing_version_and_installs_both_requirements(self):
        (self.root / "02_episode_review").mkdir()
        (self.root / "02_episode_review/requirements.txt").touch()
        version = subprocess.CompletedProcess([], 0, "3.13\n", "")
        with patch.object(manage.subprocess, "run", return_value=version), patch.object(manage, "run_command") as run:
            manage.setup(self.root)
        install = run.call_args_list[1].args[0]
        self.assertIn(str(self.root / "requirements.txt"), install)
        self.assertIn(str(self.root / "02_episode_review/requirements.txt"), install)
        self.assertEqual(run.call_count, 4)

    def test_setup_refuses_wrong_python_in_existing_environment(self):
        version = subprocess.CompletedProcess([], 0, "3.12\n", "")
        with patch.object(manage.subprocess, "run", return_value=version):
            with self.assertRaisesRegex(manage.LauncherError, "not Python 3.13"):
                manage.setup(self.root)

    def test_command_failures_propagate(self):
        with patch.object(manage.subprocess, "run", return_value=Mock(returncode=7)):
            with self.assertRaisesRegex(manage.LauncherError, "exit 7"):
                manage.run_command(["does-not-install-anything"], self.root)

    def test_ready_local_data_does_not_download(self):
        with patch.object(manage.subprocess, "run", side_effect=lambda command, **kw: self.result(command, True)) as run:
            manage.prepare_dataset(self.root, self.data, self.sources, False)
        self.assertEqual(run.call_count, 1)
        self.assertNotIn("--download", run.call_args.args[0])
        self.assertEqual(json.loads(self.sources.read_text())["sources"], ["new registration"])
        report = self.root / "local_results/launcher/dataset-preparation.json"
        self.assertEqual(json.loads(report.read_text())["sources_out"], str(self.sources))

    def test_missing_data_downloads_once_then_publishes(self):
        calls = []

        def fake(command, **kwargs):
            calls.append(command)
            return self.result(command, len(calls) == 2, 0 if len(calls) == 2 else 3)

        with patch.object(manage.subprocess, "run", side_effect=fake):
            manage.prepare_dataset(self.root, self.data, self.sources, False)
        self.assertEqual(len(calls), 2)
        self.assertIn("--download", calls[1])
        self.assertTrue(self.sources.is_file())

    def test_local_only_never_downloads_and_preserves_existing_config(self):
        self.sources.parent.mkdir(parents=True)
        self.sources.write_text("previous valid config")
        with patch.object(manage.subprocess, "run", side_effect=lambda command, **kw: self.result(command, False, 3)) as run:
            with self.assertRaisesRegex(manage.LauncherError, "verification failed"):
                manage.prepare_dataset(self.root, self.data, self.sources, True)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(self.sources.read_text(), "previous valid config")
        self.assertEqual(list(self.sources.parent.glob("*.pending.json")), [])

    def test_failed_download_preserves_config_and_cleans_pending_file(self):
        self.sources.parent.mkdir(parents=True)
        self.sources.write_text("previous valid config")
        with patch.object(manage.subprocess, "run", side_effect=lambda command, **kw: self.result(command, False, 2)) as run:
            with self.assertRaisesRegex(manage.LauncherError, "not ready"):
                manage.prepare_dataset(self.root, self.data, self.sources, False)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(self.sources.read_text(), "previous valid config")
        self.assertEqual(list(self.sources.parent.glob("*.pending.json")), [])

    def test_ready_true_with_nonzero_exit_does_not_publish(self):
        with patch.object(manage.subprocess, "run", side_effect=lambda command, **kw: self.result(command, True, 2)):
            with self.assertRaises(manage.LauncherError):
                manage.prepare_dataset(self.root, self.data, self.sources, False)
        self.assertFalse(self.sources.exists())

    def test_non_json_output_is_actionable(self):
        result = subprocess.CompletedProcess([], 1, "", "Missing pyarrow")
        with patch.object(manage.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(manage.LauncherError, "Missing pyarrow"):
                manage.prepare_dataset(self.root, self.data, self.sources, False)

    def test_non_object_json_report_is_actionable_and_preserves_config(self):
        self.sources.parent.mkdir(parents=True)
        self.sources.write_text("previous valid config")
        for malformed in (None, [], "ready", True, 1):
            with self.subTest(report=malformed):
                def fake(command, **kwargs):
                    result = self.result(command, True)
                    result.stdout = json.dumps(malformed)
                    return result

                with patch.object(manage.subprocess, "run", side_effect=fake) as run:
                    with self.assertRaisesRegex(manage.LauncherError, "JSON object"):
                        manage.prepare_dataset(self.root, self.data, self.sources, False)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(self.sources.read_text(), "previous valid config")
                self.assertEqual(list(self.sources.parent.glob("*.pending.json")), [])

    def test_no_config_file_after_success_is_rejected(self):
        result = subprocess.CompletedProcess([], 0, '{"ready":true,"ok":true}', "")
        with patch.object(manage.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(manage.LauncherError, "did not write"):
                manage.prepare_dataset(self.root, self.data, self.sources, False)

    def test_missing_browser_is_actionable(self):
        with self.assertRaisesRegex(manage.LauncherError, "Browser component missing"):
            manage.preflight_browser(self.root, self.sources, self.root / "workspace")

    def test_missing_sources_is_actionable(self):
        (self.root / "02_episode_review").mkdir()
        (self.root / "02_episode_review/run.py").touch()
        with self.assertRaisesRegex(manage.LauncherError, "download_dataset"):
            manage.preflight_browser(self.root, self.sources, self.root / "workspace")

    def test_busy_port_is_not_taken_over(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            with self.assertRaisesRegex(manage.LauncherError, "No existing process was stopped"):
                manage.assert_port_available(sock.getsockname()[1])

    def test_server_early_exit_is_detected(self):
        with self.assertRaisesRegex(manage.LauncherError, "exited during startup"):
            manage.wait_for_server(Mock(poll=Mock(return_value=1), returncode=1), "http://127.0.0.1:1/")

    def test_server_timeout_is_bounded(self):
        with self.assertRaisesRegex(manage.LauncherError, "did not become ready"):
            manage.wait_for_server(Mock(), "http://127.0.0.1:1/", timeout=0)

    def test_stop_only_terminates_owned_server(self):
        process = Mock()
        process.poll.return_value = None
        manage.stop_server(process)
        process.terminate.assert_called_once()
        process.kill.assert_not_called()

    def test_stop_kills_owned_server_if_terminate_times_out(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("server", 10), 0]
        manage.stop_server(process)
        process.kill.assert_called_once()

    def test_exited_server_is_not_terminated(self):
        process = Mock()
        process.poll.return_value = 0
        manage.stop_server(process)
        process.terminate.assert_not_called()

    def test_smoke_test_closes_server_without_opening_browser(self):
        process = Mock()
        with patch.object(manage, "assert_port_available"), \
             patch.object(manage, "preflight_browser", return_value=10), \
             patch.object(manage, "wait_for_server"), \
             patch.object(manage.subprocess, "Popen", return_value=process) as start, \
             patch.object(manage, "stop_server") as stop, \
             patch.object(manage.webbrowser, "open") as browser:
            manage.run_browser(self.root, self.sources, self.root / "workspace with spaces", 8765, False, True)
        browser.assert_not_called()
        stop.assert_called_once_with(process)
        self.assertIn(str(self.root / "workspace with spaces"), start.call_args.args[0])

    def test_startup_failure_closes_server_without_opening_browser(self):
        process = Mock()
        with patch.object(manage, "assert_port_available"), \
             patch.object(manage, "preflight_browser", return_value=10), \
             patch.object(manage, "wait_for_server", side_effect=manage.LauncherError("not ready")), \
             patch.object(manage.subprocess, "Popen", return_value=process), \
             patch.object(manage, "stop_server") as stop, \
             patch.object(manage.webbrowser, "open") as browser:
            with self.assertRaisesRegex(manage.LauncherError, "not ready"):
                manage.run_browser(self.root, self.sources, self.root / "workspace", 8765, False, False)
        browser.assert_not_called()
        stop.assert_called_once_with(process)

    def test_cli_defaults_are_shared_between_entry_points(self):
        args = manage.parser().parse_args(["run"])
        self.assertEqual(args.sources, "local_data/so101-sources.json")
        self.assertEqual(args.workspace, "local_results/review-workspace")
        self.assertEqual(args.port, 8765)
        self.assertFalse(args.no_browser)

    def test_bad_port_fails_before_startup(self):
        with patch.object(manage, "require_environment", return_value=Path("unused")), \
             patch.object(manage.sys, "prefix", str(manage.ROOT / ".venv")), \
             redirect_stderr(io.StringIO()):
            self.assertEqual(manage.main(["run", "--port", "0"]), 1)

    def test_entry_point_files_have_portable_line_endings(self):
        scripts = Path(manage.__file__).parent
        for suffix in (".sh", ".command"):
            for path in scripts.glob("*" + suffix):
                with self.subTest(path=path.name):
                    data = path.read_bytes()
                    self.assertTrue(data.startswith(b"#!/bin/sh\n"))
                    self.assertNotIn(b"\r", data)

    @unittest.skipUnless(shutil.which("node"), "Optional JS handler regression needs Node; app does not.")
    def test_browser_handler_regressions(self):
        scripts = Path(manage.__file__).parent
        subprocess.run(
            [shutil.which("node"), str(scripts / "tests/browser_handlers.js"),
             str(scripts.parent / "02_episode_review/episode_review/static/app.js")],
            check=True, capture_output=True, text=True,
        )

    @unittest.skipUnless(shutil.which("node"), "Optional signal regressions need Node; the app does not.")
    def test_browser_signal_regressions(self):
        scripts = Path(manage.__file__).parent
        subprocess.run(
            [shutil.which("node"), str(scripts / "tests/browser_signals.js"),
             str(scripts.parent / "02_episode_review/episode_review/static/app.js")],
            check=True, capture_output=True, text=True,
        )
