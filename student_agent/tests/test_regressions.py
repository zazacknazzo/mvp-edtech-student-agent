"""Public regressions for the six-question synthetic demonstration."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

import httpx

from student_agent.gateway import HttpAcademicGateway
from student_agent.contracts import TurnIntent
from student_agent.runtime import Runtime, Thread
from student_agent.tools import ToolExecutor
from student_agent.tests.test_agent import CONTEXT, SOURCE, CountingFake, ScriptedModel, answer, fc


class ProjectionRegressions(unittest.IsolatedAsyncioTestCase):
    async def execute(self, source, section="section:1"):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "journey.json"
            fixture.write_text(json.dumps(source), encoding="utf-8")
            return await ToolExecutor(CountingFake(fixture)).execute(
                "get_my_assessments", {"class_section_ref": section}, CONTEXT)

    async def test_extrema_preserve_zero_ties_and_recovery_as_distinct_records(self):
        data = deepcopy(SOURCE)
        data["results"][1]["score"] = "0.000"
        result = await self.execute(data)
        extrema = result["score_extrema"]
        self.assertEqual(extrema["status"], "AVAILABLE")
        self.assertEqual(extrema["max_points"], "10.00")
        self.assertEqual([r["score"] for r in extrema["minimum"]], ["0.00", "0.000"])
        self.assertEqual([r["assessment_ref"] for r in extrema["minimum"]],
                         ["assessment:1", "assessment:2"])
        self.assertEqual(extrema["maximum"][0]["assessment_ref"], "assessment:3")
        self.assertIn("enrollment_period", extrema["minimum"][0])

    async def test_extrema_exclude_absent_and_excused_without_turning_them_into_zero(self):
        result = await self.execute(SOURCE, "section:2")
        extrema = result["score_extrema"]
        self.assertEqual(extrema["status"], "AVAILABLE")
        self.assertEqual(extrema["minimum"][0]["score"], "16.50")
        self.assertEqual(len(extrema["minimum"]), 1)
        self.assertEqual(extrema["max_points"], "20.00")

    async def test_extrema_refuse_incomparable_scales(self):
        data = deepcopy(SOURCE)
        for result, score in zip(data["results"], ("7", "8", "4")):
            result["score"] = score
        data["assessments"][2]["max_points"] = "5"
        result = await self.execute(data)
        self.assertEqual(result["score_extrema"],
                         {"status": "UNAVAILABLE", "reason": "INCOMPARABLE_SCALES"})

    async def test_extrema_refuse_partial_coverage_and_no_graded_results(self):
        data = deepcopy(SOURCE)
        data["coverage"] = "partial"
        data["next_cursors"]["assessments"] = 7
        result = await self.execute(data)
        self.assertEqual(result["score_extrema"],
                         {"status": "UNAVAILABLE", "reason": "PARTIAL_COVERAGE"})
        data = deepcopy(SOURCE)
        for result in data["results"]:
            result.update(state="pending", score=None)
        result = await self.execute(data)
        self.assertEqual(result["score_extrema"],
                         {"status": "UNAVAILABLE", "reason": "NO_GRADED_RESULTS"})

    async def test_complete_coverage_cannot_have_open_cursors(self):
        data = deepcopy(SOURCE)
        data["next_cursors"]["results"] = 7
        self.assertEqual(await self.execute(data), {"status": "INCONSISTENT_DATA"})

    async def test_partial_result_with_missing_enrollment_is_not_reported_as_empty(self):
        data = deepcopy(SOURCE)
        data["coverage"] = "partial"
        data["next_cursors"]["enrollments"] = 2
        data["enrollments"] = [e for e in data["enrollments"] if e["ref"] != "enrollment:2"]
        result = await self.execute(data, "section:2")
        self.assertEqual(result, {"status": "PARTIAL"})

    async def test_result_dates_must_match_effective_date_and_enrollment_interval(self):
        for changes in ({"performed_on": "2027-01-01"},
                        {"individual_performed_on": "2026-03-02"}):
            with self.subTest(changes=changes):
                data = deepcopy(SOURCE)
                data["results"][0].update(changes)
                self.assertEqual(await self.execute(data), {"status": "INCONSISTENT_DATA"})

    async def test_enrollment_effective_end_must_match_explicit_end_and_term(self):
        for changes in ({"ends_on": "2026-12-30", "effective_ends_on": "2026-12-20"},
                        {"effective_ends_on": "2027-01-01"}):
            with self.subTest(changes=changes):
                data = deepcopy(SOURCE)
                data["enrollments"][0].update(changes)
                self.assertEqual(await self.execute(data), {"status": "INCONSISTENT_DATA"})

    async def test_recovery_cannot_reference_another_recovery(self):
        data = deepcopy(SOURCE)
        data["assessments"][0]["original_assessment_ref"] = "assessment:3"
        self.assertEqual(await self.execute(data), {"status": "INCONSISTENT_DATA"})

    async def test_transfer_return_and_individual_dates_remain_distinct(self):
        data = deepcopy(SOURCE)
        data["enrollments"][0].update(ends_on="2026-03-10", effective_ends_on="2026-03-10")
        returned = deepcopy(SOURCE["enrollments"][0])
        returned.update(ref="enrollment:4", starts_on="2026-03-14")
        data["enrollments"].append(returned)
        data["results"][0].update(performed_on="2026-03-02", individual_performed_on="2026-03-02")
        for result in data["results"][1:4]:
            result["enrollment_ref"] = "enrollment:4"
        result = await self.execute(data)
        self.assertEqual(result["status"], "SUCCESS")
        first, second = [a["results"][0] for a in result["assessments"][:2]]
        self.assertEqual(first["individual_performed_on"], "2026-03-02")
        self.assertEqual(first["enrollment_period"]["effective_ends_on"], "2026-03-10")
        self.assertEqual(second["enrollment_period"]["starts_on"], "2026-03-14")
        self.assertNotIn("enrollment_ref", json.dumps(result))


class DeadlineRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_late_model_response_cannot_commit_history_or_execute_tools(self):
        for response in (answer("late"), fc("get_my_subjects", {})):
            with self.subTest(response=response):
                class LateModel:
                    async def generate(self, history):
                        try:
                            await asyncio.sleep(1)
                        except asyncio.CancelledError:
                            return response
                gateway = CountingFake()
                thread = Thread(CONTEXT)
                result = await Runtime(LateModel(), ToolExecutor(gateway), turn_timeout=0.01).respond(
                    thread, CONTEXT, "Olá", intent=TurnIntent(operation="general"))
                self.assertEqual(result.status, "TIMEOUT")
                self.assertEqual(thread.turns, [])
                self.assertEqual(gateway.calls, 0)

    async def test_late_final_verification_cannot_commit_history(self):
        class LateVerification(CountingFake):
            verifications = 0

            async def verify(self, context):
                self.verifications += 1
                if self.verifications == 3:
                    try:
                        await asyncio.sleep(1)
                    except asyncio.CancelledError:
                        pass
                await super().verify(context)
        thread = Thread(CONTEXT)
        result = await Runtime(ScriptedModel([answer("late")]), ToolExecutor(LateVerification()),
                               turn_timeout=0.01).respond(thread, CONTEXT, "Olá", intent=TurnIntent(operation="general"))
        self.assertEqual(result.status, "TIMEOUT")
        self.assertEqual(thread.turns, [])

    async def test_gateway_overrides_long_client_timeout_for_each_backend_request(self):
        requests = []

        def handle(request):
            requests.append(request)
            if request.url.path == "/dev-auth/me":
                return httpx.Response(200, json={"role": "student", "school_id": 1, "student_id": 1})
            return httpx.Response(200, json=SOURCE)

        async with httpx.AsyncClient(base_url="http://localhost", timeout=60,
                                     transport=httpx.MockTransport(handle)) as client:
            await HttpAcademicGateway(client, "synthetic-token", CONTEXT, identity=(1, 1)).journey(CONTEXT)
        self.assertTrue(requests)
        for request in requests:
            self.assertTrue(all(t == 5.0 for t in request.extensions["timeout"].values()))
