#!/usr/bin/env python3
"""Generate, install and verify this standalone case in owned scratch space."""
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
SOURCE = CASE


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def directory_bytes(root):
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())


def command(label, argv, cwd, records, env):
    result = subprocess.run(argv, cwd=cwd, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    records.append({"step": label, "exit_code": result.returncode})
    if result.returncode:
        raise RuntimeError(f"{label} failed ({result.returncode}):\n{result.stdout[-10000:]}")
    print(f"PASS {label}", flush=True)
    return result.stdout


def generated_fingerprint(app):
    # Hash bytes without using generated source for API discovery.
    return {str(p.relative_to(app)): sha(p) for p in app.rglob("*") if p.is_file()}


def verify_generated_files(app, original):
    changed = [name for name, digest in original.items()
               if not (app / name).is_file() or sha(app / name) != digest]
    if changed:
        raise RuntimeError(f"Generated files changed: {changed}")


def run(args, report):
    env = {**os.environ, "TEAQL_TELEMETRY_ENABLED": "false"}
    records = report["commands"]
    cli = os.environ.get("TEAQL_CLI", "cargo-teaql")
    version = command("client-version", [cli, "--version"], CASE, records, env).strip()
    if version != "teaql 2.0.14":
        raise RuntimeError(f"This example requires cargo-teaql 2.0.14; got {version}")
    report.update({"case_id": "001-parent-confirmed-rsvp",
                   "runner_sha256": sha(Path(__file__).resolve()),
                   "endpoint_prefix": args.endpoint_prefix,
                   "cli": version, "python": sys.version.split()[0],
                   "model_source_sha256": sha(SOURCE / "model.xml"),
                   "source_sha256": {name: sha(SOURCE / name) for name in
                                     ("rsvp_service.py", "example.py", "dependencies.txt")}})
    skill = os.environ.get("TEAQL_SKILL_DIR")
    with tempfile.TemporaryDirectory(prefix="teaql-parent-rsvp-") as scratch:
        root = Path(scratch)
        report["_scratch_path"] = str(root)
        if args.report and (args.report.resolve() == root or root in args.report.resolve().parents):
            raise RuntimeError("the durable report must be outside scratch space")
        model = root / "model.xml"
        shutil.copyfile(SOURCE / "model.xml", model)
        if not skill:
            tree = ET.parse(model)
            for field in ("agent", "agent_version", "llm_provider", "llm_model", "skill_version"):
                tree.getroot().set(field, "unknown")
            tree.write(model, encoding="utf-8", xml_declaration=True)

        def teaql(label, target, extra=()):
            if skill:
                command("stamp-" + label,
                        [sys.executable, str(Path(skill) / "scripts/model_provenance.py"),
                         "stamp", "--input", str(model)], root, records, env)
            command("client-version-" + label, [cli, "--version"], root, records, env)
            return command(label, [cli, "--endpoint-prefix", args.endpoint_prefix,
                                   "--input", str(model), target, *extra], root, records, env)

        try:
            evaluation = teaql("evaluate", "evaluate")
            counts = {}
            for name in ("Errors", "Warnings", "Suggestions"):
                match = re.search(rf"\*\*{name}\*\*:\s*(\d+)", evaluation)
                if match is None:
                    raise RuntimeError("unrecognized evaluation report")
                counts[name.lower()] = int(match.group(1))
            report["evaluation"] = counts
            if any(counts.values()):
                raise RuntimeError(f"The model did not pass the generation gate: {counts}")
            print("Model Ready — evaluation: 0 errors, 0 warnings, 0 suggestions", flush=True)
            report["evaluated_model_sha256"] = sha(model)
            app = root / "python-web-fastapi"
            teaql("generate", "python-web-fastapi", ("--output", str(app)))
            if not (app / "AGENTS.md").is_file():
                raise RuntimeError("the generated application guide is missing")
            original = generated_fingerprint(app)
            for source, destination in (("rsvp_service.py", "rsvp_service.py"),
                                        ("example.py", "rsvp_example.py")):
                shutil.copyfile(SOURCE / source, app / destination)
            venv = root / "venv"
            command("venv", [sys.executable, "-m", "venv", str(venv)], root, records, env)
            python = str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
            command("install", [python, "-m", "pip", "install", "--disable-pip-version-check",
                                "-c", str(SOURCE / "dependencies.txt"), str(app)], app, records, env)
            command("compile", [python, "-m", "compileall", "-q", "app",
                                "rsvp_service.py", "rsvp_example.py"], app, records, env)
            output = command("sqlite-scenarios", [python, "rsvp_example.py"], app, records, env)
            count = re.search(r"Ran (\d+) tests in", output)
            if count is None or int(count.group(1)) != 10 or not re.search(r"^OK$", output, re.M):
                raise RuntimeError("the ten required SQLite scenarios did not all pass")
            report["tests"] = {"passed": int(count.group(1)), "failed": 0,
                               "names": re.findall(r"^test_\w+", output, re.M)}
            report["runtime"] = command("runtime-version", [python, "-c",
                "from importlib.metadata import version; print(version('teaql'))"], app, records, env).strip()
            verify_generated_files(app, original)
            report["generated_files_unchanged"] = len(original)
            report["warnings"] = sorted(set(re.findall(r"code=(MUTATION-POLICY-\d+)", output)))
        finally:
            report["scratch_bytes_before_cleanup"] = directory_bytes(root)
    report["scratch_removed"] = not root.exists()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint-prefix", default="https://api.teaql.io/latest/")
    parser.add_argument("--report", type=Path, help="Write a compact JSON receipt outside scratch space")
    args = parser.parse_args()
    if args.report and args.report.exists():
        parser.error("report already exists; choose a new path to preserve recorded results")
    report = {"observed_at": datetime.now(timezone.utc).isoformat(), "status": "FAIL",
              "scope": "Python generated application; file SQLite; RSVP preparation only",
              "commands": []}
    try:
        run(args, report)
        report["status"] = "PASS"
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        report["error"] = str(error)
        print(str(error), file=sys.stderr)
    finally:
        if "_scratch_path" in report:
            report["scratch_removed"] = not Path(report.pop("_scratch_path")).exists()
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            with args.report.open("x", encoding="utf-8") as output:
                output.write(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
