"""Business acceptance against real generated APIs and a file SQLite provider."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

CASE = Path(__file__).resolve().parent
EVIDENCE = Path(os.environ["TEAQL_CASE_EVIDENCE_DIR"])
FIXTURE = json.loads((CASE / "school-fixture.json").read_text())


def invoke(phase, database=None, optimized=False):
    command = [sys.executable, *(["-O"] if optimized else []), str(CASE / "school_app.py"),
               "--database", str(database or EVIDENCE / "school.sqlite"), "--phase", phase]
    result = subprocess.run(command, cwd=EVIDENCE, text=True, capture_output=True, timeout=120)
    index = len(list(EVIDENCE.glob("capture-*.json")))
    capture = {"argv": command, "exit_code": result.returncode,
               "stdout": result.stdout, "stderr": result.stderr}
    (EVIDENCE / f"capture-{index:03d}.json").write_text(json.dumps(capture, indent=2) + "\n")
    if optimized:
        return result
    if result.returncode:
        raise RuntimeError(result.stderr + result.stdout)
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="session")
def created():
    return invoke("create")


@pytest.fixture(scope="session")
def controls(created):
    return invoke("controls")


def test_audited_create_and_new_process_readback(created):
    readback = invoke("read")
    assert created["status"] == readback["status"] == "PASS"
    assert created["school"] == readback["school"]
    assert created["committed_audits"] > created["seed_audits"]
    assert readback["committed_audits"] == 0
    assert readback["school"]["name"] == FIXTURE["name"]


@pytest.mark.parametrize("case", ["blank-purpose", "blank-comment", "blank-audit"])
def test_required_intent_rejections_preserve_stored_state(controls, created, case):
    by_name = {item["case"]: item for item in controls["rejections"]}
    assert by_name[case]["error"] == "RequestIntentError"
    assert controls["school"] == created["school"]
    assert controls["committed_audits"] == 0


def test_repeated_startup_does_not_duplicate_seed(created):
    result = invoke("read")
    assert created["repeat_seed_audits"] == result["repeat_seed_audits"] == 0
    with sqlite3.connect(EVIDENCE / "school.sqlite") as database:
        assert database.execute("SELECT count(*) FROM platform_data").fetchone() == (1,)
        assert database.execute("SELECT id,code FROM school_type_data ORDER BY id").fetchall() == [
            (1001, "PRIMARY"), (1002, "SECONDARY")]


def test_independent_sqlite_business_values(created):
    with sqlite3.connect(EVIDENCE / "school.sqlite") as database:
        actual = database.execute("SELECT id,platform,school_type,name,address,established_date,"
                                  "student_capacity,active,version FROM school_data").fetchall()
    assert actual == [(created["school"]["id"], 1, 1001, FIXTURE["name"], FIXTURE["address"],
                       FIXTURE["established_date"], FIXTURE["student_capacity"], 1, 1)]
    (EVIDENCE / "independent-sql.json").write_text(json.dumps(actual, indent=2) + "\n")


def test_corrupt_capacity_is_rejected_with_python_optimization(created):
    damaged = EVIDENCE / "corrupted-school.sqlite"
    shutil.copyfile(EVIDENCE / "school.sqlite", damaged)
    with sqlite3.connect(damaged) as database:
        database.execute("UPDATE school_data SET student_capacity=?", (FIXTURE["student_capacity"] + 1,))
    result = invoke("read", database=damaged, optimized=True)
    assert result.returncode != 0
    assert "Unexpected persisted student_capacity" in result.stderr
    assert '"status": "PASS"' not in result.stdout
