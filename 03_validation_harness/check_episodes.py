#!/usr/bin/env python3
"""
check_episodes.py - quality checks for LeRobot-format robot datasets.

Reads a LeRobot dataset (v3.0 or v2.1 layout) and checks every episode for:
  1. Length and task success
  2. Joints sitting at their limits
  3. Jerky / noisy motion, and joints that never move
  4. Dropped frames and camera/joint sync problems
  5. Leader vs. follower tracking error (action vs. observation.state)
  + extras: NaN values, idle time at start/end, gripper that never moves

Writes:
  <out>/report.csv     one row per episode: metrics, issues, pass/warn/fail
  <out>/summary.md     short human-readable summary
  <out>/*.png          plots (episode lengths, tracking error, jerk spikes)

Usage:
  python check_episodes.py --root ~/.cache/huggingface/lerobot/<user>/<dataset>
  python check_episodes.py --root DATASET --urdf reBot.urdf --labels labels.csv
  python check_episodes.py --root DATASET --make-label-template labels.csv

Requires: numpy, pandas, pyarrow (installed with lerobot), matplotlib (optional),
ffprobe (optional, for checking video frame counts).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

# Pure frozen-bundle validation and legacy bridge. These imports remain local
# to the numbered component so the old CLI can be used independently.
try:
    from data_checker.legacy_bridge import bundle_from_legacy_dataset
    from data_checker.validation import validate_episode
except ModuleNotFoundError:
    # Running this file directly from 03_validation_harness/ places its parent
    # on sys.path; add it explicitly when launched by an absolute path.
    component_root = Path(__file__).resolve().parent
    if str(component_root) not in sys.path:
        sys.path.insert(0, str(component_root))
    from data_checker.legacy_bridge import bundle_from_legacy_dataset
    from data_checker.validation import validate_episode

# ---------------------------------------------------------------------------
# Thresholds. Angles are in DEGREES here and converted to the dataset's units.
# Tune these once you have real reBot data.
# ---------------------------------------------------------------------------
CONFIG = {
    # 1. length
    "min_episode_s": 1.0,            # shorter than this -> fail
    "short_vs_median": 0.5,          # < 0.5 x median length -> warn
    "long_vs_median": 2.0,           # > 2 x median length -> warn
    # 2. joint limits
    "limit_margin_deg": 2.0,         # "at the limit" = within this of min/max
    "limit_min_frames": 5,           # must stay there this many frames in a row
    # 3. jerk / frozen joints
    "jerk_mad_k": 12.0,              # spike = |jerk| > median + k * MAD (per joint, whole dataset)
    "jerk_spikes_warn": 3,           # more spikes than this in one episode -> warn
    "frozen_range_deg": 0.1,         # joint moved less than this all episode -> warn
    # 4. timing / sync
    "gap_factor": 1.5,               # timestamp gap > 1.5 / fps counts as a dropped frame
    "dropped_frac_fail": 0.02,       # > 2% of frames dropped -> fail
    "max_gap_fail_s": 0.5,           # any single gap longer than this -> fail
    "video_mismatch_frames": 2,      # video vs. joint frame count may differ by this much
    # 5. leader/follower tracking
    "max_lag_s": 0.5,                # search follower lag up to this
    "track_mean_warn_deg": 3.0,      # mean |leader - follower| per joint
    "track_max_warn_deg": 10.0,      # max  |leader - follower| per joint
    # extras
    "idle_speed_deg_s": 2.0,         # arm counts as idle below this joint speed
    "idle_warn_s": 2.0,              # idle longer than this at start or end -> warn (trim it)
    "gripper_min_frac": 0.10,        # gripper used < 10% of its dataset-wide range -> warn
}


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
@dataclass
class Dataset:
    root: Path
    info: dict
    frames: pd.DataFrame          # all frames, all episodes
    episodes: pd.DataFrame        # one row per episode (may be empty)
    fps: float
    state_key: str
    action_key: str | None
    joint_names: list[str]
    video_keys: list[str] = field(default_factory=list)


def _feature_names(info: dict, key: str, dim: int) -> list[str]:
    feat = info.get("features", {}).get(key, {})
    names = feat.get("names")
    if isinstance(names, dict):  # e.g. {"motors": [...]} in some versions
        names = next(iter(names.values()), None)
    if isinstance(names, list) and len(names) == dim:
        return [str(n) for n in names]
    return [f"joint_{i}" for i in range(dim)]


def load_dataset(root: Path, state_key: str, action_key: str) -> Dataset:
    info_path = root / "meta" / "info.json"
    if not info_path.exists():
        sys.exit(f"Can't find {info_path}. Is --root the dataset folder (the one containing meta/ and data/)?")
    info = json.loads(info_path.read_text())

    files = sorted((root / "data").rglob("*.parquet"))
    if not files:
        sys.exit(f"No .parquet files under {root / 'data'}")
    frames = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    frames = frames.sort_values(["episode_index", "frame_index"]).reset_index(drop=True)

    if state_key not in frames.columns:
        sys.exit(f"Column '{state_key}' not found. Columns are: {list(frames.columns)}")
    if action_key not in frames.columns:
        print(f"[note] no '{action_key}' column - leader/follower check skipped")
        action_key = None

    # episode metadata: v3.0 = meta/episodes/**/*.parquet, v2.1 = meta/episodes.jsonl
    ep_files = sorted((root / "meta" / "episodes").rglob("*.parquet")) if (root / "meta" / "episodes").exists() else []
    if ep_files:
        episodes = pd.concat([pd.read_parquet(f) for f in ep_files], ignore_index=True)
    elif (root / "meta" / "episodes.jsonl").exists():
        episodes = pd.read_json(root / "meta" / "episodes.jsonl", lines=True)
    else:
        episodes = pd.DataFrame()

    dim = len(frames[state_key].iloc[0])
    video_keys = [k for k, v in info.get("features", {}).items() if v.get("dtype") == "video"]
    return Dataset(
        root=root, info=info, frames=frames, episodes=episodes,
        fps=float(info.get("fps", 30)), state_key=state_key, action_key=action_key,
        joint_names=_feature_names(info, state_key, dim), video_keys=video_keys,
    )


def to_matrix(col: pd.Series) -> np.ndarray:
    return np.stack([np.asarray(v, dtype=float) for v in col.to_numpy()])


def limits_from_urdf(urdf: Path) -> dict[str, tuple[float, float]]:
    """Read <limit lower= upper=> for every revolute joint (radians)."""
    out = {}
    for j in ET.parse(urdf).getroot().iter("joint"):
        lim = j.find("limit")
        if j.get("type") in ("revolute",) and lim is not None and lim.get("lower") is not None:
            out[j.get("name")] = (float(lim.get("lower")), float(lim.get("upper")))
    return out


def load_limits(args, joint_names: list[str]) -> dict[int, tuple[float, float]]:
    """Return {joint index: (lo, hi)} in DATASET units."""
    raw: dict[str, tuple[float, float]] = {}
    if args.urdf:
        raw = limits_from_urdf(Path(args.urdf))   # radians
        src_unit = "rad"
    elif args.limits:
        import yaml  # only needed for this option
        y = yaml.safe_load(Path(args.limits).read_text())
        src_unit = y.get("units", "rad")
        raw = {k: tuple(v) for k, v in y["joints"].items()}
    else:
        return {}
    conv = 1.0
    if src_unit == "rad" and args.units == "deg":
        conv = 180 / math.pi
    elif src_unit == "deg" and args.units == "rad":
        conv = math.pi / 180
    out = {}
    for i, name in enumerate(joint_names):
        # match exact name, or URDF "joint1" to dataset "joint1.pos" style names
        key = name if name in raw else next((k for k in raw if re.fullmatch(rf"{re.escape(k)}(\.pos)?", name)), None)
        if key:
            lo, hi = raw[key]
            out[i] = (lo * conv, hi * conv)
    if not out:
        print("[note] no joint names matched the limits file - joint-limit check skipped. "
              f"Dataset joints: {joint_names}; limits file joints: {list(raw)}")
    return out


def load_labels(path: str | None) -> dict[int, tuple[bool | None, str]]:
    if not path:
        return {}
    df = pd.read_csv(path)
    out = {}
    for _, r in df.iterrows():
        s = str(r.get("success", "")).strip().lower()
        val = True if s in ("1", "y", "yes", "true", "t") else False if s in ("0", "n", "no", "false", "f") else None
        out[int(r["episode_index"])] = (val, "" if pd.isna(r.get("notes")) else str(r.get("notes")))
    return out


# ---------------------------------------------------------------------------
# Video frame counts (optional, needs ffprobe)
# ---------------------------------------------------------------------------
def count_video_frames(path: Path) -> int | None:
    if not shutil.which("ffprobe"):
        return None
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
             "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=120)
        return int(r.stdout.strip().split(",")[0])
    except Exception:
        return None


def video_issues(ds: Dataset, lengths: dict[int, int]) -> dict[int, list[tuple[str, str]]]:
    """Compare video frames with joint-table frames. Returns {episode: [(level, msg)]}."""
    issues: dict[int, list[tuple[str, str]]] = {e: [] for e in lengths}
    if not ds.video_keys:
        return issues
    tol = CONFIG["video_mismatch_frames"]
    ep = ds.episodes
    for key in ds.video_keys:
        vdir = ds.root / "videos"
        # v3.0: many episodes per file; episode meta says which file and the time span
        cidx, fidx = f"videos/{key}/chunk_index", f"videos/{key}/file_index"
        t0, t1 = f"videos/{key}/from_timestamp", f"videos/{key}/to_timestamp"
        if not ep.empty and cidx in ep.columns:
            for _, r in ep.iterrows():
                e = int(r["episode_index"])
                if e in lengths and t0 in ep.columns:
                    vid_frames = round((r[t1] - r[t0]) * ds.fps)
                    if abs(vid_frames - lengths[e]) > tol:
                        issues[e].append(("warn", f"{key}: video span is {vid_frames} frames but joint data has {lengths[e]}"))
            for (c, f), grp in ep.groupby([cidx, fidx]):
                path = vdir / key / f"chunk-{int(c):03d}" / f"file-{int(f):03d}.mp4"
                if not path.exists():
                    for e in grp["episode_index"]:
                        issues.setdefault(int(e), []).append(("fail", f"{key}: video file missing ({path.name})"))
                    continue
                n = count_video_frames(path)
                expected = int(sum(lengths.get(int(e), 0) for e in grp["episode_index"]))
                if n is not None and abs(n - expected) > tol * len(grp):
                    for e in grp["episode_index"]:
                        issues.setdefault(int(e), []).append(
                            ("fail", f"{key}: {path.name} has {n} frames, joint data for its episodes has {expected} (out of sync)"))
        else:
            # v2.1: one file per episode, e.g. videos/chunk-000/<key>/episode_000012.mp4
            for path in vdir.rglob("episode_*.mp4"):
                if key not in path.parts:
                    continue
                e = int(re.search(r"episode_(\d+)", path.name).group(1))
                n = count_video_frames(path)
                if e in lengths and n is not None and abs(n - lengths[e]) > tol:
                    issues[e].append(("fail", f"{key}: video has {n} frames, joint data has {lengths[e]} (out of sync)"))
    return issues


# ---------------------------------------------------------------------------
# Per-episode checks
# ---------------------------------------------------------------------------
def runs_true(mask: np.ndarray) -> int:
    """Longest run of True values."""
    best = cur = 0
    for m in mask:
        cur = cur + 1 if m else 0
        best = max(best, cur)
    return best


def finite_diff(x: np.ndarray, dt: float, order: int) -> np.ndarray:
    for _ in range(order):
        x = np.diff(x, axis=0) / dt
    return x


def estimate_lag(action: np.ndarray, state: np.ndarray, max_lag: int) -> int:
    """Frames the follower trails the leader (min mean |error|)."""
    best_k, best_err = 0, np.inf
    for k in range(0, min(max_lag, len(state) - 2) + 1):
        a = action[: len(action) - k] if k else action
        s = state[k:]
        err = np.nanmean(np.abs(a - s))
        if err < best_err:
            best_k, best_err = k, err
    return best_k


def analyze(ds: Dataset, limits: dict[int, tuple[float, float]], labels: dict, units: str,
            gripper_idx: int | None) -> pd.DataFrame:
    deg = 1.0 if units == "deg" else math.pi / 180  # multiply a degree threshold by this
    dt = 1.0 / ds.fps
    groups = {int(e): g for e, g in ds.frames.groupby("episode_index")}
    lengths = {e: len(g) for e, g in groups.items()}
    median_len = float(np.median(list(lengths.values())))
    names = ds.joint_names

    # dataset-wide jerk threshold per joint (robust: median + k*MAD)
    # (the gripper is skipped: it is supposed to snap open/closed)
    all_jerk = np.concatenate([np.abs(finite_diff(to_matrix(g[ds.state_key]), dt, 3))
                               for g in groups.values() if len(g) > 4])
    arm = [i for i in range(len(names)) if i != gripper_idx]
    med = np.nanmedian(all_jerk, axis=0)
    mad = np.nanmedian(np.abs(all_jerk - med), axis=0)
    jerk_thr = med + CONFIG["jerk_mad_k"] * np.maximum(mad, 1e-9)

    # dataset-wide gripper range
    grip_range = None
    if gripper_idx is not None:
        allg = np.concatenate([to_matrix(g[ds.state_key])[:, gripper_idx] for g in groups.values()])
        grip_range = float(np.nanmax(allg) - np.nanmin(allg))

    vid = video_issues(ds, lengths)
    rows = []
    for e, g in groups.items():
        issues: list[tuple[str, str]] = list(vid.get(e, []))
        state = to_matrix(g[ds.state_key])
        n = len(state)
        row = {"episode_index": e, "frames": n, "length_s": round(n / ds.fps, 2)}
        if "task_index" in g.columns:
            row["task_index"] = int(g["task_index"].iloc[0])

        # extra: NaN / inf
        if not np.isfinite(state).all():
            issues.append(("fail", f"{int((~np.isfinite(state)).sum())} NaN/inf values in {ds.state_key}"))
            state = pd.DataFrame(state).ffill().bfill().to_numpy()

        # 1. length + success
        if row["length_s"] < CONFIG["min_episode_s"]:
            issues.append(("fail", f"very short episode ({row['length_s']} s)"))
        elif n < CONFIG["short_vs_median"] * median_len:
            issues.append(("warn", f"short: {n} frames vs median {median_len:.0f}"))
        elif n > CONFIG["long_vs_median"] * median_len:
            issues.append(("warn", f"long: {n} frames vs median {median_len:.0f}"))
        succ, note = labels.get(e, (None, ""))
        row["success"] = {True: "yes", False: "no", None: "unknown"}[succ]
        row["label_notes"] = note
        if succ is False:
            issues.append(("fail", "task failed (from labels file)"))

        # 2. joint limits
        at_limit = []
        for i, (lo, hi) in limits.items():
            m = CONFIG["limit_margin_deg"] * deg
            near = (state[:, i] <= lo + m) | (state[:, i] >= hi - m)
            if runs_true(near) >= CONFIG["limit_min_frames"]:
                at_limit.append(names[i])
            if (state[:, i] < lo - m).any() or (state[:, i] > hi + m).any():
                issues.append(("fail", f"{names[i]} goes outside its limits (check calibration/units)"))
        if at_limit:
            issues.append(("warn", f"at joint limit: {', '.join(at_limit)}"))
        row["joints_at_limit"] = ";".join(at_limit)

        # 3. jerk spikes + frozen joints
        if n > 4:
            jerk = np.abs(finite_diff(state, dt, 3))[:, arm]
            spikes = (jerk > jerk_thr[arm]).sum(axis=0)
            row["jerk_spikes"] = int(spikes.sum())
            row["max_jerk_x_threshold"] = round(float(np.nanmax(jerk / jerk_thr[arm])), 2)
            if spikes.sum() > CONFIG["jerk_spikes_warn"]:
                worst = names[arm[int(np.argmax(spikes))]]
                issues.append(("warn", f"jerky motion: {int(spikes.sum())} spikes (worst joint: {worst})"))
        rng = np.nanmax(state, axis=0) - np.nanmin(state, axis=0)
        frozen = [names[i] for i in range(state.shape[1])
                  if rng[i] < CONFIG["frozen_range_deg"] * deg and i != gripper_idx]
        if frozen:
            issues.append(("warn", f"joint never moved (stuck sensor/motor?): {', '.join(frozen)}"))

        # 4. timing
        if "timestamp" in g.columns and n > 1:
            gaps = np.diff(g["timestamp"].to_numpy(dtype=float))
            big = gaps > CONFIG["gap_factor"] * dt
            dropped = int(np.round(gaps[big] / dt).sum() - big.sum())  # frames missing
            backwards = int((gaps <= 0).sum())
            row["dropped_frames"] = dropped
            row["max_gap_s"] = round(float(gaps.max()), 3)
            if backwards:
                issues.append(("fail", f"{backwards} timestamps go backwards or repeat"))
            if dropped / n > CONFIG["dropped_frac_fail"] or gaps.max() > CONFIG["max_gap_fail_s"]:
                issues.append(("fail", f"{dropped} dropped frames, longest gap {gaps.max():.2f} s"))
            elif dropped:
                issues.append(("warn", f"{dropped} dropped frames"))
        fi = g["frame_index"].to_numpy()
        if not np.array_equal(fi, np.arange(fi[0], fi[0] + n)):
            issues.append(("warn", "frame_index is not consecutive"))

        # 5. leader vs follower
        if ds.action_key is not None:
            action = to_matrix(g[ds.action_key])
            if action.shape == state.shape:
                lag = estimate_lag(action, state, int(CONFIG["max_lag_s"] * ds.fps))
                a = action[: n - lag] if lag else action
                err = np.abs(a - state[lag:])
                mean_err, max_err = np.nanmean(err, axis=0), np.nanmax(err, axis=0)
                row["follower_lag_frames"] = lag
                row["track_err_mean"] = round(float(np.nanmean(mean_err)), 3)
                for i, nm in enumerate(names):
                    row[f"track_mean_{nm}"] = round(float(mean_err[i]), 3)
                bad = [names[i] for i in range(len(names)) if i != gripper_idx and (
                    mean_err[i] > CONFIG["track_mean_warn_deg"] * deg or max_err[i] > CONFIG["track_max_warn_deg"] * deg)]
                if bad:
                    issues.append(("warn", f"follower not tracking leader well: {', '.join(bad)}"))

        # extras: idle start/end, gripper use
        # speed over a ~0.2 s window so sensor noise doesn't count as movement
        w = max(1, round(0.2 * ds.fps))
        sm = pd.DataFrame(state).rolling(w, min_periods=1, center=True).mean().to_numpy()
        speed = (np.max(np.abs(sm[w:] - sm[:-w]), axis=1) / (w * dt)) if n > w else np.array([0.0])
        moving = np.where(speed > CONFIG["idle_speed_deg_s"] * deg)[0]
        idle_start = (moving[0] if len(moving) else n) * dt
        idle_end = ((len(speed) - 1 - moving[-1]) if len(moving) else n) * dt
        row["idle_start_s"], row["idle_end_s"] = round(idle_start, 2), round(idle_end, 2)
        if idle_start > CONFIG["idle_warn_s"] or idle_end > CONFIG["idle_warn_s"]:
            issues.append(("warn", f"idle {idle_start:.1f}s at start / {idle_end:.1f}s at end - consider trimming"))
        if gripper_idx is not None and grip_range:
            used = rng[gripper_idx] / grip_range
            row["gripper_used_frac"] = round(float(used), 2)
            if used < CONFIG["gripper_min_frac"]:
                issues.append(("warn", "gripper barely moved - did the grasp happen?"))

        levels = [lvl for lvl, _ in issues]
        row["status"] = "fail" if "fail" in levels else "warn" if "warn" in levels else "pass"
        row["keep_for_training"] = row["status"] != "fail"
        row["issues"] = " | ".join(f"[{lvl}] {msg}" for lvl, msg in issues)
        rows.append(row)

    cols_first = ["episode_index", "status", "keep_for_training", "success", "length_s", "issues"]
    df = pd.DataFrame(rows)
    return df[cols_first + [c for c in df.columns if c not in cols_first]]


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def write_outputs(report: pd.DataFrame, ds: Dataset, out: Path, units: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    report.to_csv(out / "report.csv", index=False)

    counts = report["status"].value_counts().to_dict()
    lines = [
        f"# Episode quality report: `{ds.root.name}`", "",
        f"- Episodes: **{len(report)}**  |  pass {counts.get('pass', 0)}  |  warn {counts.get('warn', 0)}  |  fail {counts.get('fail', 0)}",
        f"- FPS: {ds.fps:g}  |  joints: {', '.join(ds.joint_names)}  |  units: {units}",
        f"- Success labels: {(report['success'] != 'unknown').sum()} of {len(report)} episodes labeled", "",
    ]
    if "track_err_mean" in report:
        tcols = [c for c in report.columns if c.startswith("track_mean_")]
        worst = report[tcols].mean().sort_values(ascending=False)
        lines += ["## Leader/follower tracking (mean error per joint, all episodes)", ""]
        lines += [f"- {c.removeprefix('track_mean_')}: {v:.3f} {units}" for c, v in worst.items()]
        lines += [""]
    bad = report[report["status"] != "pass"]
    lines += ["## Episodes to look at", ""]
    if bad.empty:
        lines += ["None - every episode passed."]
    else:
        lines += ["| episode | status | issues |", "|---|---|---|"]
        lines += [f"| {r.episode_index} | {r.status} | {r.issues} |" for r in bad.itertuples()]
    lines += ["", "Excluded from training (status = fail): " +
              (", ".join(str(e) for e in report.loc[~report['keep_for_training'], 'episode_index']) or "none")]
    (out / "summary.md").write_text("\n".join(lines) + "\n")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[note] matplotlib not installed - skipping plots")
        return

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(report["length_s"], bins=20, color="#4C78A8")
    ax.set(xlabel="episode length (s)", ylabel="episodes", title="Episode lengths")
    fig.tight_layout(); fig.savefig(out / "episode_lengths.png", dpi=120); plt.close(fig)

    tcols = [c for c in report.columns if c.startswith("track_mean_")]
    if tcols:
        fig, ax = plt.subplots(figsize=(7, 4))
        means = report[tcols].mean()
        ax.bar([c.removeprefix("track_mean_") for c in tcols], means, color="#F58518")
        ax.set(ylabel=f"mean |leader - follower| ({units})", title="Tracking error by joint")
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
        fig.tight_layout(); fig.savefig(out / "tracking_error.png", dpi=120); plt.close(fig)

    if "jerk_spikes" in report:
        fig, ax = plt.subplots(figsize=(7, 4))
        colors = report["status"].map({"pass": "#54A24B", "warn": "#EECA3B", "fail": "#E45756"})
        ax.bar(report["episode_index"], report["jerk_spikes"], color=colors)
        ax.set(xlabel="episode", ylabel="jerk spikes", title="Jerk spikes per episode (color = status)")
        fig.tight_layout(); fig.savefig(out / "jerk_spikes.png", dpi=120); plt.close(fig)


def make_label_template(ds: Dataset, path: Path) -> None:
    g = ds.frames.groupby("episode_index")
    df = pd.DataFrame({"episode_index": list(g.groups), "length_s": (g.size() / ds.fps).round(1).to_numpy(),
                       "success": "", "notes": ""})
    df.to_csv(path, index=False)
    print(f"Wrote {path}. Fill in 'success' with yes/no for each episode, then pass it with --labels.")


# ---------------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser(description="Quality-check every episode of a LeRobot dataset.")
    p.add_argument("--root", required=True, help="dataset folder (contains meta/ and data/)")
    p.add_argument("--out", default="qc_report", help="output folder (default: qc_report)")
    p.add_argument("--units", choices=["rad", "deg"], default="rad", help="units of joint values in the dataset")
    p.add_argument("--urdf", help="robot URDF, to read joint limits from")
    p.add_argument("--limits", help="YAML of joint limits instead of a URDF (see joint_limits_example.yaml)")
    p.add_argument("--labels", help="CSV with episode_index,success,notes")
    p.add_argument("--make-label-template", metavar="CSV", help="write a blank labels CSV and exit")
    p.add_argument("--state-key", default="observation.state")
    p.add_argument("--action-key", default="action")
    p.add_argument("--gripper", help="name of the gripper joint (default: any joint with 'gripper' in its name)")
    p.add_argument("--validation-json", help="also write the frozen rebot.parallel/1 validation reports to this JSON file")
    args = p.parse_args()

    ds = load_dataset(Path(args.root).expanduser(), args.state_key, args.action_key)
    if args.make_label_template:
        make_label_template(ds, Path(args.make_label_template))
        return

    gname = args.gripper or next((n for n in ds.joint_names if "gripper" in n.lower()), None)
    gripper_idx = ds.joint_names.index(gname) if gname in ds.joint_names else None

    report = analyze(ds, load_limits(args, ds.joint_names), load_labels(args.labels), args.units, gripper_idx)
    out = Path(args.out)
    write_outputs(report, ds, out, args.units)

    if args.validation_json:
        labels = load_labels(args.labels)
        validation_reports = []
        episode_indexes = sorted(ds.frames["episode_index"].dropna().unique())
        for raw_episode_index in episode_indexes:
            episode_index = int(raw_episode_index)
            success = "unknown"
            if labels:
                labeled, _notes = labels.get(episode_index, (None, ""))
                if labeled is True:
                    success = "success"
                elif labeled is False:
                    success = "failure"
            bundle = bundle_from_legacy_dataset(
                ds,
                episode_index,
                outcome=success,
                units=args.units,
                state_key=args.state_key,
                action_key=args.action_key,
            )
            validation_reports.append(validate_episode(bundle, {"gap_factor": CONFIG["gap_factor"]}))

        validation_path = Path(args.validation_json)
        validation_path.parent.mkdir(parents=True, exist_ok=True)
        validation_payload = {
            "schema_version": "rebot.validation-batch/1",
            "dataset_root": str(ds.root),
            "reports": validation_reports,
        }
        validation_path.write_text(
            json.dumps(validation_payload, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        print(f"Validation JSON: {validation_path}")

    c = report["status"].value_counts().to_dict()
    print(f"{len(report)} episodes: {c.get('pass', 0)} pass, {c.get('warn', 0)} warn, {c.get('fail', 0)} fail")
    print(f"Report: {out / 'report.csv'}  |  Summary: {out / 'summary.md'}")


if __name__ == "__main__":
    main()
