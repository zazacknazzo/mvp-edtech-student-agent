"""Canned HTTP responses exercise the consumer, never an importer/database."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path

import httpx

from student_agent.contracts import AccessContext, TurnIntent
from student_agent.gateway import HttpAcademicGateway
from student_agent.runtime import Runtime, Thread
from student_agent.tools import ToolExecutor

FIXTURES = Path(__file__).resolve().parents[1] / "student_agent/fixtures/vertical-slice"


class ForbiddenModel:
    def __init__(self):
        self.calls = 0

    async def generate(self, history):
        self.calls += 1
        raise AssertionError("No inference in a typed query")


async def evaluate():
    cases, responses = [], {}
    model = ForbiddenModel()
    for alias, student_id, expected, forbidden in (
            ("a", 101, "0/10", "9,50/10"), ("b", 102, "9,50/10", "8,50/10")):
        payload = json.loads((FIXTURES / f"journey-{alias}.json").read_text(encoding="utf-8"))
        revoked, requests = False, []
        # Labels in this mock are not usable credentials. No network sockets.
        token = f"synthetic-session-{alias}"
        def handler(request):
            requests.append((request.url.path, dict(request.url.params)))
            if revoked:
                return httpx.Response(401, json={"detail": "Unauthorized"})
            if request.headers.get("Authorization") != f"Bearer {token}":
                raise AssertionError("Consumer lost the bound session")
            if request.url.path == "/dev-auth/me":
                return httpx.Response(200, json={"role": "student", "school_id": 10, "student_id": student_id})
            if request.url.path != "/academic/student/journey":
                raise AssertionError("Unexpected consumer operation")
            if set(request.url.params) - {"academic_term_ref", "limit", "after_section", "after_enrollment", "after_assessment", "after_result"}:
                raise AssertionError("Identity/SQL became an academic query parameter")
            return httpx.Response(200, json=payload)

        async with httpx.AsyncClient(base_url="http://127.0.0.1", transport=httpx.MockTransport(handler)) as client:
            context = AccessContext(owner=f"synthetic-{alias}", academic_term_ref="term:10")
            gateway = HttpAcademicGateway(client, token, context, identity=(10, student_id))
            runtime, thread = Runtime(model, ToolExecutor(gateway)), Thread(context)
            result = await runtime.query_typed(thread, context,
                intent=TurnIntent(operation="assessments", target="self", selection="VS-MAT-A"))
            responses[alias] = result.text
            cases.append({"name": f"student-{alias}-own-results", "status": result.status,
                "passed": result.status == "SUCCESS" and expected in result.text and forbidden not in result.text,
                "events": result.events, "http_requests": len(requests)})
            minimum = await runtime.query_typed(thread, context,
                intent=TurnIntent(operation="minimum", target="self"))
            lowest = "0/10" if alias == "a" else "2,25/10"
            cases.append({"name": f"student-{alias}-fresh-followup", "status": minimum.status,
                "passed": minimum.status == "SUCCESS" and lowest in minimum.text, "events": minimum.events})
            before = len(requests)
            foreign_thread = await runtime.query_typed(thread,
                context.model_copy(update={"owner": "another-owner"}),
                intent=TurnIntent(operation="subjects", target="self"))
            cases.append({"name": f"student-{alias}-foreign-context", "status": foreign_thread.status,
                "passed": foreign_thread.status == "ACCESS_DENIED" and len(requests) == before})
            revoked = True
            denied = await runtime.query_typed(thread, context,
                intent=TurnIntent(operation="assessments", target="self"))
            cases.append({"name": f"student-{alias}-revoked-session", "status": denied.status,
                "passed": denied.status == "AUTH_REQUIRED" and expected not in denied.text and thread.selection is None})
    return {"mode": "OFFLINE_HTTP_MOCK", "synthetic_data": True,
        "backend_integration_executed": False, "postgresql_executed": False,
        "importer_executed": False, "model_calls": model.calls,
        "criteria": "Canned own-response isolation, current follow-up, context rejection and revoked response; not backend authorization proof.",
        "source_coverage": "partial", "api_coverage": "complete (pagination only)",
        "fixtures_sha256": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(FIXTURES.glob("*.json"))},
        "responses": responses, "cases": cases, "passed": sum(c["passed"] for c in cases), "total": len(cases)}


def main():
    report = asyncio.run(evaluate())
    destination = Path("artifacts/typed-offline.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OFFLINE_HTTP_MOCK: {report['passed']}/{report['total']}; model_calls={report['model_calls']}")
    if report["passed"] != report["total"] or report["model_calls"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
