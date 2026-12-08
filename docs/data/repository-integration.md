# Team repositories and ReBot integration

## Inspection scope

Locally inspected: user-supplied `reBot-main/` snapshot, the checker baseline originally inspected at `e98a00a067bcbbb076033e000945ba061567d148`, and the subsequently added `00_data-collect/` checkout.

The snapshot is untracked in this checkout and has no supplied upstream commit identity. It was not installed or executed. Do not treat its filenames, comments, calibration outputs, or tests as a fresh hardware validation.

Initial web requests to private/internal repositories returned GT sign-in pages. A later local `00_data-collect/` checkout is now source-inspected at clean commit `67f3c32550a7013e3f972ed47ae6d189218c9cfd`; it was not run. `theAutobot` remains described only by Jack's supplied notes. Organization counts and update-date summaries have not been independently checked.

## Repository boundaries

- **[rebot-vla](https://github.com/thejackluo/rebot-vla):** proposed public-data review, validation, language annotation, and offline evaluation tools.
- **[reBot](https://github.gatech.edu/VIP-AutoBots/reBot):** local snapshot inspected; robot-control and calibration reference.
- **[data-collect](https://github.gatech.edu/VIP-AutoBots/data-collect):** local source now inspected; contains leader publishing/mapping, mock feedback, and a CSV logger. Camera recording and a LeRobot exporter are not implemented in the inspected logger.
- **[theAutobot](https://github.gatech.edu/VIP-AutoBots/theAutobot):** supplied notes describe the broader modular robot/autonomy stack. Do not couple the first laptop demo to mobile bring-up.

Do not duplicate ROS recording/control work before inspecting the actual interfaces. Ask owners for a minimal export and schema; this repository should consume it.

## Newly inspected recorder interface

[`data_logger.py`](../../00_data-collect/leader-follower/data_logger.py) records leader, mapped target, and feedback streams separately. It preserves source timestamps plus multiple receive clocks and writes episode metadata/configuration copies. Its completed/failed status describes recording termination, not task outcome.

[`joint_mapping.json`](../../00_data-collect/leader-follower/joint_mapping.json) currently maps five leader channels to five mock joints. The mapper copies leader timestamps to the mapped output and clamps its mapped positions. Those are not verified physical command application timestamps or a six-joint ReBot mapping.

No cameras, gripper recording, language instructions, or task-success labels are captured by this logger. Preserve its existing CSVs as raw input and add a separate adapter; do not label it a complete video demonstration dataset. The README still lists logger/mock feedback as next steps despite source files existing, so source presence and README plans should not be confused with runtime readiness.

See the [recording contract](lerobot-interface-contract.md) for exact fields, unresolved mapping/alignment requirements, and the proposed native-format export.

Jack's later update identifies an existing collector from Janhavi. This is an ownership/source note, not evidence that her tool is identical to this checkout. Confirm the path/version/export before adapter implementation. Collection remains upstream of our validation/review/export workflow.

## Verified from local source

### Arm and commands

[`robby.yaml`](../../reBot-main/robby/config/robby.yaml) declares:

- Arm joint order `joint1` through `joint6`.
- Frame `base_link`, TCP `gripper_tcp`.
- Configured stale-state threshold 0.5 s and goal tolerance 0.02 rad.
- Configured speed scaling default 0.1, cap 0.3.
- State topics `/joint_states` for its sim backend and `/rebotarm/joint_states` for hardware.

These are snapshot settings, not recommended sampling rates, measured latency, universal QA tolerances, or newly approved safety limits.

[`arm.py`](../../reBot-main/robby/robby/arm.py) provides `move_to`, `move_joints`, `home`, `gripper`, state access, and `stop`. Motions return a `Result` containing success/reason and available joints/error/elapsed time. A future logger can preserve those results, but they do not replace timestamped camera and measured-state streams.

### Gripper is not a seventh angular joint

[`gripper.py`](../../reBot-main/robby/robby/gripper.py) and its configuration distinguish:

- Public interface: gap in metres, or open/close.
- Simulated finger targets: each finger receives half the gap.
- Hardware mapping: configured motor-position values 0.0 closed to 5.0 open.

Do not subtract or threshold these representations as though all were radians. Record the representation, mapping version, and command/measurement provenance.

### Time is not yet a recorder contract

[`moveit_io.py`](../../reBot-main/robby/robby/moveit_io.py) maintains a per-joint receipt-time cache using a monotonic clock for freshness checks. This is not a preserved episode timestamp stream or established camera synchronization.

A recorder must preserve source timestamps where available plus receipt timing/clock identity. Define episode origins and align camera/state/commands explicitly; copying the freshness threshold does not solve recording synchronization.

### Simulation distinction

The [snapshot README](../../reBot-main/README.md) describes its sim path as a fake arm with planning/visualization. [`pick_place.py`](../../reBot-main/robby/robby/examples/pick_place.py) scripts fixed targets and planning-scene attach/detach.

This is useful integration reference, not evidence of a dynamics simulator, physical contact success, or a learned policy. The proposed ReBot Arm RS physics workflow is separate and has not been reproduced here.

### Calibration artifacts exist

The snapshot includes a [calibration guide](../../reBot-main/calibration/calibration_guide.md) and result files. [`camera_extrinsics.yaml`](../../reBot-main/calibration/results/camera_extrinsics.yaml) names `base_link` and `camera_color_optical_frame` and has a stored date of October 30, 2026.

These are existing artifacts, not calibration measurements made by this project. Verify physical setup, source revision, transform direction, and calibration validity before reuse; moving the camera/base invalidates assumptions.

### Reproducibility gap

[`rebot.repos`](../../reBot-main/rebot.repos) references external driver/SDK repositories on moving `main` branches. Future reproductions must record resolved revisions. The snapshot does not establish Andy's model checkpoint or include a verified model environment.

## Safety boundary

No hardware actions are authorized or required by this documentation work. The supplied README warns that driver launch enables motors, `safe_home` bypasses planning/cage checks, disable makes the arm limp, and zero-setting rewrites calibration.

Do not copy hardware launch/stop/calibration commands into the viewer or model harness. Software motion cancellation and output validation are not certified emergency-stop systems. Keep the first demo read-only and offline.

## Handoff questions

- [ ] Arm owner: exact variant/model, resolved commit, approved conventions and limits.
- [ ] Recorder owner: sample export, field meanings, per-channel units, clocks, and camera segmentation.
- [ ] Teleoperation owner: raw leader versus mapped follower commands; joint mapping and gripper encoding.
- [ ] Calibration owner: currently valid camera configuration and transforms.
- [ ] Team: outcome labeling, consent, public/private data boundaries, and export permission.
- [ ] Andy/model owner: reproducible prior checkpoint/environment or an explicit absence.

## Publication

Do not automatically add `reBot-main/` or the nested `00_data-collect/` repository to the public repository. Confirm license, team permission, intended distribution, and calibration/media sensitivity first. Relative source links only work where those local folders are present; upstream links may require GT access. Preserve source attribution when reusing code.
