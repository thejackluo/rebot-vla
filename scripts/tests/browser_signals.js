// Optional Node-only probe of pure trace helpers; no DOM or model is required.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const source = fs.readFileSync(process.argv[2], "utf8");
const start = source.indexOf("  function traceNumber(");
const end = source.indexOf("  // --------------------------------------------------------- trace drawing", start);
assert(start >= 0 && end > start, "Cannot find the pure trace helper block");
const { traceNumber, traceGroups, tracePoints, traceSampleNear, traceDuration } =
  new Function(`${source.slice(start, end)}; return {
    traceNumber, traceGroups, tracePoints, traceSampleNear, traceDuration
  };`)();

assert.equal(traceNumber(0), 0);
for (const value of [null, undefined, "", "1", true, NaN, Infinity]) {
  assert.equal(traceNumber(value), null, "Invalid source tokens cannot become plotted values");
}

const stream = (units = ["deg", "normalized_percent"], clock = "source-clock") => ({
  names: ["shoulder_pan.pos", "gripper.pos"],
  units, clock_id: clock, semantics: "unknown", nominal_rate_hz: 10,
  samples: [],
});
const bundle = { duration_s: 1, streams: { state: stream(), action: stream() } };
const before = JSON.stringify(bundle);
const groups = traceGroups(bundle);
assert.equal(groups.length, 2);
assert(groups.every((group) => group.series.length === 2));
assert(groups.every((group) => group.series.every((series) => series.semantics === "unknown")));
assert.equal(JSON.stringify(bundle), before, "Rendering must not relabel source semantics");

const differentUnits = JSON.parse(before);
differentUnits.streams.action.units[0] = "rad";
assert.equal(traceGroups(differentUnits).length, 3, "Degrees and radians must not share an axis");
const differentClock = JSON.parse(before);
differentClock.streams.action.clock_id = "another-clock";
assert.equal(traceGroups(differentClock).length, 4, "Unaligned clocks must not be paired");
const missingClock = JSON.parse(before);
missingClock.streams.state.clock_id = null;
missingClock.streams.action.clock_id = null;
assert.equal(traceGroups(missingClock).length, 4, "Two unknown clocks are not a verified common clock");
const missingUnit = JSON.parse(before);
missingUnit.streams.state.units = [null, null];
missingUnit.streams.action.units = [null, null];
assert.equal(traceGroups(missingUnit).length, 4, "Two missing units cannot establish compatibility");

const sample = (id, t, value, frame = null) => ({
  sample_id: id, t_s: t, values: [value], frame_index: frame,
});
const series = {
  index: 0, rate: 10,
  samples: [
    sample("a", 0, 0), sample("b", 0.1, 1), sample("bad", 0.2, null),
    sample("c", 0.3, 3), sample("gap", 0.6, 6), sample("reset", 0.5, 5),
    sample("outside", 3, 30), sample("after-outside", 0.7, 7),
  ],
};
const original = JSON.stringify(series);
const points = tracePoints(series, 1);
assert.deepEqual(points.map((point) => point.sampleId), ["a", "b", "c", "gap", "reset", "after-outside"]);
assert.deepEqual(points.map((point) => point.breakBefore), [true, false, true, true, true, true]);
assert.equal(JSON.stringify(series), original, "Plot helpers cannot sort or repair source samples");
assert.equal(traceSampleNear(series, 0.1, 1).value, 1);
assert.equal(traceSampleNear(series, 0.2, 1), null, "Missing values cannot be interpolated");
assert.equal(traceSampleNear(series, 0.4, 1), null, "Do not carry a stale sample across a known-rate gap");
const unknownRate = traceSampleNear({ ...series, rate: null }, 0.4, 1);
assert.equal(unknownRate.t, 0.3);
assert(Math.abs(unknownRate.offset + 0.1) < 1e-9, "Unknown-rate samples retain their explicit time offset");

const indexGap = tracePoints({
  index: 0, rate: null,
  samples: [sample("a", 0, 1, 0), sample("b", 0.1, 2, 2), sample("c", 0.2, 3, 3)],
}, 1);
assert.deepEqual(indexGap.map((point) => point.breakBefore), [true, true, false]);
assert.equal(traceDuration(bundle), 1);
assert.equal(traceDuration({ streams: { state: { samples: [sample("a", 2.5, 1)] } } }), 2.5);
assert.equal(traceDuration({}), 1);

const renderStart = source.indexOf("  function renderHarnessResult(");
const renderEnd = source.indexOf("  async function submitHarness(", renderStart);
assert(renderStart >= 0 && renderEnd > renderStart);
const box = { innerHTML: "" };
const render = new Function("$", "esc", "statusClass",
  `${source.slice(renderStart, renderEnd)}; return renderHarnessResult;`)(
    () => box, (value) => String(value).replaceAll("<", "&lt;"), () => "status",
  );
const run = {
  mode: "mock", execution_allowed: false, run_id: "test-run",
  plan: { status: "needs_grounding", steps: [
    { step_id: "actual-1", skill: "approach", arguments: { object_ref: "<vial>" }, depends_on: [], completion_conditions: ["approach_reached"] },
    { step_id: "actual-2", skill: "grasp", arguments: { object_ref: "vial" }, depends_on: ["actual-1"], completion_conditions: ["object_held"] },
  ] },
  blockers: [{ code: "grounding_unavailable", message: "No calibrated scene." }],
  action_validation: { state: "skipped" },
};
const beforeRun = JSON.stringify(run);
render(run);
const stepList = box.innerHTML.split('<ol class="plan-steps">')[1].split("</ol>")[0];
assert.equal((stepList.match(/<li><strong>/g) || []).length, 2, "Render actual returned steps, not six hardcoded ones");
assert(box.innerHTML.includes("actual-1 — approach"));
assert(box.innerHTML.includes("Depends on: actual-1"));
assert(box.innerHTML.includes("execution_allowed <strong>false</strong>"));
assert(!box.innerHTML.includes("<vial>"), "Source argument text must be escaped");
assert.equal(JSON.stringify(run), beforeRun);
render(null);
assert.equal(box.innerHTML, "");
console.log("Trace grouping, units/clocks, missing values, gaps, sample readouts, and source preservation passed.");
