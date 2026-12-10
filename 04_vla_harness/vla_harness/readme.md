# Inside the mock task harness

The [component guide](../readme.md) covers supported prompts and CLI usage.
This package is deliberately small: it tests interfaces, not a learned policy.

## `service.py`: coordinate the request

[`run_harness`](service.py) accepts request, episode, and annotation dictionaries.
It validates inputs, resolves a referenced instruction, selects a status, builds
a template plan, checks the plan and optional fixture actions, and returns the
run record.

`_resolve_instruction_binding` checks saved record revision, annotation kind,
approval/reviewer, exact wording, semantic instruction revision, task, and
episode. It rejects an old approved revision if a newer revision is supplied.
A null publisher task ID can coexist with the explicit project identity on the
request and approved annotation; a conflicting declared ID cannot.

The service performs no I/O. Files and logs belong to [`run.py`](../run.py).

## `task_plans.py`: symbolic intent

[`task_plans.py`](task_plans.py) declares the supported skills, plan statuses,
symbolic objects, and two prompt templates.

`normalize_prompt` changes lookup text only. `template_key_for_prompt` selects
one declared template; `is_ambiguous_prompt` handles the explicit ambiguous case.
`build_plan` preserves original wording and builds step dependencies,
preconditions, and completion conditions.

Symbolic references such as “the vial” do not include verified object poses.
Adding a new template expands deterministic test behavior, not learned language
understanding or hardware capability.

## `validation.py`: reject inconsistent records

[`validation.py`](validation.py) checks request/context envelopes and plan
structure. Plan validation checks required fields, IDs, known skills/arguments,
object references, dependency edges/cycles, blockers, and clarification content.
It also rejects coordinate/joint-target arguments that do not belong in a
symbolic template plan.

Malformed request envelopes raise the structured domain error. A binding
failure can instead be a well-formed returned run with status `rejected`.
Callers must inspect plan status, not just whether the function returned.

## `mock_policy.py`: explicitly artificial action values

[`mock_policy.py`](mock_policy.py) validates optional fixture action profiles.
Names, units, bounds, values, and gripper convention are declared rather than
guessed. `accepted_mock_action` returns a clean copy only after validation.

No profile means no action. Invalid values are rejected, not corrected.
Valid fixture values still remain artificial and non-executable.

## Public imports and extension boundary

[`__init__.py`](__init__.py) re-exports the service, prompt normalizer, and public
validators. The package currently imports no model or robot library.

A future real-model adapter should be separate from this template implementation
and identify its mode, preprocessing, model revision, output representation,
and limitations. It must not silently reuse mock evidence as inference results.
The [VLA roadmap](../../docs/planning/vla-roadmap.md) describes the proposed
readiness checks before doing that work.

Tests under [`tests/`](../tests/) cover template behavior, binding failures,
graph validation, fixture actions, and CLI evidence/overwrite handling.
