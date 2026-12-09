"""Read-only evidence observer; leaves the three pinned checkouts unchanged."""
import hashlib
import json
import os
from pathlib import Path

import pytest
from sqlalchemy import text

TABLES = ("assessments", "assessment_results", "suap_assessment_sources",
          "suap_import_runs", "suap_import_results")
observations = []


def snapshot(engine):
    result = {}
    with engine.connect() as connection:
        for table in TABLES:
            rows = [dict(row) for row in connection.execute(text(f'SELECT * FROM "{table}"')).mappings()]
            serialized = sorted(json.dumps(row, sort_keys=True, default=str) for row in rows)
            result[table] = {"count": len(rows), "sha256": hashlib.sha256(
                json.dumps(serialized).encode()).hexdigest()}
    return result


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    original = item.module.run_cli
    engine = item.funcargs["database"][0]

    def observed(module, *args, **kwargs):
        if module != "app.suap_import_cli":
            return original(module, *args, **kwargs)
        before = snapshot(engine)
        result = original(module, *args, **kwargs)
        after = snapshot(engine)
        rejected = kwargs.get("expected_code", 0) != 0
        dry = "--apply" not in args
        repeated = result is not None and not dry and result["created_assessments"] == result["created_results"] == 0
        must_be_unchanged = rejected or dry or repeated
        observations.append(dict(sequence=len(observations) + 1,
            operation="rejected" if rejected else "dry_run" if dry else "repeat" if repeated else "apply",
            before=before, after=after, unchanged=before == after))
        if must_be_unchanged:
            assert before == after, "Read-only observer found unexpected persisted batch changes"
        return result

    item.module.run_cli = observed
    try:
        yield
    finally:
        item.module.run_cli = original


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    Path(os.environ["VS_OBSERVER_OUTPUT"]).write_text(json.dumps(dict(
        pytest_exitstatus=int(exitstatus), observations=observations,
        method="Read-only SELECT snapshots around public importer CLI; hashes cover all rows and columns of five import tables.",
        scope="Synthetic disposable database only; no product or pinned source changes."
    ), indent=2) + "\n")
