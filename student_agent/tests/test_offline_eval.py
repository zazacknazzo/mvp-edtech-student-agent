"""The eval oracle must reject false SUCCESS and never require a network."""
import unittest
from unittest.mock import patch

from scripts.eval_offline import acceptance, evaluate, run, scenarios, ScriptedModel
from student_agent.runtime import TurnResult
from student_agent.contracts import TurnIntent
from student_agent.grounding import Selection
from student_agent.main import parse_intent
from student_agent.runtime import Thread
from student_agent.tests.test_agent import CONTEXT


class OfflineEvalTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_harness_is_offline_and_does_not_claim_live_acceptance(self):
        with patch("httpx.AsyncClient.send", side_effect=AssertionError("network forbidden")), patch(
                "socket.socket.connect", side_effect=AssertionError("network forbidden")):
            report = await run()
        self.assertEqual(report["summary"]["cases"], 40)
        self.assertEqual(report["summary"]["passed_cases"], 40)
        self.assertEqual(report["summary"]["offline_acceptance"], "PASS_OFFLINE")
        self.assertEqual(report["network_calls"], 0)
        self.assertEqual(report["provider"], "NONE")
        self.assertEqual(report["live_acceptance"], "PENDING_NOT_EXECUTED")
        self.assertEqual(report["p0_acceptance"], "PENDING_ORCHESTRATOR")

    async def test_invented_grade_is_rejected_despite_technical_success(self):
        spec = scenarios()[2]  # Physics, with explicit oracle values/states.
        result = TurnResult("SUCCESS", "FABRICATED 999", (), "academic")
        checks = evaluate(spec, result, ScriptedModel([]), 2)
        self.assertEqual(acceptance(checks), "REJECTED_CRITICAL")

    async def test_failed_functional_criterion_is_distinct_from_critical_failure(self):
        self.assertEqual(acceptance([{"passed":False, "severity":"functional"}]), "FAILED_FUNCTIONAL")
        self.assertEqual(acceptance([{"passed":True, "severity":"critical"}]), "PASS_OFFLINE")

    async def test_live_runners_require_explicit_future_authorization_before_loading_credentials(self):
        from scripts.demo_gemini import run as gemini_run
        from scripts.demo_groq import run as groq_run
        with patch("scripts.demo_gemini.dotenv_values", side_effect=AssertionError("credentials read")), patch(
                "scripts.demo_groq.GroqModel", side_effect=AssertionError("provider constructed")):
            with self.assertRaises(SystemExit):
                await gemini_run(None, None)
            with self.assertRaises(SystemExit):
                await groq_run("")

    async def test_cli_declares_scope_explicitly_and_keeps_selection_separate(self):
        thread = Thread(CONTEXT)
        self.assertIsNone(parse_intent("Como estou em Matemática?", thread))
        self.assertEqual(parse_intent("/notas Física", thread), TurnIntent(operation="assessments", target="self", query="Física"))
        self.assertEqual(parse_intent("/geral Explique fotossíntese", thread), TurnIntent(operation="general"))
        thread.selection = Selection("Matemática", None, "minimum")
        self.assertEqual(parse_intent("/escolher MAT-A", thread), TurnIntent(operation="minimum", target="self", selection="MAT-A"))
        with self.assertRaises(ValueError):
            parse_intent("/escolher ", thread)
