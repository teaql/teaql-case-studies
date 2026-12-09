#!/usr/bin/env python3
"""Generate a fresh public School consumer and run its actual local Collector path."""
from datetime import datetime, timezone
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from inspect_telemetry import inspect
from verify import ASSIST, SOURCE_FILES, command, counts, require, sha

CASE = Path(__file__).resolve().parent
IMAGE = "otel/opentelemetry-collector-contrib@sha256:1f2c54a30e713fac6b3ae77a1ec84010c2007e29ced8ec666214fc2f6739c1cc"


def verify(options, report, evidence):
    require(shutil.disk_usage(evidence).free > 2*1024**3, "Need 2 GiB free before native verification")
    env = {**os.environ, "PIP_INDEX_URL": "https://pypi.org/simple", "PIP_EXTRA_INDEX_URL": "",
           "PIP_CONFIG_FILE": os.devnull, "PYTHONNOUSERSITE": "1"}
    for name in ("PYTHONPATH", "PYTHONHOME", "TEAQL_TELEMETRY_ENABLED", "TEAQL_TELEMETRY_SERVICE_NAME", "TEAQL_TELEMETRY_OTLP_ENDPOINT"):
        env.pop(name, None)
    env.pop("PIP_FIND_LINKS", None)
    cli = os.environ.get("TEAQL_CLI", "cargo-teaql")
    skill = options.skill_dir or os.environ.get("TEAQL_SKILL_DIR")
    sources = (*SOURCE_FILES, "verify.py", "school_telemetry.py", "verify_telemetry.py",
               "collector.yaml", "inspect_telemetry.py", "telemetry-source-provenance.json", "telemetry-dependencies.txt")
    report.update({"case_id": CASE.name, "python": sys.version.split()[0], "model_source_sha256": sha(CASE/"model.xml"),
                   "source_sha256": {name: sha(CASE/name) for name in sources}, "collector_image": IMAGE})
    container = None
    with tempfile.TemporaryDirectory(prefix="teaql-school-telemetry-") as owned:
        scratch = Path(owned);report["_scratch"] = str(scratch)
        def run(label, argv, cwd=scratch, process_env=None, allowed=(0,)):
            return command(label, argv, cwd, process_env or env, report, evidence, allowed)
        try:
            model = scratch/"model.xml";shutil.copyfile(CASE/"model.xml", model)
            if not skill:
                tree=ET.parse(model)
                for key in ("agent", "agent_version", "llm_provider", "llm_model", "skill_version"):
                    tree.getroot().set(key, "unknown")
                tree.write(model,encoding="utf-8",xml_declaration=True)
            require(run("client", [cli, "--version"]).strip() == "teaql 2.0.14", "Requires cargo-teaql 2.0.14")
            def teaql(label, target, extra=()):
                if skill:
                    run("stamp-"+label, [sys.executable, str(Path(skill)/"scripts/model_provenance.py"), "stamp", "--input", str(model)])
                return run(label, [cli, "--input", str(model), target, *extra])
            report["deployed_components"] = run("deployed-components", [cli, "version"])
            evaluation = teaql("evaluate", "evaluate");report["evaluation"] = counts(evaluation)
            require(not any(report["evaluation"].values()), "Model must pass before generation")
            report["evaluated_model_sha256"] = sha(model)
            app = scratch/"python-app-console";teaql("generate", "python-app-console", ("--output", str(app)))
            for name in ("AGENTS.md", "README.md", "STANDARD_TELEMETRY.md"):
                require((app/name).is_file(), "Missing generated application guidance")
                report.setdefault("generated_instructions", {})[name] = (app/name).read_text()
            original = {str(p.relative_to(app)): sha(p) for p in app.rglob("*") if p.is_file()}
            for action in ASSIST:
                teaql("assist-"+action.replace("/", "-").replace(".", "-"), "python-assist-"+action)
            venv = scratch/"venv";run("venv", [sys.executable, "-m", "venv", str(venv)])
            python = str(venv/"bin/python")
            run("install-public-extra", [python, "-m", "pip", "install", "--disable-pip-version-check", "--index-url", "https://pypi.org/simple",
                                        "-c", str(CASE/"dependencies.txt"), "-c", str(CASE/"telemetry-dependencies.txt"), str(app), "teaql[telemetry]==0.7.0"])
            report["resolved_dependencies"] = run("resolved-dependencies", [python, "-m", "pip", "freeze"]).splitlines()
            run("compile", [python, "-m", "py_compile", str(CASE/"school_telemetry.py")])
            capture = evidence/"capture";capture.mkdir()
            identity = "teaql-video-school-"+scratch.name.rsplit("-", 1)[-1]
            container = run("collector-start", ["docker", "run", "-d", "--name", identity, "--label", "teaql.owner=video-production",
                "--user", f"{os.getuid()}:{os.getgid()}", "--memory", "256m", "--cpus", "1", "-p", "127.0.0.1::4318",
                "-v", str((CASE/"collector.yaml").resolve())+":/etc/otelcol-contrib/config.yaml:ro",
                "-v", str(capture.resolve())+":/capture", IMAGE]).strip()
            report["collector_id"] = container
            port_text = run("collector-port", ["docker", "port", container, "4318/tcp"]).strip()
            port = int(port_text.rsplit(":", 1)[-1]);endpoint = f"http://127.0.0.1:{port}"
            deadline = time.monotonic()+30
            while True:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):break
                except OSError:
                    if time.monotonic()>deadline:raise RuntimeError("Owned Collector did not become ready")
                    time.sleep(.2)
            cases=[]
            for name, activation in [("default", {}),
                ("explicit-false", {"TEAQL_TELEMETRY_ENABLED":" false "}),
                ("empty-enabled", {"TEAQL_TELEMETRY_ENABLED":""}),
                ("invalid-enable", {"TEAQL_TELEMETRY_ENABLED":"yes"}),
                ("invalid-service", {"TEAQL_TELEMETRY_ENABLED":"true", "TEAQL_TELEMETRY_SERVICE_NAME":"", "TEAQL_TELEMETRY_OTLP_ENDPOINT":endpoint}),
                ("invalid-endpoint", {"TEAQL_TELEMETRY_ENABLED":"true", "TEAQL_TELEMETRY_SERVICE_NAME":"teaql-case-002-invalid", "TEAQL_TELEMETRY_OTLP_ENDPOINT":"not a URI"}),
                ("enabled", {"TEAQL_TELEMETRY_ENABLED": "true",
                "TEAQL_TELEMETRY_SERVICE_NAME": "teaql-case-002-video", "TEAQL_TELEMETRY_OTLP_ENDPOINT": endpoint}),
                ("unreachable", {"TEAQL_TELEMETRY_ENABLED": "true", "TEAQL_TELEMETRY_SERVICE_NAME": "teaql-case-002-unreachable",
                                  "TEAQL_TELEMETRY_OTLP_ENDPOINT": "http://127.0.0.1:1"})]:
                database=evidence/(name+".sqlite")
                output=run("business-"+name, [python, str(CASE/"school_telemetry.py"), "--database", str(database)], process_env={**env, **activation})
                result=json.loads(output.strip().splitlines()[0]);require(result["status"]=="PASS" and result["reads"]==2, "Business task failed")
                with sqlite3.connect(database) as db:
                    rows=db.execute("SELECT name,address,student_capacity,version FROM school_data").fetchall()
                require(rows==[("Riverside Primary School", "12 River Road, Springfield", 800, 1)], "Independent stored state differs")
                require(result["ordinary_sql_logs"]==0, "Telemetry must not enable ordinary SQL retention")
                if name not in ("enabled","unreachable"):require(not result["sdk_loaded"], "Disabled or invalid activation must remain passive")
                else:require(result["sdk_loaded"], "Enabled extra must load its real SDK")
                cases.append({"name":name,"business":result,"independent_sql":rows,"database_sha256":sha(database)})
            report["cases"]=cases
            run("collector-stop", ["docker", "stop", "--time", "10", container])
            run("collector-logs", ["docker", "logs", container])
            report["received"]=inspect(capture, "teaql-case-002-video")
            report["capture_sha256"]={p.name:sha(p) for p in capture.iterdir() if p.is_file()}
            changed=[name for name,digest in original.items() if not (app/name).is_file() or sha(app/name)!=digest]
            require(not changed,"Generated files changed: "+repr(changed));report["generated_files_unchanged"]=len(original)
        finally:
            if container:
                logs=subprocess.run(["docker","logs",container],capture_output=True,text=True)
                (evidence/"collector-final.log").write_text(logs.stdout+logs.stderr)
                result=subprocess.run(["docker","rm","-f",container],capture_output=True,text=True)
                report["owned_collector_removed"]=result.returncode==0
                if result.returncode:
                    report["cleanup_error"]=result.stderr
            report["scratch_bytes_before_cleanup"]=sum(p.stat().st_size for p in scratch.rglob("*") if p.is_file())


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--report',type=Path,required=True);parser.add_argument('--skill-dir',type=Path)
    options=parser.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():parser.error('Protect earlier receipts; choose a new report name')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Fresh Python 0.7.0 / Linux / SQLite consumer and real local Collector; no other runtime qualification','commands':[]}
    try:
        verify(options,report,evidence)
        require(report.get('owned_collector_removed') is True, 'Owned Collector cleanup must succeed')
        report['status']='PASS'
    except Exception as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'report':str(options.report),'owned_collector_removed':report.get('owned_collector_removed'),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
