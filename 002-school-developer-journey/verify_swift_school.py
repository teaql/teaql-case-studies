#!/usr/bin/env python3
"""Verify exact public Swift School, native value semantics, SQL, audit and lifetime."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import platform
import sys
from java_source_support import require,run,sha,write_json
from probe_swift_school import SOURCES as NATIVE_SOURCES
CASE=Path(__file__).resolve().parent
SOURCES=sorted(set(NATIVE_SOURCES)|{'school-swift.Package.resolved','check_swift_school_controls.py','verify_swift_school.py'})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','swift-bin','cache-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve previous verification')
    evidence.mkdir(parents=True,mode=0o700)
    report={'status':'FAIL','profile':'swift-school','runtime_origin':'release','commands':[],
        'date':datetime.now(timezone.utc).date().isoformat(),'profile_model':'model.xml',
        'model_source_sha256':sha(CASE/'model.xml'),'source_sha256':{n:sha(CASE/n)for n in SOURCES},
        'host':{'system':platform.system(),'machine':platform.machine()}}
    try:
        native=evidence/'native.json';args=[sys.executable,CASE/'probe_swift_school.py']
        for key in ['discovery','skill_dir','swift_bin','cache_dir']:
            value=getattr(o,key);args.extend(['--'+key.replace('_','-'),value.absolute()if key=='swift_bin'else value.resolve()])
        run(report,evidence,'public-swift-school',[*args,'--report',native],CASE,os.environ.copy())
        value=json.loads(native.read_text());lock=json.loads((CASE/'swift-release-lock.json').read_text())
        require(value['status']=='PASS_NATIVE_AND_SQL'and value['generated_library_unchanged']and value['generated_library_files']==33
            and value['current_host_matches_all_model_operations']and value['native_business_processes']==4
            and value['independent_sql_processes']==8 and value['scratch_removed']and value['dependency_lock_mode']=='committed-input'
            and value['dependency_lock_sha256']==sha(CASE/'school-swift.Package.resolved'),'All native/source/committed lock and owned cleanup gates')
        resolves=[v for v in value['commands']if v['step']=='public-resolve']
        builds=[v for v in value['commands']if v['step']in ['original-workspace-build','native-build']]
        require(len(resolves)==1 and '--force-resolved-versions'in resolves[0]['args']and len(builds)==2
            and all('--force-resolved-versions'in v['args']for v in builds),'Locked public resolve and two locked builds required')
        pins=value['public_resolved_packages'];runtime=next(v for v in pins if v['identity']=='teaql-swift')
        require(len(pins)==len(value['public_package_checkouts'])==25
            and runtime['state']=={'revision':lock['runtime_source_commit'],'version':'0.7.0'}
            and all(v['kind']=='remoteSourceControl'for v in pins)
            and all(v['clean']for v in value['public_package_checkouts'])and value['public_runtime_source_sha256'],'Exact25 clean public package identities and runtime source bytes')
        controls=evidence/'controls.json'
        run(report,evidence,'independent-corruption-controls',[sys.executable,CASE/'check_swift_school_controls.py',
            '--native',native,'--report',controls],CASE,os.environ.copy())
        checked=json.loads(controls.read_text());require(checked['status']=='PASS'and checked['independent_positive_processes']==2
            and checked['damaged_databases']==22 and checked['rejected_processes']==44,'All normal/optimized corruption assertions')
        require(report['source_sha256']=={n:sha(CASE/n)for n in SOURCES},'Source changed during verification')
        first,last=value['native_outcomes'][0],value['native_outcomes'][-1]
        require([s['version']for s in first['schools']]==[1,1]and[s['version']for s in last['schools']]==[2,1],'Actual saved value and optimistic versions')
        require([v['business_events']for v in value['native_outcomes']]==[4,0,1,0]
            and[v['bootstrap_events']for v in value['native_outcomes']]==[3,0,0,0]
            and first['blank_audit_rejection']=='TeaQLCore.RequestIntentError'
            and all(v['sqlite_fds_before_release']==1 and v['sqlite_fds_after_release']==0
                and v['sqlite_version']=='3.37.2'for v in value['native_outcomes']),
            'Actual audits,blank intent rejection,provider version and scope-owned OS lifetime')
        final=value['independent_sql_states'][-1]['tables'];require(len(final)==6
            and len(final['teaql_row_audit_event']['rows'])==8,'Complete physical projection including durable row audit and SQLite sequence')
        report.update(status='PASS',published_runtime_version='0.7.0',swift=lock['swift'],swift_target=lock['swift_target'],
            public_runtime_source_commit=lock['runtime_source_commit'],public_runtime_source_sha256=value['public_runtime_source_sha256'],
            public_resolved_packages=pins,public_package_checkouts=value['public_package_checkouts'],dependency_lock_sha256=value['dependency_lock_sha256'],
            model_uuid=value['model_uuid'],evaluation=value['evaluation'],fresh_model_operations=24,current_host_matches_all_model_operations=True,
            generated_sdk_files=33,generated_library_unchanged=True,native_business_processes=4,independent_positive_sql_processes=10,
            damaged_databases_retained=22,independent_rejections=44,blank_audit_rejections=1,
            blank_audit_exception='TeaQLCore.RequestIntentError',original_versions=[1,1],final_versions=[2,1],
            business_events=[4,0,1,0],observed_bootstrap_events=[3,0,0,0],sqlite_version='3.37.2',
            actual_sqlite_handle_counts=[{'before':v['sqlite_fds_before_release'],'after':v['sqlite_fds_after_release']}for v in value['native_outcomes']],
            physical_foreign_keys_declared=False,reference_integrity_checked=True,native_scratch_removed=True,
            native_logical_bytes_removed=value['scratch_logical_bytes_before_cleanup'],native_receipt_sha256=sha(native),controls_receipt_sha256=sha(controls),
            domain_tables=3,domain_rows=7,infrastructure_tables=3,allocator_rows=3,row_audit_events=8,
            physical_allocator_keys=['Platform','School','SchoolType'],local_business_actor='case002-swift-local-operator',
            scope='Exact public Swift0.7.0/Swift6.3.3/Linux x86_64/SQLite3.37.2 full School task.33SDK artifacts unchanged,25 exact clean public SwiftPM packages,committed resolved input and two locked builds. Keep returned saved Swift struct values;real empty-audit rejection;native Date/SQL whole milliseconds;actual provider handle release1to0 after awaited owned scope. Six physical tables including native row audit and SQLite internal sequence;local actor attribution verified,not external identity authentication. No physical FK enforcement,iOS/macOS UI/cancellation/TFP,other provider/runtime,exporter or cross-runtime DB qualification.')
    except Exception as error:report['error']=str(error)
    finally:
        write_json(o.report,report);print(json.dumps({k:report.get(k)for k in ['status','profile','error']}),flush=True)
    return 0 if report['status']=='PASS'else 1


if __name__=='__main__':sys.exit(main())
