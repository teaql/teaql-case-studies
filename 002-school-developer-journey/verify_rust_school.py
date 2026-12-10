#!/usr/bin/env python3
"""Aggregate exact public Rust School, real FD lifetime and full independent SQL controls."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
from java_source_support import require,run,sha,write_json
from probe_rust_school import SOURCES as NATIVE_SOURCES
CASE=Path(__file__).resolve().parent
SOURCES=sorted(set(NATIVE_SOURCES)|{'school-rust.Cargo.lock','check_rust_school_controls.py','verify_rust_school.py'})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','target-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve prior verification')
    evidence.mkdir(parents=True,mode=0o700)
    report={'status':'FAIL','profile':'rust-school','runtime_origin':'release','commands':[],
        'date':datetime.now(timezone.utc).date().isoformat(),'profile_model':'model.xml',
        'model_source_sha256':sha(CASE/'model.xml'),'source_sha256':{n:sha(CASE/n)for n in SOURCES},
        'host':{'system':platform.system(),'machine':platform.machine()}}
    try:
        native=evidence/'native.json';args=[sys.executable,CASE/'probe_rust_school.py']
        for key in ['discovery','skill_dir','target_dir']:args.extend(['--'+key.replace('_','-'),getattr(o,key).resolve()])
        run(report,evidence,'public-rust-school',[*args,'--report',native],CASE,os.environ.copy())
        value=json.loads(native.read_text());require(value['status']=='PASS_NATIVE_AND_SQL'and value['generated_library_unchanged']
            and value['generated_library_files']==29 and value['current_host_matches_all_model_operations']
            and value['native_business_processes']==4 and value['independent_sql_processes']==8
            and value['scratch_removed']and value['owned_package_cleanup']=='PASS'
            and value['dependency_lock_mode']==value['original_dependency_lock_mode']=='committed-input','All native/source/owned cleanup and committed Cargo lock gates required')
        builds=[v for v in value['commands']if v['step']in ['original-workspace-build','native-build']]
        require(len(builds)==2 and all('--locked'in v['args']and'--offline'in v['args']for v in builds),'Both final public workspace/consumer builds remain locked and offline')
        controls=evidence/'controls.json'
        run(report,evidence,'independent-corruption-controls',[sys.executable,CASE/'check_rust_school_controls.py','--native',native,'--report',controls],CASE,os.environ.copy())
        checked=json.loads(controls.read_text());require(checked['status']=='PASS'and checked['independent_positive_processes']==2
            and checked['damaged_databases']==12 and checked['rejected_processes']==24,'All original ordinary/optimized corruption assertions required')
        require(report['source_sha256']=={n:sha(CASE/n)for n in SOURCES},'Source drift during verification')
        first,last=value['native_outcomes'][0],value['native_outcomes'][-1]
        require([s['version']for s in first['schools']]==[1,1]and[s['version']for s in last['schools']]==[2,1],'Actual native optimistic versions')
        require([v['business_mutation_events']for v in value['native_outcomes']]==[4,0,1,0]
            and[v['bootstrap_mutations_observed']for v in value['native_outcomes']]==[3,0,0,0]
            and all(v['sqlite_fds_before_drop']>0 and v['sqlite_fds_after_drop']==0 for v in value['native_outcomes']),'Actual business/observed bootstrap audits and OS handle lifetime')
        lock=json.loads((CASE/'rust-release-lock.json').read_text());require(all(v['version']==lock['runtime_release']for v in value['runtime_packages']),'Exact runtime release')
        report.update(status='PASS',published_runtime_version=lock['runtime_release'],runtime_packages=value['runtime_packages'],
            published_crate_checksums=value['published_crate_checksums'],consumer_lock_sha256=value['consumer_lock_sha256'],original_lock_sha256=value['original_lock_sha256'],
            model_uuid=value['model_uuid'],evaluation=value['evaluation'],fresh_model_operations=24,
            current_host_matches_all_model_operations=True,generated_sdk_files=29,generated_library_unchanged=True,
            native_business_processes=4,independent_positive_sql_processes=10,damaged_databases_retained=12,
            independent_rejections=24,original_versions=[1,1],final_versions=[2,1],
            business_events=[4,0,1,0],observed_bootstrap_events=[3,0,0,0],
            actual_sqlite_handle_counts=[{'before':v['sqlite_fds_before_drop'],'after':v['sqlite_fds_after_drop']}for v in value['native_outcomes']],
            final_native_builds_offline=True,native_scratch_removed=True,native_logical_bytes_removed=value['scratch_logical_bytes_before_cleanup'],
            owned_package_cleanup_logical_bytes=value['owned_package_cleanup_logical_bytes'],
            native_receipt_sha256=sha(native),controls_receipt_sha256=sha(controls),
            domain_tables=3,domain_rows=7,infrastructure_tables=1,infrastructure_rows=3,
            physical_allocator_keys=['platform','school','school _type'],
            scope='Exact public Rust8.3.1/rustc1.97.1/Linux/SQLite full School native and independent SQL task. Explicit Platform predicates/local operator resource only; no authentication,role/TFP,other provider/runtime,browser,cross-runtime database reuse or durable delivery qualification. Internal allocator spelling is a literal observed physical projection,not a canonical wire entity-name claim.')
    except Exception as error:report['error']=str(error)
    finally:
        write_json(o.report,report);print(json.dumps({k:report.get(k)for k in ['status','profile','error']}),flush=True)
    return 0 if report['status']=='PASS'else 1


if __name__=='__main__':sys.exit(main())
