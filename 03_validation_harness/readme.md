# Episode Quality Checks (`03_validation_harness/`)

> **Unvalidated starting point.** Jack identified this as a teammate-recommended tool, not his completed implementation. The commands, intended detections, thresholds, and original notes below have not been independently verified in this documentation pass. Use the [validation specification](../docs/components/validation-harness.md) and [progress tracker](../docs/planning/progress.md) for the current plan. No detection counts or training-approval claims are established.

An existing prototype for inspecting demonstration recordings. It attempts episode checks and writes review reports. Treat findings as review candidates, not instructions to delete recordings or automatic approval for training. No team demonstration dataset has been supplied for this workflow yet.

| File | What it does |
|---|---|
| `check_episodes.py` | The checker. Run it after every recording session. |
| `make_fake_dataset.py` | Makes a fake dataset with planted problems, so you can try the checker before real data exists. |
| `joint_limits_example.yaml` | Template for joint limits, if you don't use the URDF. |

## Setup

```bash
# pyarrow is not always pulled in by lerobot, and pandas needs it for .parquet
pip install numpy pandas pyarrow matplotlib pyyaml
# optional, for checking video frame counts: install ffmpeg (includes ffprobe)
#   macOS: brew install ffmpeg    Ubuntu: sudo apt install ffmpeg
#   Windows: winget install Gyan.FFmpeg   (or choco install ffmpeg)
```

If you see `ImportError: Unable to find a usable engine; tried using: 'pyarrow', 'fastparquet'`,
you are missing `pyarrow` — run `python -m pip install pyarrow`. Also make sure `python` and `pip`
point at the same interpreter (`python -m pip ...` avoids the mix-up).

## Quick start (no robot needed)

```bash
python make_fake_dataset.py --out fake_dataset
python check_episodes.py --root fake_dataset --urdf fake_dataset/fake_robot.urdf \
    --labels fake_dataset/labels.csv --out qc_report
```

Open `qc_report/summary.md` if execution succeeds. The generator intends episodes 0, 1 and 6 as controls and plants problems in the others. Record actual findings and false alarms; those intended outcomes are not verified results. These are synthetic joint signals, not physics-based robot demonstrations.

## On real data

```bash
# 1. make a labels file and fill in success yes/no for each episode
python check_episodes.py --root ~/.cache/huggingface/lerobot/<user>/<dataset> --make-label-template labels.csv

# 2. run the checks
python check_episodes.py --root ~/.cache/huggingface/lerobot/<user>/<dataset> \
    --urdf path/to/reBot.urdf --labels labels.csv --units rad --out qc_report
```

LeRobot saves recordings to `~/.cache/huggingface/lerobot/<repo-id>` by default. `--root` is the folder that contains `meta/` and `data/`.

**Get `--units` right.** If the dataset stores degrees but you pass `rad` (or the other way round), every threshold is off by about 57x, and almost every episode gets flagged or none do.

## What "success" means

Success is whether the demo actually finished the task: the cube ended up in the bowl, the drawer got closed, and so on.

It matters because imitation learning copies whatever is in the data. If an episode shows the arm dropping the cube, the policy learns to drop the cube. A failed demo can be perfectly clean data (smooth motion, no dropped frames) and still teach the wrong thing, so the other checks can't catch it.

Inspect the selected dataset for outcome labels; do not assume they are available or absent. This prototype reads success from an optional labels CSV. Possible team-labeling approaches:

1. **Labels file (what this script uses).** After a session, run `--make-label-template`, fill in `yes`/`no` for each episode (plus an optional note like "dropped the cube"), and pass the file with `--labels`. Episodes marked `no` are set to `fail` and excluded from training.
2. **Key press during recording.** The leader-follower team could add a key that marks the episode as success or failure at the end, saved into the dataset. That is less work later, but needs a change to the recording script.
3. **Automatic, in simulation.** In MuJoCo you know where the object ended up, so success can be computed exactly.

Without labels, success shows as `unknown` and nothing is excluded for that reason.

## What gets checked

| # | Check | How | Flag |
|---|---|---|---|
| 1 | **Length** | frames / fps, compared with the median episode | `fail` under 1 s; `warn` under 0.5x or over 2x the median |
| 1 | **Success** | from the labels file | `fail` if labeled `no` |
| 2 | **Joint limits** | limits from the URDF (or YAML); counts frames within 2° of a limit | `warn` if a joint sits at its limit for 5+ frames; `fail` if it goes past the limit (usually calibration or units) |
| 3 | **Jerky motion** | jerk = 3rd difference of joint positions; spike = far above the dataset's typical jerk (median + 12 x MAD per joint). Gripper excluded, since it's meant to snap. | `warn` if more than 3 spikes |
| 3 | **Frozen joint** | joint range over the whole episode | `warn` if a joint moved less than 0.1° (stuck sensor or unplugged motor) |
| 4 | **Dropped frames** | gaps between timestamps vs. 1/fps | `warn` if any; `fail` if over 2% of frames or any gap over 0.5 s |
| 4 | **Camera/joint sync** | video frame count (ffprobe) vs. rows of joint data | `fail` if they differ by more than 2 frames per episode |
| 5 | **Leader vs. follower** | `action` (leader) minus `observation.state` (follower), after estimating how many frames the follower lags | `warn` if mean error per joint > 3° or max > 10° |
| + | NaN values | | `fail` |
| + | Idle at start/end | joint speed under 2°/s | `warn` if over 2 s (trim it) |
| + | Gripper unused | gripper range vs. its range across the dataset | `warn` if under 10% (the grasp probably didn't happen) |

All thresholds are in the `CONFIG` block at the top of `check_episodes.py`. They are starting guesses: tune them once there are 20–30 real reBot episodes to look at.

## Output

- **`report.csv`**: one row per episode. Key columns are `status` (pass / warn / fail), `keep_for_training`, `issues`, and the measured numbers (`follower_lag_frames`, `track_mean_<joint>`, `jerk_spikes`, `dropped_frames`, ...).
- **`summary.md`**: counts, tracking error per joint, and a table of every episode that needs a look.
- **`episode_lengths.png`, `tracking_error.png`, `jerk_spikes.png`**: quick plots.

**`warn` means look at it, not throw it out.** Open the episode in a viewer and decide. The current code marks only `fail` episodes as `keep_for_training = False`; do not use that field as training approval when required checks or outcome labels are unavailable. Separating integrity, outcomes, and eligibility is planned.

To look at an episode, use LeRobot's viewer (`lerobot-dataset-viz`, which can also stream into Foxglove) or Rerun.

## Things to agree on with the leader-follower team

The script currently assumes these. Changing flags alone cannot establish compatible semantics, per-channel units, or synchronization. Confirm the mapping before enabling the relevant checks.

1. **`action` and `observation.state` must represent comparable commands/measurements**, with verified mapping and units. Do not assume `action` is the raw leader position. The current code does not enforce this distinction.
2. **Joint names in `meta/info.json` match the URDF** (`joint1` ... `joint6`, `gripper`), so limits can be matched. Names like `joint1.pos` also work.
3. **Units** (radians or degrees) are the same everywhere.
4. **A fixed frame rate** (e.g. 30 fps).
5. **How success gets marked** (see above).

## Known limitations

- Contains intended v3.0/v2.1 loading paths; actual compatibility and the claimed synthetic-test behavior remain unverified. A fixed public dataset and regression tests are required before advertising support.
- The video check compares frame counts only. It can't tell whether a camera froze while still producing frames.
- Jerk thresholds are relative to the dataset itself. If every episode is jerky, none will stand out, so check `max_jerk_x_threshold` and look at a few episodes by eye.
