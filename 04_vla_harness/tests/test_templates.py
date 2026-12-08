"""Instruction binding, deterministic templates, and blocked-plan tests."""

from __future__ import annotations

import copy
import json
import unittest

from tests.support import (
    approved_annotations,
    assert_json_finite,
    fixture_bundle,
    harness_request,
    valid_profile,
)
from vla_harness.service import run_harness
from vla_harness.validation import validate_task_plan

EXPECTED_SKILLS = [
    ("s1", "approach", []),
    ("s2", "grasp", ["s1"]),
    ("s3", "lift", ["s2"]),
    ("s4", "transport", ["s3"]),
    ("s5", "place_release", ["s4"]),
    ("s6", "retreat", ["s5"]),
]


class ApprovedBindingTests(unittest.TestCase):
    def test_fixture_approved_binding_produces_stable_symbolic_plan(self) -> None:
        request = harness_request()
        bundle = fixture_bundle()
        annotations = approved_annotations()

        result = run_harness(request, bundle=bundle, annotations=annotations)

        self.assertEqual(
            set(result),
            {
                "schema_version",
                "run_id",
                "episode_key",
                "mode",
                "instruction_ref",
                "plan",
                "action_validation",
                "mock_action",
                "execution_allowed",
                "blockers",
            },
        )
        self.assertEqual(result["schema_version"], "rebot.parallel/1")
        self.assertEqual(result["run_id"], "harness-fixture-1")
        self.assertEqual(result["episode_key"], "ep-fixture-000")
        self.assertEqual(result["mode"], "mock")
        self.assertIs(result["execution_allowed"], False)
        self.assertEqual(result["instruction_ref"], request["instruction_ref"])

        plan = result["plan"]
        self.assertEqual(plan["schema_version"], "rebot.task-plan/0.1")
        self.assertEqual(plan["request_id"], request["run_id"])
        self.assertEqual(plan["plan_id"], "harness-fixture-1-plan")
        self.assertEqual(plan["plan_revision"], 1)
        self.assertEqual(plan["task_id"], "task-vial-to-rack")
        self.assertEqual(plan["original_prompt"], request["prompt"])
        self.assertEqual(
            plan["producer_ref"],
            {"kind": "deterministic_template", "revision": "template-v1"},
        )
        self.assertEqual(plan["status"], "needs_grounding")
        self.assertEqual(
            plan["instruction_ref"],
            {"instruction_id": "instruction-vial-1", "instruction_revision": 1},
        )
        self.assertEqual(
            [(step["step_id"], step["skill"], step["depends_on"]) for step in plan["steps"]],
            EXPECTED_SKILLS,
        )
        self.assertEqual(
            [(obj["object_id"], obj["description"]) for obj in plan["objects"]],
            [("vial", "vial"), ("rack", "rack")],
        )
        self.assertTrue(plan["blockers"])
        self.assertIn(
            "grounding_unavailable",
            {blocker["code"] for blocker in plan["blockers"]},
        )

        self.assertEqual(result["action_validation"]["state"], "skipped")
        self.assertIsNone(result["mock_action"])
        self.assert_json_finite(result)
        self.assertTrue(validate_task_plan(plan)["valid"])

    def test_identical_input_config_is_deterministic(self) -> None:
        request = harness_request(fixture_action_profile=valid_profile())
        first = run_harness(request, fixture_bundle(), approved_annotations())
        second = run_harness(request, fixture_bundle(), approved_annotations())
        self.assertEqual(first, second)

    def test_service_does_not_mutate_inputs(self) -> None:
        request = harness_request(fixture_action_profile=valid_profile())
        bundle = fixture_bundle()
        annotations = approved_annotations()
        request_before = copy.deepcopy(request)
        bundle_before = copy.deepcopy(bundle)
        annotations_before = copy.deepcopy(annotations)

        run_harness(request, bundle=bundle, annotations=annotations)

        self.assertEqual(request, request_before)
        self.assertEqual(bundle, bundle_before)
        self.assertEqual(annotations, annotations_before)

    def test_standalone_planning_has_no_approval_claim(self) -> None:
        request = harness_request(instruction_ref=None)
        result = run_harness(request)

        self.assertIsNone(result["instruction_ref"])
        self.assertIsNone(result["episode_key"])
        self.assertIsNone(result["plan"]["instruction_ref"])
        self.assertEqual(result["plan"]["status"], "needs_grounding")
        self.assertIs(result["execution_allowed"], False)
        serialized = json.dumps(result, allow_nan=False).lower()
        self.assertNotIn("approved", serialized)
        self.assertNotIn("approval", serialized)

    def test_valid_binding_does_not_make_unknown_prompt_supported(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["text"] = "Wave at the camera."
        request = harness_request(prompt="Wave at the camera.")

        result = run_harness(request, fixture_bundle(), annotations)

        self.assertEqual(result["plan"]["status"], "unsupported")
        self.assertEqual(result["plan"]["steps"], [])
        self.assertEqual(result["plan"]["instruction_ref"]["instruction_id"], "instruction-vial-1")
        self.assertIs(result["execution_allowed"], False)

    def test_json_finite(self) -> None:
        self.assert_json_finite(
            run_harness(harness_request(), fixture_bundle(), approved_annotations())
        )

    def assert_json_finite(self, value: object) -> None:
        assert_json_finite(self, value)


class TemplatePromptTests(unittest.TestCase):
    def test_vial_template_ignores_case_and_one_final_period(self) -> None:
        prompt = "  PICK UP THE VIAL AND PLACE IT IN THE RACK.  "
        request = harness_request(instruction_ref=None, prompt=prompt)
        result = run_harness(request)

        self.assertEqual(result["plan"]["status"], "needs_grounding")
        self.assertEqual(result["plan"]["original_prompt"], prompt)
        self.assertEqual(len(result["plan"]["steps"]), 6)
        self.assertEqual(result["plan"]["task_id"], "task-vial-to-rack")

    def test_cube_template_produces_task_specific_symbols(self) -> None:
        request = harness_request(
            instruction_ref=None,
            task_id="task-red-cube-to-bowl",
            prompt=" put the red cube in the bowl. ",
        )
        result = run_harness(request)
        plan = result["plan"]

        self.assertEqual(plan["status"], "needs_grounding")
        self.assertEqual(plan["task_id"], "task-red-cube-to-bowl")
        self.assertEqual(
            [(obj["object_id"], obj["description"]) for obj in plan["objects"]],
            [("cube_red", "red cube"), ("bowl_target", "bowl")],
        )
        self.assertEqual(
            [(step["step_id"], step["skill"]) for step in plan["steps"]],
            [(step_id, skill) for step_id, skill, _ in EXPECTED_SKILLS],
        )
        self.assertEqual(
            plan["steps"][3]["arguments"],
            {"object_ref": "cube_red", "target_ref": "bowl_target"},
        )
        self.assertTrue(validate_task_plan(plan)["valid"])

    def test_ambiguous_prompt_requires_clarification(self) -> None:
        request = harness_request(
            instruction_ref=None,
            prompt="  PUT IT THERE.  ",
            task_id="task-ambiguous",
        )
        result = run_harness(request)
        plan = result["plan"]

        self.assertEqual(plan["status"], "needs_clarification")
        self.assertTrue(plan["clarification_questions"])
        self.assertEqual(plan["steps"], [])
        self.assertIn(
            "ambiguous_prompt", {blocker["code"] for blocker in plan["blockers"]}
        )
        self.assertIs(result["execution_allowed"], False)
        self.assertEqual(result["action_validation"]["state"], "skipped")
        self.assertIsNone(result["mock_action"])
        self.assertTrue(validate_task_plan(plan)["valid"])

    def test_unknown_prompt_is_unsupported(self) -> None:
        request = harness_request(
            instruction_ref=None,
            prompt="Wave at the camera.",
            task_id="task-unknown",
        )
        result = run_harness(request)
        plan = result["plan"]

        self.assertEqual(plan["status"], "unsupported")
        self.assertEqual(plan["steps"], [])
        self.assertIn(
            "unsupported_prompt", {blocker["code"] for blocker in plan["blockers"]}
        )
        self.assertIs(result["execution_allowed"], False)
        self.assertTrue(validate_task_plan(plan)["valid"])

    def test_multiple_final_periods_are_not_collapsed(self) -> None:
        request = harness_request(
            instruction_ref=None,
            prompt="Pick up the vial and place it in the rack..",
            task_id="task-unknown",
        )
        self.assertEqual(run_harness(request)["plan"]["status"], "unsupported")


class InstructionBindingRejectionTests(unittest.TestCase):
    def assert_rejected(
        self,
        expected_code: str,
        *,
        request: dict | None = None,
        bundle: dict | None | object = ...,
        annotations: list[dict] | None | object = ...,
    ) -> dict:
        if bundle is ...:
            bundle = fixture_bundle()
        if annotations is ...:
            annotations = approved_annotations()
        request = request if request is not None else harness_request()

        result = run_harness(request, bundle=bundle, annotations=annotations)

        self.assertEqual(result["plan"]["status"], "rejected")
        self.assertIn(
            expected_code,
            {blocker["code"] for blocker in result["blockers"]},
        )
        self.assertIs(result["execution_allowed"], False)
        self.assertEqual(result["action_validation"]["state"], "skipped")
        self.assertIsNone(result["mock_action"])
        assert_json_finite(self, result)
        self.assertEqual(result["instruction_ref"], request["instruction_ref"])
        return result

    def test_stale_older_revision_rejected(self) -> None:
        annotations = approved_annotations()
        later = copy.deepcopy(annotations[0])
        later["revision"] = 3
        later["payload"]["text"] = "Pick up the vial."
        later["payload"]["review_state"] = "unreviewed"
        later["payload"]["reviewer"] = None
        annotations.append(later)

        result = self.assert_rejected(
            "instruction_revision_stale", annotations=annotations
        )
        self.assertEqual(result["plan"]["status"], "rejected")

    def test_unreviewed_reference_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["review_state"] = "unreviewed"
        annotations[0]["payload"]["reviewer"] = None
        self.assert_rejected("instruction_not_approved", annotations=annotations)

    def test_rejected_reference_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["review_state"] = "rejected"
        self.assert_rejected("instruction_not_approved", annotations=annotations)

    def test_reviewer_missing_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["reviewer"] = ""
        self.assert_rejected("instruction_reviewer_missing", annotations=annotations)

    def test_narration_cannot_masquerade_as_instruction(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["annotation_kind"] = "narration"
        self.assert_rejected("not_instruction_annotation", annotations=annotations)

    def test_non_annotation_record_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["kind"] = "finding_review"
        self.assert_rejected("record_kind_mismatch", annotations=annotations)

    def test_wrong_task_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["task_id"] = "task-other"
        self.assert_rejected("instruction_task_mismatch", annotations=annotations)

    def test_edited_prompt_text_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["text"] = "Pick up the vial and place it in the rack"
        self.assert_rejected("instruction_prompt_mismatch", annotations=annotations)

    def test_semantic_instruction_mismatch_rejected(self) -> None:
        request = harness_request()
        request["instruction_ref"]["instruction_revision"] = 2
        self.assert_rejected("instruction_semantic_mismatch", request=request)

    def test_episode_mismatch_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["episode_key"] = "ep-other"
        self.assert_rejected("instruction_episode_mismatch", annotations=annotations)

    def test_bundle_task_mismatch_rejected(self) -> None:
        bundle = fixture_bundle()
        bundle["task"]["task_id"] = "task-other"
        self.assert_rejected("episode_task_mismatch", bundle=bundle)

    def test_missing_annotations_context_rejected(self) -> None:
        self.assert_rejected("annotations_unavailable", annotations=None)

    def test_missing_episode_context_rejected(self) -> None:
        self.assert_rejected("episode_context_missing", bundle=None)

    def test_unknown_record_rejected(self) -> None:
        request = harness_request()
        request["instruction_ref"]["record_id"] = "ann-missing"
        self.assert_rejected("instruction_not_found", request=request)

    def test_unavailable_exact_revision_rejected(self) -> None:
        request = harness_request()
        request["instruction_ref"]["revision"] = 3
        self.assert_rejected("instruction_not_found", request=request)

    def test_unsupported_record_version_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["schema_version"] = "rebot.parallel/2"
        self.assert_rejected("unsupported_record_version", annotations=annotations)

    def test_missing_record_schema_is_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0].pop("schema_version")
        self.assert_rejected("unsupported_record_version", annotations=annotations)

    def test_boolean_record_revision_is_rejected(self) -> None:
        annotations = approved_annotations()
        annotations[0]["revision"] = True
        self.assert_rejected("invalid_instruction_record", annotations=annotations)

    def test_missing_bundle_task_context_is_rejected(self) -> None:
        bundle = fixture_bundle()
        bundle.pop("task")
        self.assert_rejected("episode_context_missing", bundle=bundle)

    def test_null_publisher_task_id_still_binds_the_project_task(self) -> None:
        bundle = fixture_bundle()
        bundle["task"]["task_id"] = None
        result = run_harness(
            harness_request(), bundle=bundle, annotations=approved_annotations()
        )
        self.assertEqual(result["plan"]["status"], "needs_grounding")
        self.assertEqual(
            [blocker["code"] for blocker in result["blockers"]],
            ["grounding_unavailable"],
        )
        self.assertFalse(result["execution_allowed"])
        self.assertEqual(
            result["instruction_ref"]["record_id"], "ann-instruction-1"
        )

    def test_rejected_binding_keeps_template_steps_but_no_execution(self) -> None:
        annotations = approved_annotations()
        annotations[0]["payload"]["review_state"] = "unreviewed"
        result = self.assert_rejected("instruction_not_approved", annotations=annotations)
        self.assertEqual(len(result["plan"]["steps"]), 6)
        self.assertEqual(
            result["plan"]["completion_conditions"],
            ["object_in_target", "gripper_released"],
        )
        self.assertTrue(validate_task_plan(result["plan"])["valid"])


if __name__ == "__main__":
    unittest.main()
