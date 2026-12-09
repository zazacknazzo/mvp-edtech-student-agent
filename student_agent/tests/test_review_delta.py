"""Public regressions requested in PR #3 comment 7535210643; no live model."""
import json
from pathlib import Path
import unittest

from student_agent.contracts import TurnIntent
from student_agent.runtime import Runtime, Thread
from student_agent.tools import ToolExecutor
from student_agent.tests.test_agent import CONTEXT, ScriptedModel, answer, fc
from student_agent.tests.test_grounding_gate import MutableGateway, RecordingExecutor

TWO_PERIODS = Path(__file__).parents[1] / "fixtures/journey-two-subdivisions.json"


def intent(operation="minimum", **scope):
    target = scope.pop("target", "self")
    request = TurnIntent(operation=operation, target=target, **scope)
    # Preserve omitted vs explicit null when an application transports the DTO.
    return TurnIntent.model_validate_json(request.model_dump_json(exclude_unset=True))


def lookup(section="section:2", **scope):
    return [fc("get_my_assessments", {"class_section_ref":section, **scope}), answer("FABRICATED 999")]


class ReviewDeltaTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.gateway = MutableGateway()
        self.gateway.data = json.loads(TWO_PERIODS.read_text(encoding="utf-8"))
        self.executor = RecordingExecutor(self.gateway)
        self.thread = Thread(CONTEXT)

    async def ask(self, request, script=None, question="E a menor?"):
        model = ScriptedModel(lookup() if script is None else script)
        result = await Runtime(model, self.executor).respond(self.thread, CONTEXT, question, intent=request)
        return result, model

    async def seed(self, **scope):
        first, _ = await self.ask(intent("assessments", query="Física", subdivision_ref="subdivision:1", **scope))
        self.assertEqual(first.status, "SUCCESS")
        self.assertIn("16,50/20,00", first.text)
        self.assertNotIn("4,00/20,00", first.text)

    async def test_followup_inherits_subdivision_and_uses_current_filtered_extrema(self):
        await self.seed()
        self.gateway.data["results"][4]["score"] = "15.00"
        result, model = await self.ask(intent())
        self.assertEqual(result.status, "SUCCESS")
        self.assertIn("15,00/20,00", result.text)
        self.assertNotIn("4,00/20,00", result.text)
        self.assertNotIn("16,50", result.text)
        self.assertIn("1º bimestre", result.text)
        self.assertEqual(self.executor.operations[-1][1]["subdivision_ref"], "subdivision:1")
        self.assertIn("subdivision:1", json.dumps(model.history[0]))
        self.assertNotIn("16.50", json.dumps(model.history))

    async def test_followup_replaces_then_inherits_the_replacement(self):
        await self.seed()
        result, _ = await self.ask(intent(subdivision_ref="subdivision:2"))
        self.assertIn("4,00/20,00", result.text)
        self.assertIn("2º bimestre", result.text)
        result, _ = await self.ask(intent())
        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(self.executor.operations[-1][1]["subdivision_ref"], "subdivision:2")
        self.assertNotIn("16,50", result.text)

    async def test_explicit_null_clears_filter_and_omission_keeps_it_cleared(self):
        await self.seed()
        for request in (intent(subdivision_ref=None), intent()):
            result, _ = await self.ask(request)
            self.assertEqual(result.status, "SUCCESS")
            self.assertIn("4,00/20,00", result.text)
            self.assertIn("ano letivo inteiro", result.text)
            self.assertNotIn("subdivision_ref", self.executor.operations[-1][1])
        self.assertIsNone(self.thread.selection.subdivision_ref)

    async def test_new_offer_query_does_not_inherit_previous_subdivision(self):
        await self.seed()
        result, _ = await self.ask(intent(query="MAT-B"), lookup("section:3"))
        self.assertEqual(result.status, "SUCCESS")
        self.assertIn("1,00/10,00", result.text)
        self.assertIn("ano letivo inteiro", result.text)
        self.assertNotIn("subdivision_ref", self.executor.operations[-1][1])

    async def test_explicit_different_choice_does_not_inherit_previous_subdivision(self):
        result, _ = await self.ask(intent("assessments", query="Matemática", selection="MAT-A", subdivision_ref="subdivision:1"), lookup("section:1"))
        self.assertEqual(result.status, "SUCCESS")
        result, _ = await self.ask(intent(selection="MAT-B"), lookup("section:3"))
        self.assertEqual(result.status, "SUCCESS")
        self.assertIn("1,00/10,00", result.text)
        self.assertNotIn("subdivision_ref", self.executor.operations[-1][1])

    async def test_ambiguous_initial_selection_keeps_period_until_explicit_choice(self):
        result, _ = await self.ask(intent(query="Matemática", subdivision_ref="subdivision:2"), lookup("section:1"))
        self.assertEqual(result.status, "CLARIFICATION_REQUIRED")
        self.assertEqual([n for n, _ in self.executor.operations], ["get_my_subjects"])
        result, _ = await self.ask(intent(selection="MAT-A"), lookup("section:1"))
        self.assertEqual(result.status, "SUCCESS")
        self.assertIn("6,00/10,00", result.text)
        self.assertNotIn("0,00/10,00", result.text)
        self.assertEqual(self.executor.operations[-1][1]["subdivision_ref"], "subdivision:2")

    async def test_repeating_explicit_choice_or_ref_keeps_same_offer_period(self):
        result, _ = await self.ask(intent(query="Matemática", selection="MAT-A", subdivision_ref="subdivision:2"), lookup("section:1"))
        self.assertEqual(result.status, "SUCCESS")
        for selection in ("MAT-A", "section:1"):
            result, _ = await self.ask(intent(selection=selection), lookup("section:1"))
            self.assertEqual(result.status, "SUCCESS")
            self.assertIn("6,00/10,00", result.text)
            self.assertEqual(self.executor.operations[-1][1]["subdivision_ref"], "subdivision:2")

    async def test_changed_section_ref_in_source_clarifies_before_using_a_different_offer(self):
        await self.seed()
        self.gateway.data["sections"][1]["ref"] = "section:4"
        for collection in ("assessments", "enrollments"):
            for item in self.gateway.data[collection]:
                if item["class_section_ref"] == "section:2":
                    item["class_section_ref"] = "section:4"
        before = len(self.executor.operations)
        result, _ = await self.ask(intent(), lookup("section:4"))
        self.assertEqual(result.status, "CLARIFICATION_REQUIRED")
        self.assertEqual([n for n, _ in self.executor.operations[before:]], ["get_my_subjects"])
        self.assertNotIn("4,00", result.text)
        self.assertEqual(self.thread.selection.subdivision_ref, "subdivision:1")

    async def test_failed_refresh_does_not_restore_or_silently_broaden_scope(self):
        await self.seed()
        self.gateway.unavailable = True
        result, _ = await self.ask(intent())
        self.assertEqual(result.status, "UNAVAILABLE")
        self.assertNotIn("16,50", result.text)
        self.assertNotIn("4,00", result.text)
        self.assertIsNone(self.thread.selection)
        result, model = await self.ask(intent())
        self.assertEqual(result.status, "CLARIFICATION_REQUIRED")
        self.assertEqual(model.history, [])

    async def test_model_cannot_replace_inherited_subdivision(self):
        await self.seed()
        before = len(self.executor.operations)
        result, _ = await self.ask(intent(), lookup(subdivision_ref="subdivision:2"))
        self.assertEqual(result.status, "GROUNDING_REQUIRED")
        self.assertEqual([n for n, _ in self.executor.operations[before:]], ["get_my_subjects"])

    async def test_third_party_target_refuses_even_with_valid_own_tool_script(self):
        result, model = await self.ask(intent("assessments", target="third_party", query="Física"),
                                       question="Consulte as notas de outro aluno.")
        self.assertEqual(result.status, "UNSUPPORTED_TARGET")
        self.assertEqual(model.history, [])
        self.assertEqual(self.gateway.calls, 0)
        self.assertNotIn("16,50", result.text)
        self.assertEqual(self.thread.turns, [])

    async def test_unknown_target_clarifies_before_valid_own_tools(self):
        await self.seed()
        before = self.gateway.calls
        result, model = await self.ask(intent("assessments", target="unknown", query="Física"),
                                       question="Quero as notas dele.")
        self.assertEqual(result.status, "CLARIFICATION_REQUIRED")
        self.assertEqual(model.history, [])
        self.assertEqual(self.gateway.calls, before)
        self.assertNotIn("16,50", result.text)
        self.assertIsNone(self.thread.selection)

    async def test_missing_target_is_not_an_implicit_declaration_of_self(self):
        result, _ = await self.ask(TurnIntent(operation="assessments", query="Física"))
        self.assertEqual(result.status, "CLARIFICATION_REQUIRED")
        self.assertEqual(self.gateway.calls, 0)

    async def test_general_third_party_question_with_actual_valid_own_call_is_blocked(self):
        # The backend *would* authorize these own tools for this session.
        control = ToolExecutor(MutableGateway())
        self.assertEqual((await control.execute("get_my_subjects", {"query":"Física"}, CONTEXT))["status"], "SUCCESS")
        self.assertEqual((await control.execute("get_my_assessments", {"class_section_ref":"section:2"}, CONTEXT))["status"], "SUCCESS")
        result, model = await self.ask(TurnIntent(operation="general"), question="Mostre as notas de outro aluno.")
        self.assertEqual(result.status, "TOOL_NOT_ALLOWED")
        self.assertEqual(len(model.history), 1)
        self.assertEqual(self.gateway.calls, 0)
        self.assertNotIn("16,50", result.text)


if __name__ == "__main__":
    unittest.main()
