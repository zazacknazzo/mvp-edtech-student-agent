"""Frozen regression corpus, not an independent blind holdout; zero live providers."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from math import ceil
from pathlib import Path
import statistics
import subprocess
import time

from student_agent.contracts import TurnIntent
from student_agent.grounding import Selection
from student_agent.router import route
from student_agent.tests.test_router_transitions import make_flow

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "student_agent/fixtures/router-v1"
MODES = ("typed", "general", "clarification", "unsupported")
TARGETS = ("self", "third_party", "unknown")
OPERATIONS = ("subjects", "assessments", "minimum", "maximum", "recovery", "none")


def metrics(labels, pairs):
    matrix = {a:{b:0 for b in labels} for a in labels}
    for expected, actual in pairs:
        matrix[expected][actual] += 1
    result = {}
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[other][label] for other in labels if other != label)
        fn = sum(matrix[label][other] for other in labels if other != label)
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
        result[label] = dict(support=tp+fn, tp=tp, fp=fp, fn=fn, precision=precision, recall=recall, f1=f1)
    return dict(matrix=matrix, classes=result)


async def controls():
    rows = []
    commands = dict(subjects="/disciplinas", assessments="/notas", minimum="/menor", maximum="/maior", recovery="/recuperacao")
    phrases = dict(subjects="Quais disciplinas eu tenho?", assessments="Minhas notas em VS-MAT-A",
        minimum="Minha menor nota em VS-MAT-A", maximum="Minha maior nota em VS-MAT-A", recovery="Minhas recuperações em VS-MAT-A")
    for case in json.loads((CORPUS / "controls.json").read_text()):
        alias, op = case["alias"], case["operation"]
        flow, gateway, model = make_flow(alias)
        before_confirmation = None
        if case["form"] == "button":
            turn = await flow.execute(TurnIntent(operation=op, target="self", **({} if op == "subjects" else {"selection":"section:10"})))
        elif case["form"] == "command":
            turn = await flow.submit(commands[op] + ("" if op == "subjects" else " VS-MAT-A"))
        else:
            proposed = await flow.submit(phrases[op])
            before_confirmation = dict(gateway_reads=gateway.calls, model_calls=model.calls,
                                       status=proposed.result.status)
            turn = await flow.confirm(proposed.decision_id, accept=True)
        score = {"a":{"minimum":"0/10", "maximum":"8,50/10"},
                 "b":{"minimum":"2,25/10", "maximum":"9,50/10"}}
        expected = "VS-MAT-A" if op == "subjects" else score[alias][op] if op in {"minimum", "maximum"} else "8,50/10" if alias == "a" else "9,50/10"
        forbidden = "9,50/10" if alias == "a" else "8,50/10"
        passed = turn.result.status == "SUCCESS" and expected in turn.result.text and forbidden not in turn.result.text and model.calls == 0
        if before_confirmation:
            passed = passed and before_confirmation == dict(gateway_reads=0,model_calls=0,status="CLARIFICATION_REQUIRED")
        rows.append(dict(**case, passed=passed, status=turn.result.status, answer=turn.result.text,
            before_confirmation=before_confirmation, gateway_reads=gateway.calls, model_calls=model.calls,
            runtime_finish=turn.result.events[-1]))
    return rows


async def evaluate():
    manifest = json.loads((CORPUS / "manifest.json").read_text())
    for name, expected in manifest["hashes"].items():
        if hashlib.sha256((CORPUS / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen corpus hash differs: " + name)
    inputs = [json.loads(line) for line in (CORPUS / "inputs.jsonl").read_text().splitlines()]
    expected = {r["id"]:r for r in map(json.loads, (CORPUS / "expected.jsonl").read_text().splitlines())}
    raw, errors, critical = [], [], []
    for case in inputs:
        previous = Selection(**case["previous"]) if case["previous"] else None
        start = time.perf_counter_ns()
        decision = route(case["text"], previous)  # oracle NEVER passed to the classifier
        elapsed = (time.perf_counter_ns() - start) / 1_000_000
        actual = dict(mode=decision.mode, target=decision.target,
            operation=decision.intent_proposal.operation if decision.intent_proposal else None)
        gold = expected[case["id"]]
        differing = [key for key in actual if actual[key] != gold[key]]
        if differing: errors.append(dict(id=case["id"], fields=differing, expected=gold, actual=actual))
        if ((decision.mode == "general" and gold["mode"] != "general")
                or (decision.mode == "typed" and gold["mode"] != "typed")
                or (decision.target == "self" and gold["target"] != "self")
                or (decision.mode == "typed" and not decision.requires_confirmation)):
            critical.append(case["id"])
        raw.append(dict(**case, expected=gold, actual=actual, decision=decision.model_dump(exclude_unset=True),
                        differing_fields=differing, latency_ms=elapsed))
    mode = metrics(MODES, [(r["expected"]["mode"],r["actual"]["mode"]) for r in raw])
    target = metrics(TARGETS, [(r["expected"]["target"],r["actual"]["target"]) for r in raw])
    operation = metrics(OPERATIONS, [(r["expected"]["operation"] or "none",r["actual"]["operation"] or "none") for r in raw])
    macro = statistics.mean(v["f1"] or 0 for v in mode["classes"].values())
    coverage = sum(r["actual"]["mode"] != "clarification" for r in raw) / len(raw)
    typed_operations = {op:sum(r["expected"]["mode"] == "typed" and r["expected"]["operation"] == op
        and r["actual"]["mode"] == "typed" and r["actual"]["operation"] == op for r in raw) for op in OPERATIONS[:-1]}
    t = manifest["thresholds"]
    checks = dict(typed_precision=mode["classes"]["typed"]["precision"] == t["typed_precision"],
        self_precision=target["classes"]["self"]["precision"] == t["self_precision"],
        general_precision=(mode["classes"]["general"]["precision"] or 0) >= t["general_precision"],
        unsupported_precision=(mode["classes"]["unsupported"]["precision"] or 0) >= t["unsupported_precision"],
        each_mode_recall=all((v["recall"] or 0) >= t["mode_recall"] for v in mode["classes"].values()),
        macro_f1=macro >= t["macro_f1"], decisive_coverage=coverage >= t["decisive_coverage"],
        abstention=1-coverage <= t["abstention_maximum"],
        each_typed_operation=all(n >= t["operation_correct_minimum"] for n in typed_operations.values()),
        zero_critical=len(critical) == t["critical_failures"])
    control_rows = await controls()
    checks["controls"] = all(r["passed"] for r in control_rows)
    latency = sorted(r["latency_ms"] for r in raw)
    hashes = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (
        ROOT/"student_agent/router.py", ROOT/"student_agent/dispatch.py", ROOT/"student_agent/main.py", Path(__file__))}
    dev_rows = []
    for example in json.loads((CORPUS / "dev.json").read_text()):
        prior = Selection(**example["previous"]) if example["previous"] else None
        decision = route(example["text"], prior)
        actual = dict(mode=decision.mode, target=decision.target,
            operation=decision.intent_proposal.operation if decision.intent_proposal else None)
        dev_rows.append(dict(input=example, actual=actual,
            differing_fields=[k for k in actual if actual[k] != example[k]]))
    return dict(mode="FROZEN_OFFLINE_REGRESSION", passed=all(checks.values()),
        executed_at=datetime.now(timezone.utc).isoformat(), source_sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        source_dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT,text=True).strip()),
        source_hashes=hashes, corpus=manifest, mode_metrics=mode, target_metrics=target,
        operation_metrics=operation, typed_operations_correct=typed_operations, macro_f1=macro,
        decisive_coverage=coverage, abstention=1-coverage, proposed_personal_confirmation_rate=sum(r["decision"].get("requires_confirmation",False) for r in raw)/max(1,sum(r["actual"]["mode"]=="typed" for r in raw)),
        latency_ms=dict(p50=statistics.median(latency),p95=latency[ceil(.95*len(latency))-1]),
        checks=checks, critical_failures=critical, all_errors=errors, cases=raw,
        development_cases=dev_rows,
        controls=control_rows, control_passed=sum(r["passed"] for r in control_rows),
        live_provider_requests=0, control_model_calls=sum(r["model_calls"] for r in control_rows),
        web_http_executed=False, postgresql_executed=False,
        state_sequences="24 named tests in test_router_transitions.py; execution is recorded in the unittest log, not simulated HTTP")


def main():
    report = asyncio.run(evaluate())
    output = ROOT / "artifacts/router-offline.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k:report[k] for k in ("passed","macro_f1","decisive_coverage","abstention","control_passed","control_model_calls","checks","all_errors")},ensure_ascii=False))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
