"""Fixture builders for the independent Milestone 1 test suite."""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIXTURE_PATH = REPO / "docs" / "data" / "parallel-v1.fixture.json"


def shared_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def assert_domain_error(testcase, code: str, callable_, *args, **kwargs):
    """Assert the frozen ValueError({code,message,details}) envelope."""
    with testcase.assertRaises(ValueError) as caught:
        callable_(*args, **kwargs)
    detail = caught.exception.args[0] if caught.exception.args else None
    testcase.assertIsInstance(detail, dict, f"expected a dict detail, got {detail!r}")
    testcase.assertEqual(detail.get("code"), code, detail)
    return detail



def write_json(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def registration(
    kind: str,
    root,
    *,
    source_id: str = "src-a",
    revision: str = "rev-1",
    population: str = "synthetic_fixture",
    permissions: str = "permitted",
    profile: str | None = None,
) -> dict:
    return {
        "source_id": source_id,
        "kind": kind,
        "root": str(root),
        "revision": revision,
        "population": population,
        "permissions": permissions,
        "profile": profile,
    }


def annotation_payload(**overrides) -> dict:
    payload = {
        "annotation_kind": "instruction",
        "interval": {"start_s": 0.0, "end_s": 0.2},
        "text": "Pick up the vial.",
        "phase": None,
        "meaning": "intended",
        "outcome": "unknown",
        "task_id": "task-vial-to-rack",
        "instruction_id": "instruction-vial-1",
        "instruction_revision": 1,
        "audio_ref": None,
        "capture_context": "post_hoc",
        "review_state": "unreviewed",
        "author": "tester",
        "reviewer": None,
        "plan_step_ref": None,
    }
    payload.update(overrides)
    return payload


def make_fixture_source(root: Path, bundle: dict | None = None, media: dict | None = None) -> dict:
    """Write an explicit fixture source and return its registration."""
    if bundle is None:
        bundle = shared_fixture()["episode_bundle"]
    write_json(root / "episode.json", {"episode_bundle": bundle})
    if media:
        write_json(root / "media-map.json", media)
    return registration(
        "fixture",
        root,
        source_id=bundle["source"]["source_id"],
        revision=bundle["source"]["revision"],
        population=bundle["source"]["population"],
        permissions=bundle["source"]["permissions"],
    )


def make_lerobot_dataset(
    root: Path,
    *,
    interleave: bool = True,
    include_action: bool = True,
    declare_action: bool | None = None,
    nonfinite_action: bool = False,
    declare_fps: bool = True,
) -> Path:
    """Two episodes sharing one data shard, distinct video shards."""
    import pandas as pd

    if declare_action is None:
        declare_action = include_action
    features = {
        "observation.state": {
            "dtype": "float32",
            "shape": [2],
            "names": ["shoulder.pan", "gripper.pos"],
        },
        "observation.images.front": {
            "dtype": "video",
            "shape": [4, 4, 3],
            "names": ["height", "width", "channel"],
            "info": {"has_audio": False, "video.fps": 10},
        },
    }
    if declare_action:
        features["action"] = {
            "dtype": "float32",
            "shape": [2],
            "names": ["shoulder.pan", "gripper.pos"],
        }
    write_json(
        root / "meta" / "info.json",
        {
            "codebase_version": "v3.0",
            "fps": 10 if declare_fps else None,
            "features": features,
            "data_path": "data/chunk-{chunk_index:03d}/file-{file_index:03d}.parquet",
            "video_path": "videos/{video_key}/chunk-{chunk_index:03d}/file-{file_index:03d}.mp4",
        },
    )

    episodes = pd.DataFrame(
        [
            {
                "episode_index": 4,
                "length": 3,
                "data/chunk_index": 0,
                "data/file_index": 0,
                "videos/observation.images.front/chunk_index": 0,
                "videos/observation.images.front/file_index": 0,
                "videos/observation.images.front/from_timestamp": 0.0,
                "videos/observation.images.front/to_timestamp": 0.3,
                "tasks": ["pick vial"],
            },
            {
                "episode_index": 5,
                "length": 2,
                "data/chunk_index": 0,
                "data/file_index": 0,
                "videos/observation.images.front/chunk_index": 0,
                "videos/observation.images.front/file_index": 1,
                "videos/observation.images.front/from_timestamp": 0.3,
                "videos/observation.images.front/to_timestamp": 0.5,
                "tasks": ["place vial"],
            },
        ]
    )
    write_parquet(root / "meta" / "episodes" / "chunk-000" / "file-000.parquet", episodes)

    tasks = pd.DataFrame(
        [{"task_index": 0, "task": "pick vial"}, {"task_index": 1, "task": "place vial"}]
    )
    write_parquet(root / "meta" / "tasks.parquet", tasks)

    rows = [
        {
            "episode_index": 4,
            "frame_index": 0,
            "timestamp": 0.0,
            "task_index": 0,
            "observation.state": [10.0, 50.0],
            "action": [9.0, 49.0],
        },
        {
            "episode_index": 5,
            "frame_index": 0,
            "timestamp": 0.3,
            "task_index": 1,
            "observation.state": [20.0, 60.0],
            "action": [19.0, 59.0],
        },
        {
            "episode_index": 4,
            "frame_index": 1,
            "timestamp": 0.1,
            "task_index": 0,
            "observation.state": [11.0, 51.0],
            "action": [10.0, 50.0],
        },
        {
            "episode_index": 5,
            "frame_index": 1,
            "timestamp": 0.4,
            "task_index": 1,
            "observation.state": [21.0, 61.0],
            "action": [20.0, 60.0],
        },
        {
            "episode_index": 4,
            "frame_index": 2,
            "timestamp": 0.2,
            "task_index": 0,
            "observation.state": [12.0, 52.0],
            "action": [11.0, 51.0],
        },
    ]
    if not interleave:
        rows = sorted(rows, key=lambda row: (row["episode_index"], row["frame_index"]))
    data = pd.DataFrame(rows)
    if not include_action:
        data = data.drop(columns=["action"])
    if nonfinite_action:
        data.at[0, "action"] = [float("nan"), 49.0]
    write_parquet(root / "data" / "chunk-000" / "file-000.parquet", data)

    (root / "videos" / "observation.images.front" / "chunk-000").mkdir(
        parents=True, exist_ok=True
    )
    (root / "videos" / "observation.images.front" / "chunk-000" / "file-000.mp4").write_bytes(
        b"fixture-video-0"
    )
    (root / "videos" / "observation.images.front" / "chunk-000" / "file-001.mp4").write_bytes(
        b"fixture-video-1"
    )
    return root


def write_parquet(path: Path, frame) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return path


def make_collector_source(root: Path) -> Path:
    """Collector recording with unequal rates, reordered joints, odd clocks."""
    write_json(
        root / "metadata.json",
        {
            "episode_id": "rec-1",
            "episode_index": 7,
            "instruction": "Fold the cloth",
            "fps": 20,
            "duration_s": 3.0,
            "outcome": "success",
            "units": {
                "state": ["deg", "deg"],
                "action": ["deg", "deg"],
                "leader": ["deg", "deg", "normalized_percent"],
            },
            "clock_id": "collector:receiver",
        },
    )
    write_text(
        root / "feedback.csv",
        "\n".join(
            [
                "elapsed_seconds,receive_stamp_ns,shoulder.pan,shoulder.lift",
                "0.0,1700000000000000000,1.5,2.5",
                "0.1,1700000000000000000,1.6,2.6",
                "0.2,0,1.7,2.7",
            ]
        )
        + "\n",
    )
    write_text(
        root / "target.csv",
        "\n".join(
            [
                "elapsed_seconds,send_stamp_ns,shoulder.lift,shoulder.pan",
                "0.0,100,20.0,10.0",
                "0.2,120,21.0,11.0",
            ]
        )
        + "\n",
    )
    write_text(
        root / "leader.csv",
        "\n".join(
            [
                "elapsed_seconds,receive_stamp_ns,shoulder.lift,shoulder.pan,grip",
                "0.0,5,1.0,2.0,0.0",
                "0.05,6,NaN,2.1,0.1",
                "0.1,7,1.2,2.2,inf",
                "0.15,8,1.3,2.3,0.3",
            ]
        )
        + "\n",
    )
    write_json(root / "calibration.json", {"leader_to_follower": {"pan": 1.0}})
    return root


def make_demo_dataset(root: Path, episodes: int = 10) -> Path:
    """Ten-episode dataset shaped like the pinned SO-101 profile."""
    import pandas as pd

    camera_features = ("observation.images.wrist", "observation.images.external")
    joint_names = [
        "shoulder_pan.pos",
        "shoulder_lift.pos",
        "elbow_flex.pos",
        "wrist_flex.pos",
        "wrist_roll.pos",
        "gripper.pos",
    ]
    features = {
        "observation.state": {"dtype": "float32", "shape": [6], "names": joint_names},
        "action": {"dtype": "float32", "shape": [6], "names": joint_names},
    }
    for camera in camera_features:
        features[camera] = {
            "dtype": "video",
            "shape": [480, 640, 3],
            "names": ["height", "width", "channel"],
        }
    write_json(
        root / "meta" / "info.json",
        {
            "codebase_version": "v3.0",
            "fps": 30,
            "robot_type": "so_follower",
            "features": features,
            "data_path": "data/chunk-{chunk_index:03d}/file-{file_index:03d}.parquet",
            "video_path": "videos/{video_key}/chunk-{chunk_index:03d}/file-{file_index:03d}.mp4",
        },
    )
    episode_rows = []
    data_rows = []
    for index in range(episodes):
        row = {
            "episode_index": index,
            "length": 2,
            "data/chunk_index": 0,
            "data/file_index": 0,
            "tasks": ["Pick up the vial and place it in the rack"],
        }
        for camera in camera_features:
            row[f"videos/{camera}/chunk_index"] = 0
            row[f"videos/{camera}/file_index"] = index
            row[f"videos/{camera}/from_timestamp"] = index * 0.2
            row[f"videos/{camera}/to_timestamp"] = (index + 1) * 0.2
        episode_rows.append(row)
        for frame in range(2):
            data_rows.append(
                {
                    "episode_index": index,
                    "frame_index": frame,
                    "timestamp": index * 0.2 + frame * 0.1,
                    "task_index": 0,
                    "observation.state": [float(frame)] * 6,
                    "action": [float(frame) + 0.5] * 6,
                }
            )
    write_parquet(root / "meta" / "episodes" / "chunk-000" / "file-000.parquet", pd.DataFrame(episode_rows))
    write_parquet(
        root / "meta" / "tasks.parquet",
        pd.DataFrame([{"task_index": 0, "task": "Pick up the vial and place it in the rack"}]),
    )
    write_parquet(root / "data" / "chunk-000" / "file-000.parquet", pd.DataFrame(data_rows))
    for camera in camera_features:
        folder = root / "videos" / camera / "chunk-000"
        folder.mkdir(parents=True, exist_ok=True)
        for index in range(episodes):
            (folder / f"file-{index:03d}.mp4").write_bytes(f"demo-{camera}-{index}".encode("utf-8"))
    return root


def make_simulation_source(
    root: Path,
    *,
    execution_kind: str = "simulator_run",
    revision: str = "sim-v1",
    episodes: int = 2,
) -> Path:
    """Direct rebot.simulation-export/1 fixture with two heterogeneous episodes."""
    population = "simulation" if execution_kind == "simulator_run" else "synthetic_fixture"
    manifest = {
        "schema_version": "rebot.simulation-export/1",
        "simulation_id": "simulation-adapter-fixture",
        "revision": revision,
        "execution_kind": execution_kind,
        "engine": {"name": "test-fixture-generator", "version": "1"},
        "model": {"robot_type": "fixture-arm", "asset_ref": None, "sha256": None},
        "control": {
            "method": "scripted_fixture",
            "revision": "1",
            "action_semantics": "commanded_position",
        },
        "clock": {"id": "simulation-time", "unit": "s", "reset_per_episode": True},
        "episodes": [],
    }
    for index in range(episodes):
        episode_id = f"episode-{index:03d}"
        directory = root / "episodes" / episode_id
        media = directory / "media" / "camera-0.mp4"
        media.parent.mkdir(parents=True, exist_ok=True)
        media.write_bytes(f"sim-video-{index}".encode("utf-8"))
        media_id = f"camera-0-ep{index}"
        bundle = {
            "schema_version": "rebot.parallel/1",
            "episode_key": f"producer-{index}",
            "source": {
                "source_id": "sim-fixture",
                "revision": revision,
                "kind": "simulation_export",
                "population": population,
                "permissions": "permitted",
                "hashes": {},
            },
            "episode_index": index,
            "duration_s": 0.2,
            "fps": 30,
            "task": {
                "task_id": "task-sim",
                "instruction_id": None,
                "instruction_revision": None,
                "text": "Move the block.",
                "native_task_index": index,
                "provenance": "simulation_fixture",
            },
            "outcome": "unknown",
            "streams": {
                "state": {
                    "names": ["j0", "j1"],
                    "units": ["deg", "deg"],
                    "semantics": "measured_position",
                    "clock_id": "simulation-time",
                    "nominal_rate_hz": 100,
                    "population": population,
                    "samples": [
                        {
                            "sample_id": f"state-{index}-{frame}",
                            "frame_index": frame,
                            "t_s": frame * 0.01,
                            "values": [float(frame)] * 2,
                            "source_ref": {"file_id": "sim-data", "row": frame},
                        }
                        for frame in range(3)
                    ],
                },
                "action": {
                    "names": ["j0", "j1"],
                    "units": ["deg", "deg"],
                    "semantics": "commanded_position",
                    "clock_id": "simulation-time",
                    "nominal_rate_hz": 20,
                    "population": population,
                    "samples": [
                        {
                            "sample_id": f"action-{index}-{frame}",
                            "frame_index": frame,
                            "t_s": frame * 0.05,
                            "values": [float(frame) + 0.5] * 2,
                            "source_ref": {"file_id": "sim-data", "row": frame},
                        }
                        for frame in range(2)
                    ],
                },
            },
            "cameras": [
                {
                    "camera_id": "camera-0",
                    "media_id": media_id,
                    "segment_start_s": index * 0.2,
                    "segment_end_s": (index + 1) * 0.2,
                    "availability": "available",
                    "mapping": "verified",
                    "width": 64,
                    "height": 48,
                    "fps": 30,
                    "has_audio": False,
                }
            ],
            "capabilities": {"video": "available", "state": "available", "action": "available"},
            "quality_events": [],
        }
        write_json(directory / "episode.json", {"episode_bundle": bundle})
        write_json(
            directory / "media-map.json",
            {
                "schema_version": "rebot.simulation-export/1",
                "media": [
                    {
                        "media_id": media_id,
                        "path": f"episodes/{episode_id}/media/camera-0.mp4",
                        "content_type": "video/mp4",
                    }
                ],
            },
        )
        manifest["episodes"].append(
            {
                "episode_id": episode_id,
                "bundle_path": f"episodes/{episode_id}/episode.json",
                "media_map_path": f"episodes/{episode_id}/media-map.json",
                "seed": 7 + index,
                "initial_state_ref": None,
                "outcome_evidence": {
                    "status": "success" if index == 0 else "unknown",
                    "method": "predicate" if index == 0 else "unknown",
                    "predicate_ref": "predicate:block-in-bowl" if index == 0 else None,
                    "evidence_ref": "log:run" if index == 0 else None,
                },
            }
        )
    write_json(root / "simulation.json", manifest)
    return root


def make_video_only_source(root: Path) -> Path:
    write_json(
        root / "video.json",
        {
            "episode_id": "vid-1",
            "task_text": "Wave the arm",
            "duration_s": None,
            "fps": 30,
            "cameras": [
                {
                    "camera_id": "front",
                    "file": "front.mp4",
                    "mapping": "verified",
                    "width": 64,
                    "height": 48,
                }
            ],
        },
    )
    (root / "front.mp4").write_bytes(b"video-only-fixture")
    return root
