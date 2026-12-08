"""Pure validation helpers for the mock-only VLA harness.

Public validators:

* :func:`validate_task_plan` checks a ``rebot.task-plan/0.1`` record for
  duplicate/dangling/cyclic steps, unknown skills, missing arguments, absent
  grounding, dangling symbolic object references, and smuggled coordinates.
* :func:`validate_request_envelope` and :func:`validate_context` reject
  malformed request/context envelopes with the shared domain error shape.
* :func:`validate_mock_action` is re-exported from :mod:`mock_policy` for
  callers that group all validation in one place.

No function performs I/O, imports a model, or touches robot control.
"""

from __future__ import annotations

from typing import Any

from .mock_policy import accepted_mock_action, validate_mock_action
from .task_plans import (
    COORDINATE_ARGUMENT_KEYS,
    PLAN_SCHEMA_VERSION,
    PLAN_STATUSES,
    SKILL_ARGUMENTS,
    SKILLS,
)

PARALLEL_SCHEMA_VERSION = "rebot.parallel/1"

__all__ = [
    "PARALLEL_SCHEMA_VERSION",
    "accepted_mock_action",
    "validate_context",
    "validate_mock_action",
    "validate_request_envelope",
    "validate_task_plan",
]


def _issue(
    code: str,
    message: str,
    field_path: str = "",
    step_ids: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "field_path": field_path,
        "step_ids": list(step_ids or []),
    }


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


# ---------------------------------------------------------------------------
# Task-plan validation
# ---------------------------------------------------------------------------


def _cycle_members(step_ids: list[str], edges: dict[str, list[str]]) -> list[str]:
    """Return step IDs participating in a dependency cycle."""

    state: dict[str, int] = {step_id: 0 for step_id in step_ids}
    stack: list[str] = []
    members: list[str] = []

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for dependency in edges.get(node, []):
            if dependency not in state:
                continue
            if state[dependency] == 1:
                start = stack.index(dependency)
                members.extend(stack[start:])
            elif state[dependency] == 0:
                visit(dependency)
        stack.pop()
        state[node] = 2

    for step_id in step_ids:
        if state[step_id] == 0:
            visit(step_id)
    return sorted(set(members))


def validate_task_plan(plan: Any) -> dict[str, Any]:
    """Validate a ``rebot.task-plan/0.1`` dictionary.

    Returns ``{"valid": bool, "errors": [...], "status": status-or-null}``.
    The caller's dictionary is never modified.
    """

    if not isinstance(plan, dict):
        return {
            "valid": False,
            "errors": [_issue("plan_not_object", "Task plan must be an object.")],
            "status": None,
        }

    errors: list[dict[str, Any]] = []
    status = plan.get("status")

    required_fields = (
        "schema_version",
        "request_id",
        "task_id",
        "plan_id",
        "plan_revision",
        "original_prompt",
        "instruction_ref",
        "producer_ref",
        "status",
        "clarification_questions",
        "objects",
        "steps",
        "constraints",
        "completion_conditions",
        "blockers",
    )
    for field in required_fields:
        if field not in plan:
            errors.append(
                _issue(
                    "missing_plan_field",
                    f"Task plan is missing required field {field!r}.",
                    field,
                )
            )

    if plan.get("schema_version") != PLAN_SCHEMA_VERSION:
        errors.append(
            _issue(
                "unsupported_plan_schema",
                f"Task plan schema_version must be {PLAN_SCHEMA_VERSION!r}.",
                "schema_version",
            )
        )
    if status not in PLAN_STATUSES:
        errors.append(
            _issue(
                "unsupported_plan_status",
                "Task plan status is not a declared rebot.task-plan/0.1 status.",
                "status",
            )
        )
    if not _is_nonempty_string(plan.get("request_id")):
        errors.append(
            _issue("invalid_request_id", "request_id must be a nonempty string.", "request_id")
        )
    if not _is_nonempty_string(plan.get("plan_id")):
        errors.append(_issue("invalid_plan_id", "plan_id must be a nonempty string.", "plan_id"))
    plan_revision = plan.get("plan_revision")
    if not _is_int(plan_revision) or plan_revision < 1:
        errors.append(
            _issue("invalid_plan_revision", "plan_revision must be an integer >= 1.", "plan_revision")
        )
    if not _is_nonempty_string(plan.get("task_id")):
        errors.append(_issue("invalid_task_id", "task_id must be a nonempty string.", "task_id"))
    if not isinstance(plan.get("original_prompt"), str):
        errors.append(
            _issue(
                "invalid_original_prompt",
                "original_prompt must be a string.",
                "original_prompt",
            )
        )

    instruction_ref = plan.get("instruction_ref")
    if instruction_ref is not None and not isinstance(instruction_ref, dict):
        errors.append(
            _issue(
                "invalid_plan_instruction_ref",
                "instruction_ref must be an object or null.",
                "instruction_ref",
            )
        )

    producer = plan.get("producer_ref")
    if not isinstance(producer, dict) or not _is_nonempty_string(producer.get("kind")):
        errors.append(
            _issue(
                "invalid_producer_ref",
                "producer_ref must declare a nonempty kind.",
                "producer_ref",
            )
        )

    objects = plan.get("objects")
    if not isinstance(objects, list):
        errors.append(_issue("invalid_objects", "objects must be a list.", "objects"))
        objects = []
    object_ids: set[str] = set()
    for index, obj in enumerate(objects):
        path = f"objects[{index}]"
        if not isinstance(obj, dict):
            errors.append(_issue("invalid_object", "Object entry must be an object.", path))
            continue
        object_id = obj.get("object_id")
        if not _is_nonempty_string(object_id):
            errors.append(
                _issue("invalid_object_id", "object_id must be a nonempty string.", f"{path}.object_id")
            )
            continue
        if object_id in object_ids:
            errors.append(
                _issue("duplicate_object_id", f"Duplicate object_id {object_id!r}.", path)
            )
        object_ids.add(object_id)

    steps = plan.get("steps")
    if not isinstance(steps, list):
        errors.append(_issue("invalid_steps", "steps must be a list.", "steps"))
        steps = []

    step_by_id: dict[str, dict[str, Any]] = {}
    step_order: list[str] = []
    for index, step in enumerate(steps):
        path = f"steps[{index}]"
        if not isinstance(step, dict):
            errors.append(_issue("step_not_object", "Step entry must be an object.", path))
            continue
        step_id = step.get("step_id")
        if not _is_nonempty_string(step_id):
            errors.append(
                _issue("invalid_step_id", "step_id must be a nonempty string.", f"{path}.step_id")
            )
            step_id = None
        elif step_id in step_by_id:
            errors.append(
                _issue(
                    "duplicate_step_id",
                    f"Duplicate step_id {step_id!r}.",
                    f"{path}.step_id",
                    [step_id],
                )
            )
        else:
            step_by_id[step_id] = step
            step_order.append(step_id)

        skill = step.get("skill")
        if skill not in SKILLS:
            errors.append(
                _issue(
                    "unknown_skill",
                    f"Step skill {skill!r} is not in the declared skill vocabulary.",
                    f"{path}.skill",
                    [step_id] if step_id else [],
                )
            )
            required_arguments: tuple[str, ...] = ()
        else:
            required_arguments = SKILL_ARGUMENTS[skill]

        arguments = step.get("arguments")
        if not isinstance(arguments, dict):
            errors.append(
                _issue(
                    "invalid_step_arguments",
                    "Step arguments must be an object.",
                    f"{path}.arguments",
                    [step_id] if step_id else [],
                )
            )
            arguments = {}
        for argument in required_arguments:
            if argument not in arguments or not _is_nonempty_string(arguments.get(argument)):
                errors.append(
                    _issue(
                        "missing_step_argument",
                        f"Skill {skill!r} requires a nonempty {argument!r} argument.",
                        f"{path}.arguments.{argument}",
                        [step_id] if step_id else [],
                    )
                )
        for key in arguments:
            if isinstance(key, str) and key.lower() in COORDINATE_ARGUMENT_KEYS:
                errors.append(
                    _issue(
                        "guessed_coordinates",
                        "Symbolic task plans must not contain coordinates or joint targets.",
                        f"{path}.arguments.{key}",
                        [step_id] if step_id else [],
                    )
                )

        dependencies = step.get("depends_on")
        if not isinstance(dependencies, list) or not all(
            _is_nonempty_string(dep) for dep in dependencies
        ):
            errors.append(
                _issue(
                    "invalid_dependencies",
                    "depends_on must be a list of nonempty step IDs.",
                    f"{path}.depends_on",
                    [step_id] if step_id else [],
                )
            )

        for predicate_field in ("preconditions", "completion_conditions"):
            predicates = step.get(predicate_field)
            if not isinstance(predicates, list) or not all(
                _is_nonempty_string(predicate) for predicate in predicates
            ):
                errors.append(
                    _issue(
                        "invalid_step_predicates",
                        f"{predicate_field} must be a list of nonempty predicate names.",
                        f"{path}.{predicate_field}",
                        [step_id] if step_id else [],
                    )
                )

    edges: dict[str, list[str]] = {}
    for step_id in step_order:
        step = step_by_id[step_id]
        dependencies = step.get("depends_on")
        if not isinstance(dependencies, list):
            dependencies = []
        valid_dependencies: list[str] = []
        for dependency in dependencies:
            if not _is_nonempty_string(dependency):
                continue
            if dependency not in step_by_id:
                errors.append(
                    _issue(
                        "dangling_dependency",
                        f"Step {step_id!r} depends on unknown step {dependency!r}.",
                        f"steps[{step_order.index(step_id)}].depends_on",
                        [step_id],
                    )
                )
            else:
                valid_dependencies.append(dependency)
        edges[step_id] = valid_dependencies

    cycle_members = _cycle_members(step_order, edges)
    if cycle_members:
        errors.append(
            _issue(
                "cyclic_dependencies",
                "Step dependencies must form an acyclic graph.",
                "steps",
                cycle_members,
            )
        )

    for step_id in step_order:
        arguments = step_by_id[step_id].get("arguments")
        if not isinstance(arguments, dict):
            continue
        for reference_field in ("object_ref", "target_ref", "from_ref"):
            reference = arguments.get(reference_field)
            if _is_nonempty_string(reference) and reference not in object_ids:
                errors.append(
                    _issue(
                        "dangling_object_reference",
                        (
                            f"Step {step_id!r} references undeclared symbolic object "
                            f"{reference!r}."
                        ),
                        f"steps[{step_order.index(step_id)}].arguments.{reference_field}",
                        [step_id],
                    )
                )

    blockers = plan.get("blockers")
    if not isinstance(blockers, list):
        errors.append(_issue("invalid_blockers", "blockers must be a list.", "blockers"))
        blockers = []
    else:
        for index, blocker in enumerate(blockers):
            if (
                not isinstance(blocker, dict)
                or not _is_nonempty_string(blocker.get("code"))
                or not isinstance(blocker.get("message"), str)
            ):
                errors.append(
                    _issue(
                        "invalid_blocker",
                        "A blocker requires a nonempty code and a message string.",
                        f"blockers[{index}]",
                    )
                )

    if status == "needs_grounding" and not blockers:
        errors.append(
            _issue(
                "grounding_blocker_missing",
                "A needs_grounding plan must name the missing grounding blocker.",
                "blockers",
            )
        )
    if status in ("needs_grounding", "ready_for_grounding") and not steps:
        errors.append(
            _issue(
                "empty_plan_steps",
                f"A {status} plan must contain at least one symbolic step.",
                "steps",
            )
        )

    if status == "needs_clarification":
        questions = plan.get("clarification_questions")
        if (
            not isinstance(questions, list)
            or not questions
            or not all(_is_nonempty_string(question) for question in questions)
        ):
            errors.append(
                _issue(
                    "clarification_questions_missing",
                    "A needs_clarification plan must contain clarification questions.",
                    "clarification_questions",
                )
            )
    elif not isinstance(plan.get("clarification_questions"), list):
        errors.append(
            _issue(
                "invalid_clarification_questions",
                "clarification_questions must be a list.",
                "clarification_questions",
            )
        )

    completion_conditions = plan.get("completion_conditions")
    if not isinstance(completion_conditions, list) or not all(
        _is_nonempty_string(condition) for condition in completion_conditions
    ):
        errors.append(
            _issue(
                "invalid_completion_conditions",
                "completion_conditions must be a list of nonempty predicate names.",
                "completion_conditions",
            )
        )

    constraints = plan.get("constraints")
    if not isinstance(constraints, list):
        errors.append(_issue("invalid_constraints", "constraints must be a list.", "constraints"))

    return {"valid": not errors, "errors": errors, "status": status}


# ---------------------------------------------------------------------------
# Request and context envelope validation
# ---------------------------------------------------------------------------


def validate_request_envelope(request: Any) -> dict[str, Any]:
    """Validate the harness request envelope or raise the domain ValueError.

    Structural/envelope problems raise ``ValueError({code, message, details})``.
    Scientific action-value problems are deliberately not checked here; those
    produce a rejected run through :func:`validate_mock_action`.
    """

    def fail(code: str, message: str, field: str = "") -> None:
        raise ValueError(
            {"code": code, "message": message, "details": {"field_path": field}}
        )

    if not isinstance(request, dict):
        fail("invalid_request", "Harness request must be an object.")

    if request.get("schema_version") != PARALLEL_SCHEMA_VERSION:
        fail(
            "unsupported_version",
            f"request.schema_version must be {PARALLEL_SCHEMA_VERSION!r}.",
            "schema_version",
        )
    run_id = request.get("run_id")
    if not _is_nonempty_string(run_id):
        fail("invalid_request", "request.run_id must be a nonempty string.", "run_id")
    mode = request.get("mode")
    if mode != "mock":
        fail(
            "unsupported_mode",
            "Only mode='mock' is accepted by this harness release.",
            "mode",
        )
    if not isinstance(request.get("prompt"), str):
        fail("invalid_request", "request.prompt must be a string.", "prompt")
    if not _is_nonempty_string(request.get("task_id")):
        fail("invalid_request", "request.task_id must be a nonempty string.", "task_id")

    instruction_ref = request.get("instruction_ref")
    if instruction_ref is not None:
        if not isinstance(instruction_ref, dict):
            fail(
                "invalid_request",
                "request.instruction_ref must be an object or null.",
                "instruction_ref",
            )
        for field in ("record_id", "instruction_id"):
            if not _is_nonempty_string(instruction_ref.get(field)):
                fail(
                    "invalid_request",
                    f"request.instruction_ref.{field} must be a nonempty string.",
                    f"instruction_ref.{field}",
                )
        for field in ("revision", "instruction_revision"):
            value = instruction_ref.get(field)
            if not _is_int(value) or value < 1:
                fail(
                    "invalid_request",
                    f"request.instruction_ref.{field} must be an integer >= 1.",
                    f"instruction_ref.{field}",
                )

    return {
        "schema_version": request["schema_version"],
        "run_id": run_id,
        "mode": mode,
        "prompt": request["prompt"],
        "task_id": request["task_id"],
        "instruction_ref": (
            dict(instruction_ref) if isinstance(instruction_ref, dict) else None
        ),
    }


def validate_context(
    bundle: Any, annotations: Any
) -> tuple[dict[str, Any] | None, list[dict[str, Any]] | None]:
    """Validate optional context containers without mutating them."""

    if bundle is not None and not isinstance(bundle, dict):
        raise ValueError(
            {
                "code": "invalid_bundle",
                "message": "bundle must be an object or null.",
                "details": {"field_path": "bundle"},
            }
        )
    if annotations is not None and not isinstance(annotations, list):
        raise ValueError(
            {
                "code": "invalid_annotations",
                "message": "annotations must be a list or null.",
                "details": {"field_path": "annotations"},
            }
        )
    if (
        isinstance(bundle, dict)
        and "schema_version" in bundle
        and bundle.get("schema_version") != PARALLEL_SCHEMA_VERSION
    ):
        raise ValueError(
            {
                "code": "unsupported_version",
                "message": f"bundle.schema_version must be {PARALLEL_SCHEMA_VERSION!r}.",
                "details": {"field_path": "bundle.schema_version"},
            }
        )
    return bundle, annotations
