# How the report connects to the checks

This page maps the learning points in Jack's supplied Fall 2026 semester report
to the implemented tools. It is not a claim that the original research journal
has been inspected: exact dated journal entries or citations still need to be
linked when that source is available.

## Timestamps and sampling frequency

**Report observation:** a camera and joint stream can run at different rates.
Incorrect alignment can pair an action with the wrong observation.

**Implemented evidence:** the
[timing check](../03_validation_harness/data_checker/validation.py) uses each
stream's `nominal_rate_hz` for gap expectations, while keeping original sample
order, repeated timestamps, backwards jumps, and frame-index gaps visible.
The [rate tests](../03_validation_harness/tests/test_timing_rates.py) include
100 Hz state, 20 Hz action, and a 30 FPS camera.

**What this does not prove:** a monotonic stream or playable video does not
establish sensor-clock alignment. Camera mappings remain metadata-only unless
independently verified. The shared video/plot cursor is an episode-time view,
not a synchronization measurement.

## Invalid values and action representations

**Report observation:** importing a recording means more than finding arrays
with the expected number of values. Different arms can use different joints,
units, clocks, and action meanings.

**Implemented evidence:** schema checks detect malformed/ragged samples;
finite-value checks flag invalid state/action/timestamps. Adapters preserve
ordered channel names, per-channel units, and original references. Invalid
numeric tokens become nulls with quality events rather than repaired values.

The browser's **One data contract** view shows the current bundle's schema,
source identity, streams, units, clocks, counts, and registered recordings.
It can download the actual normalized episode JSON.

**What this does not prove:** matching dimensions do not establish comparable
control conventions or cross-arm transfer. The gripper's normalized channel is
not an arm angle, and unknown signal semantics cannot be renamed as measured
position without evidence.

## Recording integrity versus useful demonstrations

**Report observation:** a technically valid episode may still contain a failed
grasp, unnecessary corrections, or behavior that is undesirable to imitate.

**Implemented evidence:** validation integrity, publisher/human outcome,
annotation approval, and export eligibility are separate fields. The reviewer
stores task-error observations independently of automated recording findings.
The pure validator leaves training eligibility undecided.

**What remains research:** whether filtering demonstrations improves learning.
That needs compatible expert actions, a working policy baseline, grouped
held-out evaluation, and comparisons between unfiltered, filtered, and
size-matched random subsets. No such improvement is established by these checks.

## Component testing before system integration

**Report observation:** small independently tested modules make integration
failures easier to identify.

**Implemented evidence:** the four components have independent suites, and the
review component has a real-service integration runner. The browser's
controlled-fault suite changes separate copies, then matches expected codes
to injected sample IDs.

**What the result means:** detecting a duplicate timestamp, null action, or
truncated vector shows checker behavior on those deliberate changes. It does
not mean the original public footage is corrupt or provide a real-world
accuracy estimate.

## Visual evidence and its limits

The signal viewer pairs state/action curves only when channel name, declared
unit, and declared clock agree. Solid/dashed lines, numeric axes, a shared
playhead, selection shading, and nearby recorded-sample values make the
relationship inspectable. Invalid samples, rate-based gaps, index gaps, and
backwards timestamps break the drawn line.

Values are not interpolated. A nearby-sample readout names its actual sample,
time, and cursor offset; a known-rate gap does not reuse a stale value.
`unknown` signal semantics are explained as unverified meaning, not missing
measurements.

No joint locations or physical angles are inferred from image pixels. A
calibrated robot model, link/frame definitions, camera calibration, and verified
channel semantics would be needed for that separate overlay.

## Suggested report placement

- **Summary:** episode playback, the standardized contract, and saved annotations.
- **Learning Point 1:** numeric traces, integrity results, and controlled-copy faults.
- **Learning Point 2:** preserved units/clock/channel distinctions; explicitly
  identify transferability as a question, not an experimentally validated result.
- **Future Plans:** testing the already integrated workflow on actual team
  recordings, then the [VLA baseline plan](planning/vla-roadmap.md).

Credit the pinned SO-101 dataset when footage appears. Those images are public
source demonstrations, not recordings of the team's ReBot. Demo notes and
approval records created for screenshots are workflow examples, not expert labels.
