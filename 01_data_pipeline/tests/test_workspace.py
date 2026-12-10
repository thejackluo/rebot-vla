import tempfile
import unittest
from pathlib import Path

from data_pipeline.workspace import WorkspaceStore

from .support import assert_domain_error


class WorkspaceStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "workspace"
        self.store = WorkspaceStore(self.root)
        self.episode = "ep-test-1"

    def tearDown(self):
        self._tmp.cleanup()

    def test_append_only_revisions_and_stale_write(self):
        first = self.store.save("annotation", "ann-1", self.episode, {"text": "a"}, 0)
        self.assertEqual(first["revision"], 1)
        second = self.store.save("annotation", "ann-1", self.episode, {"text": "b"}, 1)
        self.assertEqual(second["revision"], 2)
        self.assertEqual(self.store.latest(self.episode)[("annotation", "ann-1")]["revision"], 2)

        detail = assert_domain_error(
            self, "revision_conflict", self.store.save,
            "annotation", "ann-1", self.episode, {"text": "c"}, 1,
        )
        self.assertEqual(detail["details"]["current_revision"], 2)
        # The stale write did not modify the durable history.
        self.assertEqual(self.store.latest(self.episode)[("annotation", "ann-1")]["payload"]["text"], "b")

    def test_immutable_records_cannot_be_updated(self):
        self.store.save("validation_report", "run-1", self.episode, {"ok": True}, 0)
        assert_domain_error(
            self, "invalid_record", self.store.save,
            "validation_report", "run-1", self.episode, {"ok": False}, 1,
        )
        self.assertEqual(self.store.latest(self.episode)[("validation_report", "run-1")]["payload"]["ok"], True)

    def test_interrupted_tail_preserves_previous_revision_and_repairs(self):
        self.store.save("annotation", "ann-1", self.episode, {"text": "durable"}, 0)
        path = self.root / "records" / f"{self.episode}.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write('{"schema_version": "rebot.parallel/1", "kind": "ann')

        latest = self.store.latest(self.episode)
        self.assertEqual(len(latest), 1)
        self.assertEqual(latest[("annotation", "ann-1")]["payload"]["text"], "durable")

        repaired = self.store.save("annotation", "ann-1", self.episode, {"text": "next"}, 1)
        self.assertEqual(repaired["revision"], 2)
        self.assertTrue(path.read_text(encoding="utf-8").endswith("\n"))
        self.assertEqual(self.store.latest(self.episode)[("annotation", "ann-1")]["payload"]["text"], "next")

    def test_nonmonotonic_history_is_rejected(self):
        self.store.save("annotation", "ann-1", self.episode, {"text": "b"}, 0)
        path = self.root / "records" / f"{self.episode}.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(
                '{"schema_version": "rebot.parallel/1", "kind": "annotation", '
                '"record_id": "ann-1", "revision": 1, "episode_key": "' + self.episode + '", "payload": {}}\n'
            )
        assert_domain_error(self, "invalid_record", self.store.read_latest, self.episode)

    def test_complete_final_record_without_newline_survives_next_save(self):
        for existing_count in (1, 2):
            with self.subTest(existing_count=existing_count):
                episode = f"ep-no-newline-{existing_count}"
                for revision in range(existing_count):
                    self.store.save("annotation", "ann-1", episode, {"text": "reviewed 瓶"}, revision)
                path = self.root / "records" / f"{episode}.jsonl"
                path.write_bytes(path.read_bytes().removesuffix(b"\n"))

                self.assertEqual(len(self.store.read_history(episode)), existing_count)
                self.store.save("annotation", "ann-1", episode, {"text": "next"}, existing_count)

                history = self.store.read_history(episode)
                self.assertEqual(
                    [record["revision"] for record in history],
                    list(range(1, existing_count + 2)),
                )
                self.assertEqual(history[existing_count - 1]["payload"]["text"], "reviewed 瓶")

    def test_interrupted_multibyte_tail_preserves_readable_history_and_repairs(self):
        self.store.save("annotation", "ann-1", self.episode, {"text": "durable"}, 0)
        path = self.root / "records" / f"{self.episode}.jsonl"
        with path.open("ab") as handle:
            handle.write(b'{"payload": {"text": "' + "瓶".encode("utf-8")[:2])

        self.assertEqual(self.store.read_latest(self.episode)[0]["payload"]["text"], "durable")
        self.store.save("annotation", "ann-1", self.episode, {"text": "next"}, 1)
        self.assertEqual(
            [record["revision"] for record in self.store.read_history(self.episode)], [1, 2]
        )
        self.assertTrue(path.read_text(encoding="utf-8").endswith("\n"))

    def test_invalid_utf8_before_final_line_is_a_domain_error_not_silently_repaired(self):
        self.store.save("annotation", "ann-1", self.episode, {"text": "durable"}, 0)
        path = self.root / "records" / f"{self.episode}.jsonl"
        original = path.read_bytes()
        corrupt = original + b'{"text": "\xff"}\n' + original
        path.write_bytes(corrupt)

        assert_domain_error(self, "invalid_record", self.store.read_history, self.episode)
        assert_domain_error(
            self, "invalid_record", self.store.save,
            "annotation", "ann-1", self.episode, {"text": "next"}, 1,
        )
        self.assertEqual(path.read_bytes(), corrupt)

    def test_records_are_scoped_per_episode(self):
        self.store.save("annotation", "ann-1", self.episode, {"text": "a"}, 0)
        self.assertEqual(self.store.read_latest("ep-other"), [])
        assert_domain_error(self, "invalid_record", self.store.read_latest, "../escape")

    def test_assets_are_content_addressed_and_indexed(self):
        first = self.store.write_asset("audio-abc", b"webm-bytes", "audio/webm; codecs=opus")
        self.assertEqual(first["byte_length"], 10)
        self.assertTrue(Path(first["path"]).is_file())
        self.assertTrue(first["path"].endswith(".webm"))

        again = self.store.write_asset("audio-abc", b"webm-bytes", "audio/webm")
        self.assertEqual(again["path"], first["path"])

        assert_domain_error(
            self, "invalid_record", self.store.write_asset,
            "audio-abc", b"different", "audio/webm",
        )
        descriptor = self.store.asset_descriptor("audio-abc")
        self.assertEqual(descriptor["availability"], "available")
        self.assertEqual(descriptor["content_type"], "audio/webm; codecs=opus")

        assert_domain_error(self, "unsupported_media", self.store.write_asset, "audio-xyz", b"x", "text/plain")
        assert_domain_error(self, "invalid_record", self.store.write_asset, "audio-empty", b"", "audio/wav")


if __name__ == "__main__":
    unittest.main()
