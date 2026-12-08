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

const validation = extract("  async function runValidation()", "  // ---------------------------------------------------------------- faults");
const posts = [];
const gets = [];
const api = {
  post: async (path, body) => {
    posts.push({ path, body });
    return {
      run_id: `validation-${posts.length}`,
      integrity_status: "pass",
      outcome: "unknown",
      training_eligibility: "undecided",
      checks: [],
    };
  },
  get: async (path) => {
    gets.push(path);
    return [];
  },
};
let counter = 0;
const elements = { "validation-config": { value: "" }, "validation-status": {} };const validationState = {
  label: {},
  loadGeneration: 1,
  episodeKey: "ep-test",
  validation: null,
  selectedFinding: null,
  findingDirty: false,
  records: [],
};
const run = new Function("state", "$", "API", "requireEpisode",
  "episodePathFor", "renderValidation", "setMessage",
  `${validation}; return runValidation;`)(
    validationState, (id) => elements[id], api, () => true,
    () => "/validate", () => {}, () => {},
  );
(async () => {
  await run();
  await run();
  assert.equal(posts.length, 2, "Repeated validation must post twice");
  assert(posts.every((entry) => entry.path === "/validate"));
  assert(posts.every((entry) => entry.body && typeof entry.body === "object"
    && Object.prototype.hasOwnProperty.call(entry.body, "config")),
  "Validation posts must carry a config key (null or object)");
  assert.equal(gets.length, 2);
  console.log("Browser dirty-state, task-category, and repeated-validation regressions passed.");
})().catch((error) => { console.error(error); process.exitCode = 1; });
