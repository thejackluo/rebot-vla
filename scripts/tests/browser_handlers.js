// Optional Node-only regression probe; Node is NOT needed to run the app.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const source = fs.readFileSync(process.argv[2], "utf8");

function extract(start, end) {
  const first = source.indexOf(start);
  const last = source.indexOf(end, first);
  assert(first >= 0 && last > first, `Cannot find handler ${start}`);
  return source.slice(first, last);
}

assert(!source.includes("updateDirtyUi("), "UI must call the defined renderDirtyUi helper");
assert(source.includes('category: "task",'), "Task errors must match the pipeline category");

let dirtyUpdates = 0;
const state = { label: {}, loadGeneration: 1, episodeKey: "ep-test" };
const dirty = extract("  function markLabelDirty()", "  function validateInterval(");
new Function("state", "renderLabelState", "renderDirtyUi",
  `${dirty}; markLabelDirty();`)(state, () => {}, () => dirtyUpdates++);
assert(state.label.dirty);
assert.equal(dirtyUpdates, 1);

const validation = extract("  async function runValidation()", "  // ---------------------------------------------------------------- export");
const configs = [];
const api = {
  post: async (_path, body) => {
    configs.push(body.config);
    return { run_id: body.config.run_id };
  },
  get: async () => [],
};
let counter = 0;
const elements = { "validation-config": { value: "" }, "validation-status": {} };
const run = new Function("state", "$", "API", "requireEpisode", "nowId",
  "episodePathFor", "renderValidation", "setMessage",
  `${validation}; return runValidation;`)(
    state, (id) => elements[id], api, () => true,
    () => `validation-${++counter}`, () => "/validate", () => {}, () => {},
  );
(async () => {
  await run();
  await run();
  assert.equal(configs.length, 2);
  assert.notEqual(configs[0].run_id, configs[1].run_id);
  console.log("Browser dirty-state, task-category, and repeated-validation regressions passed.");
})().catch((error) => { console.error(error); process.exitCode = 1; });
