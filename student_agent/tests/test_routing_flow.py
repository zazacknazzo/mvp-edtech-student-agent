"""Offline confirmation through the real runtime; only the external gateway varies."""
import unittest

from student_agent.contracts import AccessContext, TurnIntent
from student_agent.dispatch import OfflineConversation
from student_agent.runtime import Runtime, Thread
from student_agent.tests.test_agent import CONTEXT
from student_agent.tests.test_grounding_gate import MutableGateway
from student_agent.tests.test_typed_query import ForbiddenModel
from student_agent.tools import ToolExecutor


class ConfirmationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.gateway, self.model = MutableGateway(), ForbiddenModel()
        self.thread = Thread(CONTEXT)
        self.flow = OfflineConversation(Runtime(self.model, ToolExecutor(self.gateway)), self.thread, CONTEXT)

    def tearDown(self):
        self.assertEqual(self.model.calls, 0)

    async def test_proposal_has_no_reads_until_explicit_acceptance(self):
        proposed = await self.flow.submit("Quero consultar minhas notas em Física")
        self.assertEqual(proposed.result.status, "CLARIFICATION_REQUIRED")
        self.assertIsNotNone(proposed.decision_id)
        self.assertEqual(self.gateway.calls, 0)
        accepted = await self.flow.confirm(proposed.decision_id, accept=True)
        self.assertEqual(accepted.result.status, "SUCCESS")
        self.assertIn("16,50/20,00", accepted.result.text)
        self.assertEqual(self.gateway.calls, 2)
        replay = await self.flow.confirm(proposed.decision_id, accept=True)
        self.assertEqual(replay.result.status, "STALE_DECISION")
        self.assertEqual(self.gateway.calls, 2)

    async def test_cancel_expiry_changed_selection_and_new_turn_invalidate_decision(self):
        for mutation in ("cancel", "expired", "changed", "new_turn", "bad_accept"):
            with self.subTest(mutation=mutation):
                now = [0.0]
                self.flow.clock = lambda: now[0]
                proposed = await self.flow.submit("Minhas notas em Física")
                if mutation == "expired": now[0] = 301
                if mutation == "changed":
                    await self.runtime_query_for_setup()
                if mutation == "new_turn": await self.flow.submit("texto desconhecido")
                before_confirm = self.gateway.calls
                result = await self.flow.confirm(proposed.decision_id,
                    accept=False if mutation == "cancel" else "yes" if mutation == "bad_accept" else True)
                self.assertEqual(result.result.status,
                    "CANCELLED" if mutation == "cancel" else "INVALID_INPUT" if mutation == "bad_accept" else "STALE_DECISION")
                self.assertEqual(self.gateway.calls, before_confirm)

    async def runtime_query_for_setup(self):
        await self.flow.execute(TurnIntent(operation="assessments", target="self", query="MAT-A"))

    async def test_structured_control_is_immediate_and_invalid_dto_is_safe(self):
        result = await self.flow.execute(TurnIntent(operation="subjects", target="self"))
        self.assertEqual(result.result.status, "SUCCESS")
        self.assertIsNone(result.decision_id)
        before = self.gateway.calls
        self.assertEqual((await self.flow.execute({"operation":"subjects"})).result.status, "INVALID_INTENT")
        self.assertEqual(self.gateway.calls, before)

    async def test_pending_confirmation_cannot_move_to_a_new_context(self):
        proposal = await self.flow.submit("Minhas notas em Física")
        other = AccessContext(owner="new-session", academic_term_ref="term:1")
        self.flow.context = other
        self.thread.owner = other
        result = await self.flow.confirm(proposal.decision_id, accept=True)
        self.assertEqual(result.result.status, "STALE_DECISION")
        self.assertEqual(self.gateway.calls, 0)

    async def test_presentation_opt_in_survives_controls_commands_and_confirmation(self):
        for variant in ('typed', 'command', 'confirm'):
            with self.subTest(variant=variant):
                if variant == 'typed':
                    routed = await self.flow.execute(TurnIntent(operation='assessments', target='self', query='Física'), include_presentation=True)
                elif variant == 'command':
                    routed = await self.flow.submit('/notas Física', include_presentation=True)
                else:
                    proposed = await self.flow.submit('Minhas notas em Física', include_presentation=True)
                    routed = await self.flow.confirm(proposed.decision_id, accept=True, include_presentation=True)
                self.assertEqual(routed.result.presentation.kind, 'assessments')
                self.assertEqual(self.thread.turns, [])
        default = await self.flow.execute(TurnIntent(operation='subjects', target='self'))
        self.assertIsNone(default.result.presentation)
