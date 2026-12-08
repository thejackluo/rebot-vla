"""Pure mock-only harness service.

Public boundary::

    run_harness(request, bundle=None, annotations=None) -> dict

The function resolves an optional approved instruction binding, builds a
deterministic symbolic task plan, validates an optional explicit fixture action
profile, and returns a JSON-compatible evidence record.  It never loads a
model, creates a robot connection, executes motion, writes files, or invents
coordinates/actions.  All output is mode ``mock`` with
``execution_allowed=False``.
"""

from __future__ import annotations

import copy
from typing import Any

from . import mock_policy, task_plans
from .validation import (
    PARALLEL_SCHEMA_VERSION,
    validate_context,
    validate_request_envelope,
    validate_task_plan,
)

GROUNDING_BLOCKER = {
    "code": "grounding_unavailable",
    "message": (
        "No verified object poses, scene frame, calibration, or controller "
        "mapping were supplied; symbolic steps cannot become coordinates."
    ),
}

AMBIGUOUS_BLOCKER = {
    "code": "ambiguous_prompt",
    "message": (
        "The prompt contains ambiguous object or destination references; "
        "clarification is required before any plan step can be produced."
    ),
}

UNSUPPORTED_BLOCKER = {
    "code": "unsupported_prompt",
    "message": (
        "The prompt does not match a declared deterministic template; no plan "
        "or motion is inferred."
    ),
}

CLARIFICATION_QUESTIONS = [
    "Which object should be moved?",
    "What is the destination for that object?",
]


def _is_nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _blocker(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _resolve_instruction_binding(
    *,
    instruction_ref: dict[str, Any],
    request: dict[str, Any],
    bundle: dict[str, Any] | None,
    annotations: list[dict[str, Any]] | None,
) -> dict[str, str] | None:
    """Return a blocker when the approved instruction binding is invalid.

    Binding is strict: exact record ID/revision, annotation kind, approved
    review state with a reviewer, exact prompt text, semantic instruction
    ID/revision, task, and episode context.  A newer revision of the same
    record makes the old reference stale even if the old revision is approved.
    """

    if annotations is None:
        return _blocker(
            "annotations_unavailable",
            "instruction_ref requires annotations context to verify the approved record.",
        )
    if bundle is None:
        return _blocker(
            "episode_context_missing",
            "instruction_ref requires episode context to verify task/episode binding.",
        )

    matching = [
        record
        for record in annotations
        if isinstance(record, dict) and record.get("record_id") == instruction_ref["record_id"]
    ]
    if not matching:
        return _blocker(
            "instruction_not_found",
            "No annotation record matches instruction_ref.record_id.",
        )
    if any(not _is_int(record.get("revision")) or record["revision"] < 1 for record in matching):
        return _blocker(
            "invalid_instruction_record",
            "Matching annotation records must have positive integer revisions.",
        )

    later_revisions = [
        record.get("revision")
        for record in matching
        if _is_int(record.get("revision"))
        and record.get("revision") > instruction_ref["revision"]
    ]
    if later_revisions:
        return _blocker(
            "instruction_revision_stale",
            (
                "instruction_ref points to an older revision than is available; "
                "a stale reference cannot masquerade as the current approval."
            ),
        )

    exact = [
        record for record in matching if record.get("revision") == instruction_ref["revision"]
    ]
    if not exact:
        return _blocker(
            "instruction_not_found",
            "No annotation record exists at the exact requested revision.",
        )
    if len(exact) > 1:
        return _blocker(
            "instruction_record_ambiguous",
            "Multiple annotation records share the requested record_id and revision.",
        )

    record = exact[0]
    record_schema = record.get("schema_version")
    if record_schema != PARALLEL_SCHEMA_VERSION:
        return _blocker(
            "unsupported_record_version",
            "The referenced annotation record must use schema_version 'rebot.parallel/1'.",
        )
    if record.get("kind") != "annotation":
        return _blocker(
            "record_kind_mismatch",
            "The referenced record kind is not 'annotation'.",
        )

    payload = record.get("payload")
    if not isinstance(payload, dict):
        return _blocker(
            "invalid_instruction_record",
            "The referenced annotation record has no payload object.",
        )
    if payload.get("annotation_kind") != "instruction":
        return _blocker(
            "not_instruction_annotation",
            "The referenced annotation is not an instruction annotation.",
        )

    review_state = payload.get("review_state")
    if review_state != "approved":
        state_label = review_state if isinstance(review_state, str) else "invalid"
        return _blocker(
            "instruction_not_approved",
            f"The referenced instruction annotation is not approved (state={state_label}).",
        )
    if not _is_nonempty_string(payload.get("reviewer")):
        return _blocker(
            "instruction_reviewer_missing",
            "An approved instruction annotation must name a reviewer.",
        )
    if payload.get("text") != request["prompt"]:
        return _blocker(
            "instruction_prompt_mismatch",
            "The request prompt is not exactly the text of the approved instruction revision.",
        )
    if payload.get("task_id") != request["task_id"]:
        return _blocker(
            "instruction_task_mismatch",
            "The approved instruction belongs to a different task_id.",
        )
    if (
        payload.get("instruction_id") != instruction_ref["instruction_id"]
        or payload.get("instruction_revision") != instruction_ref["instruction_revision"]
    ):
        return _blocker(
            "instruction_semantic_mismatch",
            (
                "instruction_ref semantic instruction ID/revision does not match "
                "the approved annotation payload."
            ),
        )

    bundle_episode = bundle.get("episode_key")
    if not _is_nonempty_string(bundle_episode):
        return _blocker(
            "episode_context_missing",
            "The supplied bundle does not declare a usable episode_key.",
        )
    if record.get("episode_key") != bundle_episode:
        return _blocker(
            "instruction_episode_mismatch",
            "The approved instruction belongs to a different episode_key.",
        )

    bundle_task = bundle.get("task")
    if not isinstance(bundle_task, dict):
        return _blocker(
            "episode_context_missing",
            "The supplied bundle must declare task context to verify the instruction.",
        )
    bundle_task_id = bundle_task.get("task_id")
    if bundle_task_id is not None and bundle_task_id != request["task_id"]:
        return _blocker(
            "episode_task_mismatch",
            "The supplied bundle task_id does not match the request task_id.",
        )
    # Publisher data may expose task text and a native index without a semantic
    # task_id (for example native LeRobot tables). The request and the approved
    # annotation still carry the project-assigned identity, and episode/source
    # binding above is exact, so a null publisher task_id is not a blocker.

    return None


def run_harness(
    request: dict[str, Any],
    bundle: dict[str, Any] | None = None,
    annotations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the deterministic mock harness boundary.

    Parameters
    ----------
    request:
        ``rebot.parallel/1`` harness request.  Only ``mode="mock"`` is accepted.
    bundle:
        Optional EpisodeBundle dictionary supplying episode/task context.
    annotations:
        Optional latest WorkspaceRecord dictionaries supplying approved
        instruction records for ``instruction_ref``.
    """

    req = validate_request_envelope(request)
    bundle, annotations = validate_context(bundle, annotations)

    instruction_ref = req["instruction_ref"]
    semantic_instruction_ref = (
        {
            "instruction_id": instruction_ref["instruction_id"],
            "instruction_revision": instruction_ref["instruction_revision"],
        }
        if instruction_ref is not None
        else None
    )

    template_key = task_plans.template_key_for_prompt(req["prompt"])
    binding_blocker = None
    if instruction_ref is not None:
        binding_blocker = _resolve_instruction_binding(
            instruction_ref=instruction_ref,
            request=req,
            bundle=bundle,
            annotations=annotations,
        )

    clarification_questions: list[str] = []
    if binding_blocker is not None:
        status = "rejected"
        blockers = [binding_blocker]
        if template_key is not None:
            blockers.append(copy.deepcopy(GROUNDING_BLOCKER))
    elif template_key is not None:
        status = "needs_grounding"
        blockers = [copy.deepcopy(GROUNDING_BLOCKER)]
    elif task_plans.is_ambiguous_prompt(req["prompt"]):
        status = "needs_clarification"
        blockers = [copy.deepcopy(AMBIGUOUS_BLOCKER)]
        clarification_questions = list(CLARIFICATION_QUESTIONS)
    else:
        status = "unsupported"
        blockers = [copy.deepcopy(UNSUPPORTED_BLOCKER)]

    plan = task_plans.build_plan(
        request=req,
        status=status,
        template_key=template_key,
        instruction_ref=semantic_instruction_ref,
        blockers=blockers,
        clarification_questions=clarification_questions,
    )

    plan_check = validate_task_plan(plan)
    if not plan_check["valid"]:
        raise ValueError(
            {
                "code": "internal_plan_invalid",
                "message": "The deterministic template produced an invalid task plan.",
                "details": {"errors": plan_check["errors"]},
            }
        )

    profile = request.get("fixture_action_profile")
    if profile is None:
        action_validation = mock_policy.skipped_action_validation()
        mock_action = None
    else:
        action_validation = mock_policy.validate_mock_action(profile)
        mock_action = (
            mock_policy.accepted_mock_action(profile)
            if action_validation["state"] == "valid"
            else None
        )

    episode_key = None
    if isinstance(bundle, dict):
        candidate = bundle.get("episode_key")
        if _is_nonempty_string(candidate):
            episode_key = candidate

    return {
        "schema_version": PARALLEL_SCHEMA_VERSION,
        "run_id": req["run_id"],
        "episode_key": episode_key,
        "mode": "mock",
        "instruction_ref": copy.deepcopy(instruction_ref),
        "plan": plan,
        "action_validation": action_validation,
        "mock_action": mock_action,
        "execution_allowed": False,
        "blockers": copy.deepcopy(plan["blockers"]),
    }
