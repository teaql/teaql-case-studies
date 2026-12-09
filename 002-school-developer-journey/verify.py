#!/usr/bin/env python3
"""Build and verify the public-package School case without the website checkout."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

CASE = Path(__file__).resolve().parent
SOURCE_FILES = ("school_app.py", "school-fixture.json", "test_school.py", "dependencies.txt",
                "test-dependencies.txt", "model-invalid-constant.xml")
ASSIST = ("ensure-schema", "write/school", "query/school", "expression/school", "query/platform",
          "query/school.name", "query/school.address", "query/school.student_capacity")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(label, argv, cwd, env, report, evidence, allowed=(0,)):
    start = time.monotonic()
    result = subprocess.run(argv, cwd=cwd, env=env, text=True, capture_output=True, timeout=600)
    output = result.stdout + result.stderr
    log = evidence / (label + ".log")
    log.write_text(output)
    report["commands"].append({"step": label, "argv": [str(x) for x in argv],
        "exit_code": result.returncode, "seconds": round(time.monotonic()-start, 3),
        "log_sha256": sha(log)})
    require(result.returncode in allowed, f"{label} failed ({result.returncode}):\n{output}")
    print(f"PASS {label}", flush=True)
    return output


def counts(output):
    values = {}
    for field in ("Errors", "Warnings", "Suggestions"):
        match = re.search(rf"\*\*{field}\*\*:\s*(\d+)", output)
        require(match is not None, "Unrecognized evaluator report")
        values[field.lower()] = int(match.group(1))
    return values


def verify(options, report, evidence):
    require(shutil.disk_usage(evidence).free >= 2*1024**3, "Need 2 GiB free before generation/install")
    env = {**os.environ, "TEAQL_TELEMETRY_ENABLED": "false", "PIP_INDEX_URL": "https://pypi.org/simple",
           "PIP_EXTRA_INDEX_URL": "", "PIP_CONFIG_FILE": os.devnull,
           "PYTHONNOUSERSITE": "1", "TEAQL_CASE_EVIDENCE_DIR": str(evidence)}
    # A caller's source checkout must not shadow the installed public runtime.
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    cli = os.environ.get("TEAQL_CLI", "cargo-teaql")
    skill = options.skill_dir or os.environ.get("TEAQL_SKILL_DIR")
    report.update({"case_id": CASE.name, "python": sys.version.split()[0],
        "runner_sha256": sha(Path(__file__).resolve()), "model_source_sha256": sha(CASE/"model.xml"),
        "source_sha256": {name: sha(CASE/name) for name in SOURCE_FILES}})
    with tempfile.TemporaryDirectory(prefix="teaql-school-case-") as temporary:
        scratch = Path(temporary)
        report["_scratch"] = str(scratch)
        for name in ("model.xml", "model-invalid-constant.xml"):
            shutil.copyfile(CASE/name, scratch/name)
            if not skill:
                tree = ET.parse(scratch/name)
                for key in ("agent", "agent_version", "llm_provider", "llm_model", "skill_version"):
                    tree.getroot().set(key, "unknown")
                tree.write(scratch/name, encoding="utf-8", xml_declaration=True)
        try:
            def run(label, argv, cwd=scratch, allowed=(0,)):
                return command(label, argv, cwd, env, report, evidence, allowed)

            require(run("client", [cli, "--version"]).strip() == "teaql 2.0.14", "Requires cargo-teaql 2.0.14")
            report["client"] = "2.0.14"
            report["deployed_components"] = run("deployed-components", [cli, "version"])
            catalog = run("services", [cli, "services"])
            require("python-app-console" in catalog, "Public service must advertise python-app-console")

            def teaql(label, model, target, extra=(), allowed=(0,)):
                if skill:
                    run("stamp-"+label, [sys.executable, str(Path(skill)/"scripts/model_provenance.py"),
                                        "stamp", "--input", str(model)])
                return run(label, [cli, "--endpoint-prefix", options.endpoint_prefix,
                                   "--input", str(model), target, *extra], allowed=allowed)

            invalid = teaql("invalid-model", scratch/"model-invalid-constant.xml", "evaluate", allowed=(0, 1))
            invalid_counts = counts(invalid)
            require(invalid_counts["errors"] > 0 and "KSML-CONSTANT-008" in invalid,
                    "The incomplete constant negative fixture must be rejected")
            report["invalid_model"] = {**invalid_counts, "expected_rejection": "KSML-CONSTANT-008"}
            evaluation = teaql("evaluate", scratch/"model.xml", "evaluate")
            report["evaluation"] = counts(evaluation)
            require(not any(report["evaluation"].values()), "Repair the complete model before generation")
            report["submitted_model_sha256"] = sha(scratch/"model.xml")
            print("Model Ready — 0 errors, 0 warnings, 0 suggestions", flush=True)
            app = scratch/"python-app-console"
            teaql("generate", scratch/"model.xml", "python-app-console", ("--output", str(app)))
            for guide in ("AGENTS.md", "README.md", "pyproject.toml"):
                require((app/guide).is_file(), "Missing generated application "+guide)
                report.setdefault("generated_instructions", {})[guide] = (app/guide).read_text()
            original = {str(p.relative_to(app)): sha(p) for p in app.rglob("*") if p.is_file()}
            for action in ASSIST:
                teaql("assist-"+action.replace("/", "-").replace(".", "-"), scratch/"model.xml", "python-assist-"+action)
            environment = scratch/"venv"
            run("venv", [sys.executable, "-m", "venv", str(environment)])
            python = str(environment/("Scripts/python.exe" if os.name == "nt" else "bin/python"))
            run("install", [python, "-m", "pip", "install", "--disable-pip-version-check",
                "--index-url", "https://pypi.org/simple", "-c", str(CASE/"dependencies.txt"),
                str(app), "-r", str(CASE/"test-dependencies.txt")], cwd=app)
            resolved = run("resolved-dependencies", [python, "-m", "pip", "freeze"])
            report["resolved_dependencies"] = resolved.splitlines()
            runtime = run("runtime-origin", [python, "-c",
                "import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"])
            report["runtime"] = json.loads(runtime)
            require(report["runtime"] == {"version": "0.7.0", "direct_url": None}, "A pinned public runtime is required")
            run("compile", [python, "-m", "py_compile", str(CASE/"school_app.py"), str(CASE/"test_school.py")])
            env["TEAQL_DATABASE_CONNECTION_STRING"] = str(evidence/"school.sqlite")
            run("console-startup", [python, "-m", "app.main"], cwd=app)
            junit = evidence/"junit.xml"
            output = run("business-tests", [python, "-m", "pytest", str(CASE/"test_school.py"), "-q",
                                           "--junitxml", str(junit), "-o", "cache_dir="+str(scratch/"pytest-cache")])
            suites = ET.parse(junit).getroot()
            tests = suites.findall(".//testcase")
            require(len(tests) == 7 and not suites.findall(".//failure") and not suites.findall(".//error")
                    and not suites.findall(".//skipped"), "All seven business tests must run and pass")
            report["tests"] = {"passed": len(tests), "failed": 0, "skipped": 0,
                               "names": [test.get("name") for test in tests]}
            report["captures"] = {p.name: json.loads(p.read_text()) for p in sorted(evidence.glob("capture-*.json"))}
            report["independent_sql"] = json.loads((evidence/"independent-sql.json").read_text())
            report["database_sha256"] = {p.name: sha(p) for p in evidence.glob("*.sqlite")}
            changed = [name for name, digest in original.items()
                       if not (app/name).is_file() or sha(app/name) != digest]
            require(not changed, "Generated files changed: "+str(changed))
            report["generated_files_unchanged"] = len(original)
            report["policy_warning"] = "MUTATION-POLICY-001 generated_default warnings are retained; no production-policy approval claimed"
        finally:
            report["scratch_bytes_before_cleanup"] = sum(p.stat().st_size for p in scratch.rglob("*") if p.is_file())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=CASE/"verification.local.json")
    parser.add_argument("--skill-dir", type=Path)
    parser.add_argument("--endpoint-prefix", default="https://api.teaql.io/latest/")
    options = parser.parse_args()
    options.report = options.report.resolve()
    if options.report.exists():
        parser.error("Report already exists; select a new path to retain earlier receipts")
    evidence = options.report.with_suffix(".evidence")
    if evidence.exists():
        parser.error("Evidence path already exists; choose a new report name")
    evidence.mkdir(parents=True)
    report = {"observed_at": datetime.now(timezone.utc).isoformat(), "status": "FAIL",
              "scope": "Public Python 0.7.0 / Linux / file SQLite School quick start", "commands": []}
    try:
        verify(options, report, evidence)
        report["status"] = "PASS"
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        report["error"] = str(error)
        print(str(error), file=sys.stderr)
    finally:
        if "_scratch" in report:
            report["scratch_removed"] = not Path(report.pop("_scratch")).exists()
        report["evidence_directory"] = str(evidence)
        options.report.write_text(json.dumps(report, indent=2)+"\n")
        print(json.dumps({"status": report["status"], "report": str(options.report),
                          "scratch_removed": report.get("scratch_removed")}), flush=True)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
