#!/usr/bin/env python3
"""Verify an audited edit and unchanged application across additive regeneration."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from verify import ASSIST, CASE, command, counts, require, sha


def verify(options, report, evidence):
    require(shutil.disk_usage(evidence).free >= 2*1024**3, "Need 2 GiB free")
    env = {**os.environ, "TEAQL_TELEMETRY_ENABLED": "false", "PIP_INDEX_URL": "https://pypi.org/simple",
           "PIP_EXTRA_INDEX_URL": "", "PIP_CONFIG_FILE": os.devnull, "PYTHONNOUSERSITE": "1"}
    for key in ("PYTHONPATH", "PYTHONHOME", "PIP_FIND_LINKS"):
        env.pop(key, None)
    skill = options.skill_dir or os.environ.get("TEAQL_SKILL_DIR")
    cli = os.environ.get("TEAQL_CLI", "cargo-teaql")
    sources = ("school_app.py", "school_edit.py", "verify_growth.py", "school-fixture.json", "dependencies.txt")
    report.update({"case_id": CASE.name, "python": sys.version.split()[0],
                   "source_sha256": {name: sha(CASE/name) for name in sources},
                   "model_source_sha256": sha(CASE/"model.xml"), "profiles": []})
    with tempfile.TemporaryDirectory(prefix="teaql-school-growth-") as own:
        scratch = Path(own);report["_scratch"] = own
        def run(label, argv, cwd=scratch):
            return command(label, [str(v) for v in argv], cwd, env, report, evidence)
        require(run("client", [cli,"--version"]).strip() == "teaql 2.0.14", "Use pinned client")
        report["deployed_components"] = run("deployed-components", [cli,"version"])
        for index, profile in enumerate(("baseline", "regenerated")):
            model = scratch/(profile+".xml");tree = ET.parse(CASE/"model.xml")
            if profile == "regenerated":
                tree.getroot().set("version", "1.0.1")
                tree.getroot().find("school").set("website", "https://school.example.org?")
            if not skill:
                for key in ("agent", "agent_version", "llm_provider", "llm_model", "skill_version"):
                    tree.getroot().set(key, "unknown")
            tree.write(model, encoding="utf-8", xml_declaration=True)
            def teaql(label, action, extra=()):
                if skill:
                    run(profile+"-stamp-"+label, [sys.executable, Path(skill)/"scripts/model_provenance.py", "stamp", "--input", model])
                return run(profile+"-"+label, [cli,"--input",model,action,*extra])
            evaluation = counts(teaql("evaluate", "evaluate"))
            require(not any(evaluation.values()), "Repair the model before generation")
            app = scratch/profile
            teaql("generate", "python-app-console", ("--output",app))
            instructions = {name: (app/name).read_text() for name in ("AGENTS.md","README.md","pyproject.toml")}
            original = {str(p.relative_to(app)): sha(p) for p in app.rglob("*") if p.is_file()}
            for action in ASSIST:
                teaql("assist-"+action.replace("/","-").replace(".","-"), "python-assist-"+action)
            environment = scratch/(profile+"-venv");run(profile+"-venv", [sys.executable,"-m","venv",environment])
            python = environment/"bin/python"
            run(profile+"-install", [python,"-m","pip","install","--disable-pip-version-check","--index-url","https://pypi.org/simple","-c",CASE/"dependencies.txt",app])
            origin = json.loads(run(profile+"-runtime-origin",[python,"-c","import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
            require(origin == {"version":"0.7.0","direct_url":None}, "Only public runtime qualifies")
            run(profile+"-compile", [python,"-m","py_compile",CASE/"school_app.py",CASE/"school_edit.py"])
            db = evidence/(profile+".sqlite");captures = []
            for phase in ("create","update","read","reject","missing"):
                script = "school_app.py" if phase == "create" else "school_edit.py"
                output = run(profile+"-"+phase,[python,*(["-O"] if phase == "read" else []),CASE/script,"--database",db,"--phase",phase])
                results = [json.loads(line) for line in output.splitlines() if line.startswith('{"committed_audits":')]
                require(len(results) == 1 and results[0].get("status") == "PASS", "Require one actual business-result JSON, separate from runtime diagnostics")
                captures.append(results[0])
            fixture=json.loads((CASE/"school-fixture.json").read_text())
            with sqlite3.connect(db) as connection:
                rows=connection.execute("SELECT id,name,address,student_capacity,version FROM school_data").fetchall()
                require(rows == [(1,fixture["name"],fixture["updated_address"],fixture["student_capacity"],2)],"Independent updated stored state must match")
                website=connection.execute("SELECT website FROM school_data").fetchall() if index else None
                if index:require(website == [(None,)], "Regenerated optional field must exist as SQL NULL")
            require(all((app/name).is_file() and sha(app/name)==value for name,value in original.items()),"Generated files changed")
            require(all(sha(CASE/name)==report["source_sha256"][name] for name in sources),"Application source changed during regeneration")
            shutil.copyfile(model,evidence/(profile+"-model.xml"))
            report["profiles"].append({"name":profile,"evaluation":evaluation,"submitted_model_sha256":sha(model),"runtime":origin,
                "generated_instructions":instructions,"generated_files":original,"generated_files_unchanged":len(original),"captures":captures,
                "independent_sql":rows,"new_website":website,"database_sha256":sha(db)})
        first,second=report["profiles"]
        changed=sorted(name for name,value in second["generated_files"].items() if first["generated_files"].get(name)!=value)
        require(changed,"Additive model regeneration must change generated output")
        report["regeneration"]={"model_uuid_preserved":ET.parse(evidence/"baseline-model.xml").getroot().get("model_uuid")==ET.parse(evidence/"regenerated-model.xml").getroot().get("model_uuid"),
            "changed_generated_files":changed,"application_files_unchanged":list(sources),"schema_migration_claimed":False,
            "fresh_databases":True,"added_field":"school.website"}
        require(report["regeneration"]["model_uuid_preserved"], "Regeneration preserves model identity")
        report["scratch_bytes_before_cleanup"] = sum(p.stat().st_size for p in scratch.rglob("*") if p.is_file())


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--report",type=Path,required=True);parser.add_argument("--skill-dir",type=Path);options=parser.parse_args()
    options.report=options.report.resolve();evidence=options.report.with_suffix(".evidence")
    if options.report.exists() or evidence.exists():parser.error("Choose a fresh report/evidence path")
    evidence.mkdir(parents=True);report={"status":"FAIL","observed_at":datetime.now(timezone.utc).isoformat(),"scope":"Published Python 0.7.0 / Linux / SQLite audited edit and additive regeneration; fresh databases", "commands":[]}
    try:
        verify(options,report,evidence);report["status"]="PASS"
    except (OSError,RuntimeError,subprocess.TimeoutExpired,json.JSONDecodeError) as error:
        report["error"]=str(error);print(str(error),file=sys.stderr)
    finally:
        if "_scratch" in report:report["scratch_removed"]=not Path(report.pop("_scratch")).exists()
        if not report.get("scratch_removed"):report["status"]="FAIL"
        options.report.write_text(json.dumps(report,indent=2)+"\n");print(json.dumps({"status":report["status"],"report":str(options.report),"scratch_removed":report.get("scratch_removed")}),flush=True)
    return 0 if report["status"]=="PASS" else 1

if __name__=="__main__":raise SystemExit(main())
