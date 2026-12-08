"""Plan-structure and request-envelope validation tests."""

from __future__ import annotations

import copy
import unittest

from tests.support import approved_annotations, fixture_bundle, harness_request
from vla_harness.service import run_harness
from vla_harness.validation import validate_task_plan


def fixture_plan() -> dict:
    result = run_harness(harness_request(), fixture_bundle(), approved_annotations())
    return copy.deepcopy(result["plan"])


class TaskPlanValidationTests(unittest.TestCase):
    def assert_invalid(self, plan: dict, code: str) -> None:
        verdict = validate_task_plan(plan)
        self.assertFalse(verdict["valid"], verdict)
        self.assertIn(code, {error["code"] for error in verdict["errors"]}, verdict)

    def test_generated_plan_is_valid(self) -> None:
        verdict = validate_task_plan(fixture_plan())
        self.assertTrue(verdict["valid"], verdict)
        self.assertEqual(verdict["errors"], [])
        self.assertEqual(verdict["status"], "needs_grounding")

    def test_validation_does_not_mutate_plan(self) -> None:
        plan = fixture_plan()
        before = copy.deepcopy(plan)
        validate_task_plan(plan)
        self.assertEqual(plan, before)

    def test_duplicate_step_ids_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"].append(copy.deepcopy(plan["steps"][0]))
        self.assert_invalid(plan, "duplicate_step_id")

    def test_dangling_dependency_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"][2]["depends_on"] = ["s99"]
        self.assert_invalid(plan, "dangling_dependency")

    def test_cyclic_dependencies_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"][0]["depends_on"] = ["s2"]
        self.assert_invalid(plan, "cyclic_dependencies")

    def test_self_dependency_rejected_as_cycle(self) -> None:
        plan = fixture_plan()
        plan["steps"][0]["depends_on"] = ["s1"]
        self.assert_invalid(plan, "cyclic_dependencies")

    def test_unknown_skill_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"][1]["skill"] = "teleport"
        self.assert_invalid(plan, "unknown_skill")

    def test_missing_skill_argument_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"][0]["arguments"] = {}
        self.assert_invalid(plan, "missing_step_argument")

    def test_transport_requires_target_reference(self) -> None:
        plan = fixture_plan()
        del plan["steps"][3]["arguments"]["target_ref"]
        self.assert_invalid(plan, "missing_step_argument")

    def test_absent_grounding_blocker_rejected(self) -> None:
        plan = fixture_plan()
        plan["blockers"] = []
        self.assert_invalid(plan, "grounding_blocker_missing")

    def test_needs_grounding_requires_steps(self) -> None:
        plan = fixture_plan()
        plan["steps"] = []
        self.assert_invalid(plan, "empty_plan_steps")

    def test_guessed_coordinates_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"][0]["arguments"]["position"] = [0.0, 0.0, 0.0]
        self.assert_invalid(plan, "guessed_coordinates")

    def test_joint_target_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"][1]["arguments"]["joint_targets"] = [0.0]
        self.assert_invalid(plan, "guessed_coordinates")

    def test_dangling_symbolic_object_rejected(self) -> None:
        plan = fixture_plan()
        plan["steps"][0]["arguments"]["object_ref"] = "ghost"
        self.assert_invalid(plan, "dangling_object_reference")

    def test_duplicate_object_id_rejected(self) -> None:
        plan = fixture_plan()
        plan["objects"].append(copy.deepcopy(plan["objects"][0]))
        self.assert_invalid(plan, "duplicate_object_id")

    def test_missing_required_field_rejected(self) -> None:
        plan = fixture_plan()
        del plan["producer_ref"]
        self.assert_invalid(plan, "missing_plan_field")

    def test_unknown_status_rejected(self) -> None:
        plan = fixture_plan()
        plan["status"] = "executing"
        self.assert_invalid(plan, "unsupported_plan_status")

    def test_missing_clarification_questions_rejected(self) -> None:
        result = run_harness(
            harness_request(
                instruction_ref=None,
                prompt="put it there",
                task_id="task-ambiguous",
            )
        )
        plan = copy.deepcopy(result["plan"])
        plan["clarification_questions"] = []
        self.assert_invalid(plan, "clarification_questions_missing")

    def test_non_object_plan_rejected(self) -> None:
        verdict = validate_task_plan("not a plan")
        self.assertFalse(verdict["valid"])
        self.assertEqual(verdict["errors"][0]["code"], "plan_not_object")


class RequestEnvelopeTests(unittest.TestCase):
    def assert_domain_error(self, code: str, request: object, **context: object) -> None:
        with self.assertRaises(ValueError) as caught:
            run_harness(request, **context)
        payload = caught.exception.args[0]
        self.assertIsInstance(payload, dict)
        self.assertEqual(payload["code"], code)
        self.assertIn("message", payload)
        self.assertIn("details", payload)

    def test_non_object_request_rejected(self) -> None:
        self.assert_domain_error("invalid_request", None)

    def test_unsupported_request_schema_rejected(self) -> None:
        request = harness_request(schema_version="rebot.parallel/2")
        self.assert_domain_error("unsupported_version", request)

    def test_non_mock_mode_rejected(self) -> None:
        request = harness_request(mode="offline_model")
        self.assert_domain_error("unsupported_mode", request)

    def test_missing_run_id_rejected(self) -> None:
        request = harness_request(run_id="")
        self.assert_domain_error("invalid_request", request)

    def test_bad_instruction_ref_shape_rejected(self) -> None:
        request = harness_request()
        request["instruction_ref"] = {"record_id": "ann-instruction-1"}
        self.assert_domain_error("invalid_request", request)

    def test_boolean_revision_rejected(self) -> None:
        request = harness_request()
        request["instruction_ref"]["revision"] = True
        self.assert_domain_error("invalid_request", request)

    def test_non_object_bundle_rejected(self) -> None:
        self.assert_domain_error(
            "invalid_bundle",
            harness_request(instruction_ref=None),
            bundle=[],
        )

    def test_non_list_annotations_rejected(self) -> None:
        self.assert_domain_error(
            "invalid_annotations",
            harness_request(instruction_ref=None),
            bundle=fixture_bundle(),
            annotations={},
        )

    def test_unsupported_bundle_schema_rejected(self) -> None:
        bundle = fixture_bundle()
        bundle["schema_version"] = "rebot.parallel/2"
        self.assert_domain_error(
            "unsupported_version",
            harness_request(instruction_ref=None),
            bundle=bundle,
        )


if __name__ == "__main__":
    unittest.main()
