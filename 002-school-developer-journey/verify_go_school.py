#!/usr/bin/env python3
"""Verify the exact public Go School task, provider lifetime and independent SQL."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
from java_source_support import require,run,sha,write_json
from probe_go_school import SOURCES as NATIVE_SOURCES
CASE=Path(__file__).resolve().parent
SOURCES=sorted(set(NATIVE_SOURCES)|{'school-go.mod','school-go.sum','check_go_school_controls.py',
    'verify_go_school.py','development-go-school-module-verify-001.json','development-go-school-clock-003.json',
    'development-go-school-source-001.tar.gz','development-go-school-source-003.tar.gz',
    'development-go-school-lock-005.json','development-go-school-source-005.tar.gz'})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','go-bin','cache-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve previous verification')
    evidence.mkdir(parents=True,mode=0o700)
    report={'status':'FAIL','profile':'go-school','runtime_origin':'release','commands':[],
        'date':datetime.now(timezone.utc).date().isoformat(),'profile_model':'model.xml',
        'model_source_sha256':sha(CASE/'model.xml'),'source_sha256':{n:sha(CASE/n)for n in SOURCES},
        'host':{'system':platform.system(),'machine':platform.machine()}}
    try:
        native=evidence/'native.json';args=[sys.executable,CASE/'probe_go_school.py']
        for key in ['discovery','skill_dir','go_bin','cache_dir']:args.extend(['--'+key.replace('_','-'),getattr(o,key).resolve()])
        run(report,evidence,'public-go-school',[*args,'--report',native],CASE,os.environ.copy())
        value=json.loads(native.read_text());lock=json.loads((CASE/'go-release-lock.json').read_text())
        require(value['status']=='PASS_NATIVE_AND_SQL'and value['generated_library_unchanged']
            and value['generated_library_files']==27 and value['current_host_matches_all_model_operations']
            and value['native_business_processes']==4 and value['independent_sql_processes']==8
            and value['scratch_removed']and value['dependency_lock_mode']=='committed-input'
            and value['public_dependency_modules_verified']==52,'All native/source/public-graph/lock and owned cleanup gates required')
        builds=[v for v in value['commands']if v['step']in ['original-workspace-build','native-build']]
        require(len(builds)==2 and all('-mod=readonly'in v['args']for v in builds),'Both final builds preserve exact committed module inputs')
        require(value['dependency_lock_sha256']=={'go.mod':sha(CASE/'school-go.mod'),'go.sum':sha(CASE/'school-go.sum')},'Exact committed module/sum inputs')
        controls=evidence/'controls.json'
        run(report,evidence,'independent-corruption-controls',[sys.executable,CASE/'check_go_school_controls.py',
            '--native',native,'--report',controls],CASE,os.environ.copy())
        checked=json.loads(controls.read_text());require(checked['status']=='PASS'and checked['independent_positive_processes']==2
            and checked['damaged_databases']==17 and checked['rejected_processes']==34,'All original ordinary/optimized corruption assertions required')
        require(report['source_sha256']=={n:sha(CASE/n)for n in SOURCES},'Source changed during verification')
        first,last=value['native_outcomes'][0],value['native_outcomes'][-1]
        require([s['version']for s in first['schools']]==[1,1]and[s['version']for s in last['schools']]==[2,1],'Actual optimistic versions')
        require([v['business_events']for v in value['native_outcomes']]==[4,0,1,0]
            and[v['bootstrap_events']for v in value['native_outcomes']]==[3,0,0,0]
            and all(v['sqlite_fds_before_close']==1 and v['sqlite_fds_after_close']==0 for v in value['native_outcomes']),'Actual business/bootstrap audits and OS handle lifetime')
        require(value['runtime_module']=={'Path':lock['runtime_module'],'Version':lock['runtime_release'],
            'Sum':lock['module_sum'],'GoModSum':lock['go_mod_sum']},'Exact public runtime module identity')
        report.update(status='PASS',published_runtime_version=lock['runtime_release'],go=lock['go'],
            runtime_module=value['runtime_module'],public_zip_sha256=lock['public_zip_sha256'],
            public_go_mod_sha256=lock['public_go_mod_sha256'],public_dependency_modules_verified=52,
            public_runtime_readiness_sha256=value['public_runtime_readiness_sha256'],
            dependency_lock_sha256=value['dependency_lock_sha256'],model_uuid=value['model_uuid'],
            evaluation=value['evaluation'],fresh_model_operations=24,current_host_matches_all_model_operations=True,
            generated_sdk_files=27,generated_library_unchanged=True,native_business_processes=4,
            independent_positive_sql_processes=10,damaged_databases_retained=17,independent_rejections=34,
            original_versions=[1,1],final_versions=[2,1],business_events=[4,0,1,0],observed_bootstrap_events=[3,0,0,0],
            actual_sqlite_handle_counts=[{'before':v['sqlite_fds_before_close'],'after':v['sqlite_fds_after_close']}for v in value['native_outcomes']],
            physical_foreign_keys_declared=False,reference_integrity_checked=True,
            native_scratch_removed=True,native_logical_bytes_removed=value['scratch_logical_bytes_before_cleanup'],
            native_receipt_sha256=sha(native),controls_receipt_sha256=sha(controls),
            domain_tables=3,domain_rows=7,infrastructure_tables=2,infrastructure_rows=3,
            physical_allocator_keys=['Platform','School','School Type'],
            scope='Exact public github.com/teaql/teaql-golangv0.7.0/Go1.27.4/Linux x86_64/CGO file SQLite full School task.27 unchanged SDK files;52 identical public dependencies verified independently from the local generated module. Actual database/sql pool obtained through the public runtime readiness resource and explicitly closed. No physical FK enforcement,external identity/role authorization,TFP,other provider/runtime,telemetry export or cross-runtime DB qualification.')
    except Exception as error:report['error']=str(error)
    finally:
        write_json(o.report,report);print(json.dumps({k:report.get(k)for k in ['status','profile','error']}),flush=True)
    return 0 if report['status']=='PASS'else 1


if __name__=='__main__':sys.exit(main())
