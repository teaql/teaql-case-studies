#!/usr/bin/env python3
"""Aggregate the real read-only TFP application gates; no mutation qualification."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
from java_source_support import clean_env, require, run, sha, write_json
from probe_java_school_tfp import SOURCES as PROBE_SOURCES
CASE=Path(__file__).resolve().parent
SOURCES=sorted(set(PROBE_SOURCES)|{'model.xml','verify_java_school_tfp.py'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','maven','cache','java-home','report']:
        parser.add_argument('--'+key,type=Path,required=True)
    o=parser.parse_args();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists():parser.error('Preserve earlier verification')
    evidence.mkdir(parents=True,mode=0o700)
    report={'status':'FAIL','profile':'java-python-tfp-read-only','date':datetime.now(timezone.utc).date().isoformat(),
        'runtime_origin':'release','profile_model':'model.xml','model_source_sha256':sha(CASE/'model.xml'),
        'source_sha256':{n:sha(CASE/n) for n in SOURCES},'commands':[],
        'host':{'system':platform.system(),'machine':platform.machine()}}
    try:
        args=[sys.executable,CASE/'probe_java_school_tfp.py']
        for key in ['discovery','skill_dir','maven','cache','java_home']:
            args.extend(['--'+key.replace('_','-'),getattr(o,key).resolve()])
        native=evidence/'native.json'
        run(report,evidence,'public-tfp-task',[*args,'--report',native],CASE,clean_env(o.java_home))
        value=json.loads(native.read_text())
        require(value['status']=='PASS_CLIENT_ENDPOINT_SQLITE_READ_ONLY' and value['scratch_removed']
            and value['generated_library_unchanged'] and value['current_host_matches_all_model_operations']
            and value['final_native_builds_offline'] and value['private_credentials_absent_from_captured_output']
            and value['server_original_exit_code']==0 and value['independent_sql_processes']==4,
            'All actual client/server/SQL/release/source/lifecycle gates required')
        require([value[k] for k in ['actual_http_scenarios','positive_client_queries','denied_http_requests']]==[24,7,17], 'All actual HTTP scenarios required')
        require(value['python_release_files']['status']=='PASS','Installed Python framework bytes required')
        require(report['source_sha256']=={n:sha(CASE/n) for n in SOURCES},'Source drift')
        for key in ['scope','published_java_version','published_python_version','published_runtime_artifacts',
            'provider_packages','python_release_files','generated_sdk_files','generated_library_unchanged',
            'fresh_model_operations','current_host_matches_all_model_operations','actual_http_scenarios',
            'positive_client_queries','denied_http_requests','independent_sql_processes','client_checks',
            'server_observations','database_sha256','private_credentials_absent_from_captured_output',
            'final_native_builds_offline','server_original_exit_code']:
            report[key]=value[key]
        report.update(status='PASS',native_receipt_sha256=sha(native),native_scratch_removed=True,
            native_logical_bytes_removed=value['scratch_logical_bytes_before_cleanup'],
            model_uuid='614def4b-0bc2-4a39-b74d-b35ce7a9b2b2')
    except Exception as error:report['error']=str(error)
    finally:
        write_json(o.report,report);print(json.dumps({k:report.get(k) for k in ['status','profile','error']}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':sys.exit(main())
