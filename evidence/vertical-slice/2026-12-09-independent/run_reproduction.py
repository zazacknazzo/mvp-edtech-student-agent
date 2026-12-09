"""macOS equivalent of the published runner, with sanitized lifecycle evidence."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import time

WORK = Path(__file__).resolve().parent
ROOT = WORK / "reproduction"
OUT = WORK / "run-evidence"
OUT.mkdir(exist_ok=True)
env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
env.update(DOCKER_CONTEXT="colima", PYTHONPATH=str(WORK),
           VS_OBSERVER_OUTPUT=str(OUT / "database-observations.json"))
assert "TEST_POSTGRES_ADMIN_URL" not in os.environ
assert "DATABASE_URL" not in env
for name in ("report.json", "report.pending.json"):
    (ROOT / "tools/vertical-slice/runtime" / name).unlink(missing_ok=True)


def command(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True).strip()


before = command("docker", "ps", "-aq").splitlines()
heads = {}
for name, path in (("extractor", ROOT), ("backend", ROOT / "tools/vertical-slice/runtime/backend"),
                   ("agent", ROOT / "tools/vertical-slice/runtime/agent")):
    assert not command("git", "status", "--porcelain", cwd=path)
    heads[name] = command("git", "rev-parse", "HEAD", cwd=path)
checks = dict(heads=heads, environment_allowlist=sorted(env),
    test_postgres_admin_url_absent=True, inherited_database_url=False,
    docker_context="colima", docker_version=json.loads(command("docker", "version", "--format", "{{json .}}")),
    platform=platform.platform(), prior_container_count=len(before),
    report_absent_before_pytest=True,
    started_at=datetime.now(timezone.utc).isoformat())
eventfile = OUT / "container-events.txt"
with eventfile.open("w") as events:
    watcher = subprocess.Popen(["docker", "events", "--filter", "type=container",
        "--format", '{{.Action}} {{.Actor.ID}} {{index .Actor.Attributes "name"}}'],
        env=env, stdout=events, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    start = time.monotonic()
    args = [str(ROOT / "tools/vertical-slice/runtime/venv/bin/python"), "-m", "pytest",
            "tools/vertical-slice/test_integration.py", "-q", "--tb=short", "-p", "vs_observer"]
    process = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True)
    checks.update(pytest_exit_code=process.returncode, elapsed_seconds=round(time.monotonic()-start, 3),
                  finished_at=datetime.now(timezone.utc).isoformat())
    (OUT / "pytest.txt").write_text(process.stdout + process.stderr)
    watcher.terminate()
    watcher.wait(timeout=10)
after = command("docker", "ps", "-aq").splitlines()
events = [line for line in eventfile.read_text().splitlines() if " academic-tests-" in line]
eventfile.write_text("\n".join(events) + "\n")
checks.update(prior_containers_preserved=set(before).issubset(after),
              new_containers_remaining=sorted(set(after)-set(before)),
              container_lifecycle=events,
              report_published=(ROOT / "tools/vertical-slice/runtime/report.json").exists(),
              pending_report_absent=not (ROOT / "tools/vertical-slice/runtime/report.pending.json").exists())
checks["postgres_image"] = json.loads(command("docker", "image", "inspect", "postgres:17", "--format", "{{json .}}"))
# The Docker inspect payload is local-only. Publish only identity and platform.
checks["postgres_image"] = {k:checks["postgres_image"][k] for k in ("Id", "RepoDigests", "Architecture", "Os")}
(OUT / "execution.json").write_text(json.dumps(checks, indent=2) + "\n")
print((OUT / "pytest.txt").read_text())
print(json.dumps({k:checks[k] for k in ("pytest_exit_code", "elapsed_seconds", "report_published", "pending_report_absent", "prior_containers_preserved", "new_containers_remaining")}))
raise SystemExit(process.returncode)
