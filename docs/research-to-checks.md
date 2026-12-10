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

## Smoothness is not a quality score yet

**Report observation (December 2 journal):** the checker catches synthetic
defects, but a threshold on real demonstrations is still unknown. A quick
correction after a missed grasp can produce the same spike that a smoothness
score would flag as noise, when that recovery may be exactly the motion to
learn.

**Report observation (CuraEval):** a frequency-based position score ranked the
square-task demonstrations almost the same way episode length did. Jack is
checking whether a jerk-style score has the same problem — whether it is really
measuring a distinct quality or mostly reproducing duration.

**Implemented evidence:** the checker detects concrete defects (duplicate
timestamps, null actions, truncated vectors) on controlled copies. It does not
emit a demonstration-quality or smoothness cutoff.

**What is open:** any smoothness cutoff needs calibration against real
demonstrations. A useful check would replay the same path at two speeds and add
a small wobble to see which change moves the score more, and whether a cutoff
drops bad motion or mostly one operator's episodes. None of this is implemented.

## Diversity and covariate shift

**Report observation (November 18 and December 1 journals):** the smoothest
demonstrations can all start from the same narrow condition, so keeping only
them may train a policy that fails when the object starts near an edge.
Separately, RoboMimic shows that two groups finishing the same task can still
train very different policies; when a demonstrator reaches too far, the next
image already differs from anything the policy saw in training (covariate shift).

**What this changes about "good" data:** a recording that passes integrity
checks is not automatically a useful demonstration. Whether the operator
succeeded and whether a policy learns anything transferable from the run are
different questions. Coverage of starting positions and recoveries matters as
much as validity.

**Implemented evidence:** the pipeline preserves source identity and per-channel
semantics so that coverage and selection decisions can later be made on honest
metadata rather than on silently merged vectors. Nothing yet measures diversity
of initial states or recovery coverage.

**What remains research:** separating variation that teaches the policy from
variation that is operator noise, and selecting or augmenting demonstrations
accordingly. See the [research direction](planning/research-direction.md) for
the proposed three-way selective-training comparison and augmentation thinking.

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
- **Current research direction:** the selective-demonstration question, the
  three-way experiment, and the diffusion-policy baseline in
  [the research direction](planning/research-direction.md).
- **Future Plans:** testing the already integrated workflow on actual team
  recordings, then the [VLA baseline plan](planning/vla-roadmap.md).

Credit the pinned SO-101 dataset when footage appears. Those images are public
source demonstrations, not recordings of the team's ReBot. Demo notes and
approval records created for screenshots are workflow examples, not expert labels.
