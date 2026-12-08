#!/usr/bin/env python3
"""
make_fake_dataset.py - build a small fake LeRobot v3.0-style dataset with known problems,
so you can test check_episodes.py before the real reBot data exists.

  python make_fake_dataset.py --out fake_dataset
  python check_episodes.py --root fake_dataset --urdf fake_dataset/fake_robot.urdf \
      --labels fake_dataset/labels.csv

Episodes with planted problems (everything else is clean):
  2  dropped frames           7  follower lags/offsets on joint3
  3  labeled as failed task   8  joint4 frozen (stuck sensor)
  4  jerk spikes              9  very short (0.6 s)
  5  joint2 held at its limit 10 4 s idle at the start
                              11 gripper never moves
With --break-video, the second video file is missing frames (camera/joint out of sync).
"""

import argparse
import json
from pathlib import Path

import numpy as np

try:
    import pandas as pd
    import pyarrow  # noqa: F401  pandas needs it to write .parquet files
except ImportError as exc:  # nicer message than pandas' "no usable engine"
    raise SystemExit(
        f"Missing dependency ({exc.name}). Install the script requirements with:\n"
        f"  python -m pip install numpy pandas pyarrow matplotlib pyyaml"
    ) from exc

FPS = 30
JOINTS = ["joint1", "joint2", "joint3", "joint4", "joint5", "joint6", "gripper"]
LIMITS = {"joint1": (-2.8, 2.8), "joint2": (0.0, 3.14), "joint3": (-2.5, 2.5),
          "joint4": (-2.5, 2.5), "joint5": (-1.7, 1.7), "joint6": (-3.0, 3.0)}
CAM = "observation.images.front"


def smooth_traj(rng, n):
    """Smooth random joint motion between waypoints (cosine blends)."""
    n_way = 4
    way = np.stack([rng.uniform(lo * 0.5 + 0.1, hi * 0.5 - 0.1, n_way + 1) for lo, hi in LIMITS.values()], axis=1)
    way[:, 1] = rng.uniform(0.6, 2.0, n_way + 1)  # keep joint2 away from its 0 limit
    t = np.linspace(0, n_way, n)
    k = np.minimum(t.astype(int), n_way - 1)
    s = (1 - np.cos(np.pi * (t - k))) / 2
    arm = way[k] + (way[k + 1] - way[k]) * s[:, None]
    grip = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * t / n_way * 1.5))  # open/close
    grip = np.convolve(grip, np.ones(9) / 9, mode="same")
    return np.column_stack([arm, grip])


def make_episode(rng, e):
    n = int(rng.uniform(8, 12) * FPS)
    if e == 9:
        n = int(0.6 * FPS)
    leader = smooth_traj(rng, n)
    if e == 10:  # idle at start
        leader = np.vstack([np.repeat(leader[:1], 4 * FPS, axis=0), leader])
        n = len(leader)
    if e == 5:  # joint2 driven to its lower limit for 1.5 s
        leader[n // 2: n // 2 + 45, 1] = 0.0
    if e == 8:
        leader[:, 3] = leader[0, 3]
    if e == 11:
        leader[:, 6] = leader[0, 6]

    lag = 3
    follower = np.vstack([np.repeat(leader[:1], lag, axis=0), leader[:-lag]])
    follower += rng.normal(0, 0.002, follower.shape)
    if e == 8:
        follower[:, 3] = follower[0, 3]
    if e == 11:
        follower[:, 6] = follower[0, 6]
    if e == 7:  # follower falls behind on joint3
        follower[:, 2] = leader[:, 2] * 0.7 + 0.15
    if e == 4:  # jerk spikes
        for i in rng.choice(np.arange(10, n - 10), 6, replace=False):
            follower[i, rng.integers(0, 6)] += 0.15

    ts = np.arange(n) / FPS
    if e == 2:  # drop frames: remove rows so timestamps jump
        keep = np.ones(n, bool)
        keep[[40, 41, 42, 90, 91, 150, 151, 152, 153, 200]] = False
        leader, follower, ts = leader[keep], follower[keep], ts[keep]
    return leader, follower, ts


def write_video(path, n_frames, seed):
    try:
        import cv2
    except ImportError:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (64, 48))
    rng = np.random.default_rng(seed)
    for _ in range(n_frames):
        w.write(rng.integers(0, 255, (48, 64, 3), dtype=np.uint8))
    w.release()
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="fake_dataset")
    p.add_argument("--episodes", type=int, default=12)
    p.add_argument("--break-video", action="store_true")
    args = p.parse_args()
    out = Path(args.out)
    rng = np.random.default_rng(0)

    rows, ep_rows, idx = [], [], 0
    per_file = (args.episodes + 1) // 2
    vid_frames = {0: 0, 1: 0}
    for e in range(args.episodes):
        leader, follower, ts = make_episode(rng, e)
        f = e // per_file
        start_t = vid_frames[f] / FPS
        for i in range(len(ts)):
            rows.append({"observation.state": follower[i].astype(np.float32).tolist(),
                         "action": leader[i].astype(np.float32).tolist(),
                         "timestamp": float(ts[i]), "frame_index": i, "episode_index": e,
                         "index": idx, "task_index": 0})
            idx += 1
        vid_frames[f] += len(ts)
        ep_rows.append({"episode_index": e, "length": len(ts), "tasks": ["pick up the red cube"],
                        "data/chunk_index": 0, "data/file_index": 0,
                        f"videos/{CAM}/chunk_index": 0, f"videos/{CAM}/file_index": f,
                        f"videos/{CAM}/from_timestamp": start_t,
                        f"videos/{CAM}/to_timestamp": start_t + len(ts) / FPS})

    (out / "data" / "chunk-000").mkdir(parents=True, exist_ok=True)
    (out / "meta" / "episodes" / "chunk-000").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(out / "data" / "chunk-000" / "file-000.parquet")
    pd.DataFrame(ep_rows).to_parquet(out / "meta" / "episodes" / "chunk-000" / "file-000.parquet")

    has_video = True
    for f, n in vid_frames.items():
        if args.break_video and f == 1:
            n -= 15
        has_video &= write_video(out / "videos" / CAM / "chunk-000" / f"file-{f:03d}.mp4", n, f)

    names = {"names": JOINTS}
    info = {"codebase_version": "v3.0", "robot_type": "fake_rebot", "fps": FPS,
            "total_episodes": args.episodes, "total_frames": idx,
            "features": {"observation.state": {"dtype": "float32", "shape": [len(JOINTS)], **names},
                         "action": {"dtype": "float32", "shape": [len(JOINTS)], **names},
                         "timestamp": {"dtype": "float32", "shape": [1]},
                         "frame_index": {"dtype": "int64", "shape": [1]},
                         "episode_index": {"dtype": "int64", "shape": [1]}}}
    if has_video:
        info["features"][CAM] = {"dtype": "video", "shape": [48, 64, 3]}
    (out / "meta" / "info.json").write_text(json.dumps(info, indent=2))

    urdf = ['<robot name="fake_rebot">']
    for j, (lo, hi) in LIMITS.items():
        urdf.append(f'  <joint name="{j}" type="revolute"><limit lower="{lo}" upper="{hi}" effort="1" velocity="1"/></joint>')
    urdf.append("</robot>")
    (out / "fake_robot.urdf").write_text("\n".join(urdf))

    labels = pd.DataFrame({"episode_index": range(args.episodes), "success": "yes", "notes": ""})
    labels.loc[labels.episode_index == 3, ["success", "notes"]] = ["no", "dropped the cube"]
    labels.to_csv(out / "labels.csv", index=False)
    print(f"Wrote fake dataset to {out}/ ({args.episodes} episodes, {idx} frames, video={'yes' if has_video else 'no'})")


if __name__ == "__main__":
    main()
