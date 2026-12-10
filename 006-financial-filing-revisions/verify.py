#!/usr/bin/env python3
"""Evaluate, generate and verify the published Python/SQLite case in disposable space."""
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
import xml.etree.ElementTree as ET

CASE = Path(__file__).resolve().parent
SOURCES = ("filing_service.py", "history_store.py", "example.py", "demo.py",
           "fixtures.json", "dependencies.txt")
ASSIST = ("write/source_document", "write/financial_filing", "query/filing_workspace",
          "query/financial_filing", "query/financial_filing.id",
          "query/financial_filing.filing_workspace", "query/source_document",
          "query/source_document.id", "query/source_document.filing_workspace",
          "expression/financial_filing", "expression/source_document",
          "runtime-custom/financial_filing", "ensure-schema/financial_filing")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def command(label, argv, cwd, report, env):
    result = subprocess.run(argv, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=600)
    report["commands"].append({"step": label, "exit_code": result.returncode,
                                "output_sha256": hashlib.sha256(result.stdout.encode()).hexdigest()})
    if result.returncode:
        raise RuntimeError(f"{label} failed ({result.returncode}):\n{result.stdout[-12000:]}")
    print("PASS " + label, flush=True)
    return result.stdout


def run(args, report):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.update(TEAQL_TELEMETRY_ENABLED="false", TEAQL_AUDIT="_silent",
               TEAQL_SQL="_silent", TEAQL_TOOL="_silent", TEAQL_SINK="_stdout")
    cli = os.environ.get("TEAQL_CLI", "cargo-teaql")
    skill = os.environ.get("TEAQL_SKILL_DIR")
    report.update(case_id=CASE.name, runner_sha256=sha(__file__), python=sys.version.split()[0],
                  model_source_sha256=sha(CASE / "model.xml"), endpoint_prefix=args.endpoint_prefix,
                  source_sha256={name: sha(CASE / name) for name in SOURCES})
    free = shutil.disk_usage(tempfile.gettempdir()).free
    report["free_bytes_before_run"] = free
    if free < 256 * 1024 * 1024:
        raise RuntimeError("At least 256 MiB free space is required")
    with tempfile.TemporaryDirectory(prefix="teaql-filing-case-") as scratch:
        root = Path(scratch)
        report["_scratch_path"] = str(root)
        if args.report and (args.report.resolve() == root or root in args.report.resolve().parents):
            raise RuntimeError("The durable report must be outside disposable scratch space")
        model = root / "model.xml"
        shutil.copyfile(CASE / "model.xml", model)
        if not skill:
            tree = ET.parse(model)
            for key in ("agent", "agent_version", "llm_provider", "llm_model", "skill_version"):
                tree.getroot().set(key, "unknown")
            tree.write(model, encoding="utf-8", xml_declaration=True)

        def teaql(label, target, extra=()):
            if skill:
                command("stamp-" + label, [sys.executable,
                    str(Path(skill) / "scripts/model_provenance.py"), "stamp", "--input", str(model)],
                    root, report, env)
            version = command("version-" + label, [cli, "--version"], root, report, env).strip()
            if version != "teaql 2.0.14":
                raise RuntimeError("Required cargo-teaql 2.0.14; got " + version)
            report["cli"] = version
            return command(label, [cli, "--endpoint-prefix", args.endpoint_prefix,
                "--input", str(model), target, *extra], root, report, env)

        try:
            evaluation = teaql("evaluate", "evaluate")
            counts = {name.lower(): int(re.search(r"\*\*" + name + r"\*\*:\s*(\d+)", evaluation)[1])
                      for name in ("Errors", "Warnings", "Suggestions")}
            report["evaluation"] = counts
            if any(counts.values()):
                raise RuntimeError("Model is not clean: " + str(counts))
            report["evaluated_model_sha256"] = sha(model)
            print("Model Ready — 0 errors, 0 warnings, 0 suggestions", flush=True)
            app = root / "python-web-fastapi"
            teaql("generate", "python-web-fastapi", ("--output", str(app)))
            if not (app / "AGENTS.md").is_file():
                raise RuntimeError("Missing generated application AGENTS.md")
            report["generated_guide_sha256"] = sha(app / "AGENTS.md")
            original = {str(p.relative_to(app)): sha(p) for p in app.rglob("*") if p.is_file()}
            for target in ASSIST:
                teaql("assist-" + target.replace("/", "-"), "python-assist-" + target)
            for name in SOURCES:
                if name.endswith((".py", ".json")):
                    shutil.copyfile(CASE / name, app / name)
            verify_application(app, root, original, report, env)
        finally:
            report["scratch_bytes_before_cleanup"] = sum(
                p.stat().st_size for p in root.rglob("*") if p.is_file())
    report["scratch_removed"] = not root.exists()


def verify_application(app, root, original, report, env):
    venv = root / "venv"
    command("venv", [sys.executable, "-m", "venv", str(venv)], root, report, env)
    python = str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    install_report = root / "install.json"
    command("install-published", [python, "-m", "pip", "install", "--disable-pip-version-check",
        "--report", str(install_report), "-c", str(CASE / "dependencies.txt"),
        str(app), "pytest==9.0.2"], app, report, env)
    installed = json.loads(install_report.read_text())["install"]
    runtime = next(p for p in installed if p["metadata"]["name"].lower() == "teaql")
    if runtime["is_direct"] or runtime["metadata"]["version"] != "0.7.0":
        raise RuntimeError("The runtime must be the published teaql 0.7.0 package")
    report["runtime"] = {"package": "teaql", "version": "0.7.0",
                          "artifact": runtime["download_info"]}
    report["resolved_packages"] = sorted(
        p["metadata"]["name"] + "==" + p["metadata"]["version"] for p in installed)
    files = [name for name in SOURCES if name.endswith(".py")]
    command("compile", [python, "-m", "compileall", "-q", "app", *files], app, report, env)
    junit = root / "pytest.xml"
    command("native-scenarios", [python, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        "example.py", "--junitxml=" + str(junit)], app, report, env)
    suites = ET.parse(junit).getroot().findall("testsuite")
    tests = [t for suite in suites for t in suite.findall("testcase")]
    if len(tests) != 13 or any(t.find(tag) is not None for t in tests for tag in ("failure", "error", "skipped")):
        raise RuntimeError("All thirteen scenarios must execute and pass")
    report["tests"] = {"passed": len(tests), "failed": 0, "names": [t.get("name") for t in tests]}
    base = [python, "demo.py", "--database", str(root / "filings.sqlite"),
            "--history", str(root / "history.sqlite")]
    created = json.loads(command("demo-write", [*base, "--initialize"], app, report, env).splitlines()[-1])
    read = json.loads(command("demo-fresh-process-read", base, app, report, env).splitlines()[-1])
    if created != read or len(read["revisions"]) != 3:
        raise RuntimeError("The separate process must read the same three revisions")
    report["demonstration"] = read
    changed = [name for name, expected in original.items() if not (app / name).is_file() or sha(app / name) != expected]
    if changed:
        raise RuntimeError("Generated files were edited: " + str(changed))
    report["generated_files_unchanged"] = len(original)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint-prefix", default="https://api.teaql.io/latest/")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report and args.report.exists():
        parser.error("Choose a new report path; historical evidence is never overwritten")
    report = {"observed_at": datetime.now(timezone.utc).isoformat(), "status": "FAIL",
              "scope": "Published Python 0.7.0; SQLite; application revision envelopes and synchronous safe-event subscriber",
              "commands": []}
    try:
        run(args, report)
        report["status"] = "PASS"
    except Exception as error:
        report["error"] = str(error)
        print(str(error), file=sys.stderr)
    finally:
        if "_scratch_path" in report:
            report["scratch_removed"] = not Path(report.pop("_scratch_path")).exists()
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            with args.report.open("x") as output:
                output.write(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
