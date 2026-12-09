"""Canned HTTP consumer checks; not proof of importer/DB authorization."""
import json
import unittest

from scripts.eval_typed_offline import evaluate, FIXTURES
from student_agent.contracts import AccessContext, Journey
from student_agent.tools import project


class TypedHttpOfflineTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_sessions_own_results_followup_and_revocation(self):
        report = await evaluate()
        self.assertEqual((report["passed"], report["total"]), (8, 8), report["cases"])
        self.assertEqual(report["model_calls"], 0)
        self.assertFalse(report["importer_executed"])
        self.assertFalse(report["postgresql_executed"])
        self.assertIn("0/10", report["responses"]["a"])
        self.assertNotIn("9,50/10", report["responses"]["a"])
        self.assertIn("9,50/10", report["responses"]["b"])
        self.assertNotIn("8,50/10", report["responses"]["b"])

    async def test_authored_fixture_uses_shared_assessments_and_separate_results(self):
        journeys = [Journey.model_validate_json((FIXTURES / f"journey-{a}.json").read_text(encoding="utf-8")) for a in ("a", "b")]
        for journey in journeys:
            project(journey, AccessContext(owner="synthetic", academic_term_ref="term:10"))
        self.assertEqual(journeys[0].assessments, journeys[1].assessments)
        self.assertNotEqual(journeys[0].results, journeys[1].results)
        exports = [json.loads((FIXTURES / f"export-{a}.json").read_text(encoding="utf-8")) for a in ("a", "b")]
        self.assertEqual(exports[0]["offerings"][0]["diary_ref"], exports[1]["offerings"][0]["diary_ref"])
        self.assertEqual(exports[0]["coverage"], "partial")
        self.assertNotIn("student_id", exports[0])
