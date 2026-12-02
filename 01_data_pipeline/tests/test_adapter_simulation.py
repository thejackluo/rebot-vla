import json
import tempfile
import unittest
from pathlib import Path

from data_pipeline.service import PipelineService

from .support import (
    assert_domain_error,
    make_simulation_source,
    registration,
    shared_fixture,
    write_json,
)


class SimulationExportAdapterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "simulation-export"
        self.workspace = Path(self._tmp.name) / "workspace"

    def tearDown(self):
        self._tmp.cleanup()

    def _service(self, *, execution_kind="simulator_run", revision="sim-v1",
                 population=None, profile="simulation_export_v1"):
        make_simulation_source(self.root, execution_kind=execution_kind, revision=revision)
        if population is None:
            population = "simulation" if execution_kind == "simulator_run" else "synthetic_fixture"
        source = registration(
            "simulation_export",
            self.root,
            source_id="sim-src",
            revision=revision,
            population=population,
            profile=profile,
        )
        return PipelineService(self.workspace, [source])

    def test_two_episodes_preserve_identity_provenance_and_rates(self):
        service = self._service()
        episodes = service.list_episodes()
        self.assertEqual(len(episodes), 2)
        self.assertEqual({episode["task_text"] for episode in episodes}, {"Move the block."})
        self.assertEqual(
            {episode["outcome"] for episode in episodes}, {"success", "unknown"}
        )
        keys = [episode["episode_key"] for episode in episodes]
        self.assertNotIn("producer-0", keys)
        self.assertEqual(len(set(keys)), 2)

        first = service.get_episode(keys[0])
        second = service.get_episode(keys[1])
        self.assertEqual(first["source"]["kind"], "simulation_export")
        self.assertEqual(first["source"]["population"], "simulation")
        self.assertEqual(first["source"]["revision"], "sim-v1")
        self.assertEqual(first["simulation"]["simulation_id"], "simulation-adapter-fixture")
        self.assertEqual(first["simulation"]["execution_kind"], "simulator_run")
        self.assertEqual(first["simulation"]["engine"]["name"], "test-fixture-generator")
        self.assertEqual(first["simulation"]["clock"]["id"], "simulation-time")
        self.assertEqual(first["simulation"]["seed"], 7)
        self.assertEqual(second["simulation"]["seed"], 8)
        self.assertEqual(first["outcome"], "success")
        self.assertEqual(second["outcome"], "unknown")
        self.assertEqual(first["streams"]["state"]["nominal_rate_hz"], 100.0)
        self.assertEqual(first["streams"]["action"]["nominal_rate_hz"], 20.0)
        self.assertEqual(first["cameras"][0]["availability"], "available")
        self.assertEqual(first["cameras"][0]["segment_start_s"], 0.0)
        self.assertEqual(second["cameras"][0]["segment_start_s"], 0.2)

        needed = (
            "simulation.json",
            "episodes/episode-000/episode.json",
            "episodes/episode-000/media-map.json",
            "episodes/episode-000/media/camera-0.mp4",
        )
        for name in needed:
            self.assertIn(name, first["source"]["hashes"])
            self.assertTrue(first["source"]["hashes"][name].startswith("sha256:"))

        media_id = first["cameras"][0]["media_id"]
        resolved = service.resolve_media(media_id)
        self.assertTrue(Path(resolved["path"]).is_file())

    def test_episode_keys_are_stable_across_reloads(self):
        service = self._service()
        first = [episode["episode_key"] for episode in service.list_episodes()]
        reloaded = PipelineService(
            self.workspace,
            [
                registration(
                    "simulation_export",
                    self.root,
                    source_id="sim-src",
                    revision="sim-v1",
                    population="simulation",
                    profile="simulation_export_v1",
                )
            ],
        )
        self.assertEqual(first, [episode["episode_key"] for episode in reloaded.list_episodes()])

    def test_fixture_only_never_acquires_a_simulation_badge(self):
        service = self._service(execution_kind="fixture_only")
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(bundle["source"]["population"], "synthetic_fixture")
        self.assertEqual(bundle["simulation"]["execution_kind"], "fixture_only")
        self.assertEqual(bundle["outcome"], "success")

        make_simulation_source(Path(self._tmp.name) / "bad", execution_kind="fixture_only")
        bad = registration(
            "simulation_export",
            Path(self._tmp.name) / "bad",
            source_id="sim-src",
            revision="sim-v1",
            population="simulation",
            profile="simulation_export_v1",
        )
        assert_domain_error(self, "invalid_record", PipelineService, self.workspace, [bad])

    def test_profile_and_revision_must_match(self):
        make_simulation_source(self.root, revision="sim-v1")
        assert_domain_error(
            self,
            "invalid_record",
            PipelineService,
            self.workspace,
            [
                registration(
                    "simulation_export",
                    self.root,
                    source_id="sim-src",
                    revision="sim-v1",
                    population="simulation",
                    profile=None,
                )
            ],
        )
        assert_domain_error(
            self,
            "invalid_record",
            PipelineService,
            self.workspace,
            [
                registration(
                    "simulation_export",
                    self.root,
                    source_id="sim-src",
                    revision="other-revision",
                    population="simulation",
                    profile="simulation_export_v1",
                )
            ],
        )

    def test_unsupported_version_duplicate_ids_and_unsafe_paths(self):
        make_simulation_source(self.root)
        manifest_path = self.root / "simulation.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        source = registration(
            "simulation_export", self.root, source_id="sim-src",
            revision="sim-v1", population="simulation", profile="simulation_export_v1",
        )

        broken = json.loads(json.dumps(manifest))
        broken["schema_version"] = "rebot.simulation-export/9"
        write_json(manifest_path, broken)
        assert_domain_error(self, "unsupported_version", PipelineService, self.workspace, [source])

        duplicate = json.loads(json.dumps(manifest))
        duplicate["episodes"][1]["episode_id"] = duplicate["episodes"][0]["episode_id"]
        write_json(manifest_path, duplicate)
        assert_domain_error(self, "invalid_record", PipelineService, self.workspace, [source])

        unsafe = json.loads(json.dumps(manifest))
        unsafe["episodes"][0]["bundle_path"] = "../escape.json"
        write_json(manifest_path, unsafe)
        assert_domain_error(self, "unsafe_path", PipelineService, self.workspace, [source])

        missing = json.loads(json.dumps(manifest))
        missing["episodes"][0]["bundle_path"] = "episodes/missing/episode.json"
        write_json(manifest_path, missing)
        assert_domain_error(self, "unavailable", PipelineService, self.workspace, [source])

    def test_success_without_evidence_becomes_unknown(self):
        make_simulation_source(self.root)
        manifest_path = self.root / "simulation.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["episodes"][0]["outcome_evidence"] = {
            "status": "success",
            "method": "unknown",
            "predicate_ref": None,
            "evidence_ref": None,
        }
        write_json(manifest_path, manifest)
        service = PipelineService(
            self.workspace,
            [
                registration(
                    "simulation_export", self.root, source_id="sim-src",
                    revision="sim-v1", population="simulation", profile="simulation_export_v1",
                )
            ],
        )
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(bundle["outcome"], "unknown")
        kinds = [event["kind"] for event in bundle["quality_events"]]
        self.assertIn("missing_value", kinds)

    def test_contradictory_outcome_metadata_becomes_unknown(self):
        make_simulation_source(self.root)
        episode_path = self.root / "episodes" / "episode-000" / "episode.json"
        document = json.loads(episode_path.read_text(encoding="utf-8"))
        document["episode_bundle"]["outcome"] = "failure"
        write_json(episode_path, document)
        service = PipelineService(
            self.workspace,
            [
                registration(
                    "simulation_export", self.root, source_id="sim-src",
                    revision="sim-v1", population="simulation", profile="simulation_export_v1",
                )
            ],
        )
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(bundle["outcome"], "unknown")
        events = [
            event for event in bundle["quality_events"]
            if event["field"] == "outcome"
        ]
        self.assertEqual(events[0]["kind"], "inconsistent_value")

    def test_missing_media_and_trace_only_episodes_are_honest(self):
        make_simulation_source(self.root)
        (self.root / "episodes" / "episode-000" / "media" / "camera-0.mp4").unlink()
        service = PipelineService(
            self.workspace,
            [
                registration(
                    "simulation_export", self.root, source_id="sim-src",
                    revision="sim-v1", population="simulation", profile="simulation_export_v1",
                )
            ],
        )
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(bundle["cameras"][0]["availability"], "missing")
        self.assertEqual(bundle["capabilities"]["video"], "missing")
        assert_domain_error(
            self, "unavailable", service.resolve_media, bundle["cameras"][0]["media_id"]
        )

    def test_native_lerobot_can_carry_simulation_provenance(self):
        from .support import make_lerobot_dataset

        dataset = Path(self._tmp.name) / "native-sim"
        make_lerobot_dataset(dataset)
        profile = json.dumps(
            {
                "simulation": {
                    "simulation_id": "native-sim-1",
                    "revision": "simrev",
                    "execution_kind": "simulator_run",
                    "engine": {"name": "engine-x", "version": "2"},
                    "model": {"robot_type": "fixture-arm", "asset_ref": None, "sha256": None},
                    "control": {
                        "method": "scripted",
                        "revision": "1",
                        "action_semantics": "commanded_position",
                    },
                    "clock": {"id": "sim-clock", "unit": "s", "reset_per_episode": True},
                    "seed": 3,
                    "initial_state_ref": None,
                    "outcome_evidence": {
                        "status": "unknown",
                        "method": "unknown",
                        "predicate_ref": None,
                        "evidence_ref": None,
                    },
                }
            }
        )
        service = PipelineService(
            self.workspace,
            [
                registration(
                    "lerobot", dataset, source_id="native-sim", revision="rev-1",
                    population="simulation", profile=profile,
                )
            ],
        )
        bundle = service.get_episode(service.list_episodes()[0]["episode_key"])
        self.assertEqual(bundle["simulation"]["simulation_id"], "native-sim-1")
        self.assertEqual(bundle["simulation"]["seed"], 3)


class SharedFixtureCompatibilityTests(unittest.TestCase):
    def test_shared_fixture_still_validates_with_nominal_rates(self):
        from data_pipeline.records import validate_episode_bundle

        bundle = shared_fixture()["episode_bundle"]
        self.assertEqual(bundle["streams"]["state"]["nominal_rate_hz"], 10)
        validate_episode_bundle(bundle)


if __name__ == "__main__":
    unittest.main()
