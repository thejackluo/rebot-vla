"""Deterministic task-plan templates for the first mock-only harness release.

The adapter recognizes a small, explicitly declared set of prompts.  It is not a
language model, parser, or general natural-language implementation.  Every plan
it builds is symbolic: objects are ungrounded text references and no step
contains coordinates, joint targets, or controller readiness.
"""

from __future__ import annotations

import copy
from typing import Any

SCHEMA_VERSION = "rebot.parallel/1"
PLAN_SCHEMA_VERSION = "rebot.task-plan/0.1"

PRODUCER_REF = {"kind": "deterministic_template", "revision": "template-v1"}

PLAN_STATUSES = (
    "needs_clarification",
    "needs_grounding",
    "ready_for_grounding",
    "unsupported",
    "rejected",
)

SKILLS = (
    "approach",
    "grasp",
    "lift",
    "transport",
    "place_release",
    "retreat",
)

# Arguments every step using a skill must supply with a nonempty value.
SKILL_ARGUMENTS = {
    "approach": ("object_ref",),
    "grasp": ("object_ref",),
    "lift": ("object_ref",),
    "transport": ("object_ref", "target_ref"),
    "place_release": ("object_ref", "target_ref"),
    "retreat": ("from_ref",),
}

# A symbolic task-plan stage must never smuggle metric/kinematic coordinates
# into a language decomposition.
COORDINATE_ARGUMENT_KEYS = frozenset(
    {
        "position",
        "positions",
        "pose",
        "poses",
        "coordinates",
        "coords",
        "xyz",
        "target_position",
        "target_pose",
        "joint_target",
        "joint_targets",
        "joint_positions",
        "waypoints",
    }
)

# only the exact normalized sentence is ambiguous
AMBIGUOUS_PROMPTS = frozenset({"put it there"})

_VIAL_STEPS = [
    {
        "step_id": "s1",
        "skill": "approach",
        "depends_on": [],
        "arguments": {"object_ref": "vial"},
        "preconditions": ["object_grounded"],
        "completion_conditions": ["approach_reached"],
    },
    {
        "step_id": "s2",
        "skill": "grasp",
        "depends_on": ["s1"],
        "arguments": {"object_ref": "vial"},
        "preconditions": ["approach_reached"],
        "completion_conditions": ["object_held"],
    },
    {
        "step_id": "s3",
        "skill": "lift",
        "depends_on": ["s2"],
        "arguments": {"object_ref": "vial"},
        "preconditions": ["object_held"],
        "completion_conditions": ["clearance_reached"],
    },
    {
        "step_id": "s4",
        "skill": "transport",
        "depends_on": ["s3"],
        "arguments": {"object_ref": "vial", "target_ref": "rack"},
        "preconditions": ["object_held", "target_grounded"],
        "completion_conditions": ["placement_region_reached"],
    },
    {
        "step_id": "s5",
        "skill": "place_release",
        "depends_on": ["s4"],
        "arguments": {"object_ref": "vial", "target_ref": "rack"},
        "preconditions": ["placement_region_reached"],
        "completion_conditions": ["object_in_target", "gripper_released"],
    },
    {
        "step_id": "s6",
        "skill": "retreat",
        "depends_on": ["s5"],
        "arguments": {"from_ref": "rack"},
        "preconditions": ["gripper_released"],
        "completion_conditions": ["retreat_reached"],
    },
]

_CUBE_STEPS = [
    {
        "step_id": "s1",
        "skill": "approach",
        "depends_on": [],
        "arguments": {"object_ref": "cube_red"},
        "preconditions": ["object_grounded"],
        "completion_conditions": ["approach_reached"],
    },
    {
        "step_id": "s2",
        "skill": "grasp",
        "depends_on": ["s1"],
        "arguments": {"object_ref": "cube_red"},
        "preconditions": ["approach_reached"],
        "completion_conditions": ["object_held"],
    },
    {
        "step_id": "s3",
        "skill": "lift",
        "depends_on": ["s2"],
        "arguments": {"object_ref": "cube_red"},
        "preconditions": ["object_held"],
        "completion_conditions": ["clearance_reached"],
    },
    {
        "step_id": "s4",
        "skill": "transport",
        "depends_on": ["s3"],
        "arguments": {"object_ref": "cube_red", "target_ref": "bowl_target"},
        "preconditions": ["object_held", "target_grounded"],
        "completion_conditions": ["placement_region_reached"],
    },
    {
        "step_id": "s5",
        "skill": "place_release",
        "depends_on": ["s4"],
        "arguments": {"object_ref": "cube_red", "target_ref": "bowl_target"},
        "preconditions": ["placement_region_reached"],
        "completion_conditions": ["object_in_target", "gripper_released"],
    },
    {
        "step_id": "s6",
        "skill": "retreat",
        "depends_on": ["s5"],
        "arguments": {"from_ref": "bowl_target"},
        "preconditions": ["gripper_released"],
        "completion_conditions": ["retreat_reached"],
    },
]

TEMPLATE_SPECS = {
    "pick up the vial and place it in the rack": {
        "objects": [
            {"object_id": "vial", "description": "vial"},
            {"object_id": "rack", "description": "rack"},
        ],
        "steps": _VIAL_STEPS,
    },
    "put the red cube in the bowl": {
        "objects": [
            {"object_id": "cube_red", "description": "red cube"},
            {"object_id": "bowl_target", "description": "bowl"},
        ],
        "steps": _CUBE_STEPS,
    },
}


def normalize_prompt(prompt: str) -> str:
    """Normalize a prompt for declared-template lookup.

    The original prompt is never replaced by this value in output evidence.
    Only outer whitespace and one final period are removed before a
    case-insensitive exact comparison.
    """

    normalized = prompt.strip()
    if normalized.endswith("."):
        normalized = normalized[:-1]
    return normalized.lower()


def template_key_for_prompt(prompt: str) -> str | None:
    """Return the declared template key, or None for an unknown prompt."""

    normalized = normalize_prompt(prompt)
    return normalized if normalized in TEMPLATE_SPECS else None


def is_ambiguous_prompt(prompt: str) -> bool:
    return normalize_prompt(prompt) in AMBIGUOUS_PROMPTS


def build_plan(
    *,
    request: dict[str, Any],
    status: str,
    template_key: str | None,
    instruction_ref: dict[str, Any] | None,
    blockers: list[dict[str, str]],
    clarification_questions: list[str] | None = None,
) -> dict[str, Any]:
    """Build a ``rebot.task-plan/0.1`` record without mutating inputs.

    ``template_key`` selects the symbolic objects/steps.  It is None for
    ambiguous, unsupported, and binding-rejected non-template prompts.
    """

    spec = TEMPLATE_SPECS.get(template_key or "")
    objects = copy.deepcopy(spec["objects"]) if spec else []
    steps = copy.deepcopy(spec["steps"]) if spec else []

    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "request_id": request["run_id"],
        "task_id": request["task_id"],
        "plan_id": f"{request['run_id']}-plan",
        "plan_revision": 1,
        "original_prompt": request["prompt"],
        "instruction_ref": copy.deepcopy(instruction_ref),
        "producer_ref": copy.deepcopy(PRODUCER_REF),
        "status": status,
        "clarification_questions": list(clarification_questions or []),
        "objects": objects,
        "steps": steps,
        "constraints": [],
        "completion_conditions": (
            ["object_in_target", "gripper_released"] if spec else []
        ),
        "blockers": copy.deepcopy(blockers),
    }
