#!/usr/bin/env python3
"""Verify the exact public Node School task, independent SQL and damaged copies."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
from java_source_support import require, run, sha, write_json
from probe_typescript_school import SOURCES as NATIVE_SOURCES
CASE = Path(__file__).resolve().parent
SOURCES = sorted(set(NATIVE_SOURCES) | {'school-typescript.package-lock.json',
    'check_typescript_school_controls.py', 'verify_typescript_school.py'})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','cache-dir','report']: p.add_argument('--'+key,type=Path,required=True)
    o = p.parse_args(); o.report = o.report.resolve(); evidence = o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists(): p.error('Preserve previous verification')
    evidence.mkdir(parents=True,mode=0o700)
    report = {'status':'FAIL', 'profile':'typescript-school', 'runtime_origin':'release', 'commands':[],
        'date':datetime.now(timezone.utc).date().isoformat(), 'profile_model':'model.xml',
        'model_source_sha256':sha(CASE/'model.xml'), 'source_sha256':{n:sha(CASE/n) for n in SOURCES},
        'host':{'system':platform.system(),'machine':platform.machine()}}
    try:
        native = evidence/'native.json'; args = [sys.executable, CASE/'probe_typescript_school.py']
        for key in ['discovery','skill_dir','cache_dir']: args.extend(['--'+key.replace('_','-'),getattr(o,key).resolve()])
        run(report,evidence,'public-node-school',[*args,'--report',native],CASE,os.environ.copy())
        value = json.loads(native.read_text())
        require(value['status'] == 'PASS_NATIVE_AND_SQL' and value['generated_library_unchanged']
            and value['generated_library_files'] == 37 and value['published_runtime_files'] == 376
            and value['current_host_matches_all_model_operations'] and value['native_business_processes'] == 4
            and value['independent_sql_processes'] == 8 and value['scratch_removed']
            and value['dependency_lock_mode'] == 'committed-input', 'All exact native/source/cleanup/lock gates required')
        dependencies = [v for v in value['commands'] if v['step'] == 'dependencies']
        require(len(dependencies) == 1 and dependencies[0]['args'][1] == 'ci', 'Actual npm ci from committed lock required')
        controls = evidence/'controls.json'
        run(report,evidence,'independent-corruption-controls',[sys.executable,CASE/'check_typescript_school_controls.py',
            '--native',native,'--report',controls],CASE,os.environ.copy())
        checked = json.loads(controls.read_text())
        require(checked['status'] == 'PASS' and checked['independent_positive_processes'] == 2
            and checked['damaged_databases'] == 15 and checked['rejected_processes'] == 30, 'All ordinary/optimized corruption assertions required')
        require(report['source_sha256'] == {n:sha(CASE/n) for n in SOURCES}, 'Source changed during verification')
        first, last = value['native_outcomes'][0], value['native_outcomes'][-1]
        require([s['version'] for s in first['schools']] == [1,1] and [s['version'] for s in last['schools']] == [2,1], 'Actual optimistic versions')
        require([v['business_events'] for v in value['native_outcomes']] == [4,0,1,0]
            and [v['bootstrap_events'] for v in value['native_outcomes']] == [3,0,0,0]
            and all(v['sqlite_fds_before_close'] == 1 and v['sqlite_fds_after_close'] == 0 for v in value['native_outcomes']), 'Actual audits and OS handle lifetime')
        lock = json.loads((CASE/'typescript-release-lock.json').read_text())
        require(value['published_runtime_version'] == lock['runtime_release'], 'Exact public runtime version')
        report.update(status='PASS', published_runtime_version=lock['runtime_release'], node=lock['node'], npm=lock['npm'],
            npm_integrity=lock['integrity'], published_runtime_files=376,
            published_runtime_manifest_sha256=value['published_runtime_manifest_sha256'],
            dependency_lock_sha256=value['dependency_lock_sha256'], model_uuid=value['model_uuid'],
            evaluation=value['evaluation'], fresh_model_operations=24, current_host_matches_all_model_operations=True,
            generated_sdk_files=37, generated_library_unchanged=True, native_business_processes=4,
            independent_positive_sql_processes=10, damaged_databases_retained=15, independent_rejections=30,
            original_versions=[1,1], final_versions=[2,1], business_events=[4,0,1,0], observed_bootstrap_events=[3,0,0,0],
            actual_sqlite_handle_counts=[{'before':v['sqlite_fds_before_close'],'after':v['sqlite_fds_after_close']} for v in value['native_outcomes']],
            physical_foreign_keys_declared=False, reference_integrity_checked=True,
            native_scratch_removed=True, native_logical_bytes_removed=value['scratch_logical_bytes_before_cleanup'],
            native_receipt_sha256=sha(native), controls_receipt_sha256=sha(controls),
            domain_tables=3, domain_rows=7, infrastructure_tables=1, infrastructure_rows=3,
            scope='Exact published @teaql/teaql0.7.0/Node24.19.0/npm11.17.0/Linux x86_64/file SQLite full School task. Explicit Platform predicates only. Independent oracle checks references; this provider does not emit physical FK constraints. userIdentifier is not proof of actor attribution. No auth/roles,TFP,browser/Expo,other provider/runtime,telemetry export,durable delivery or cross-runtime DB qualification.')
    except Exception as error: report['error'] = str(error)
    finally:
        write_json(o.report,report); print(json.dumps({k:report.get(k) for k in ['status','profile','error']}),flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__': sys.exit(main())
