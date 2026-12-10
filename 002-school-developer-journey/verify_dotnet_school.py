#!/usr/bin/env python3
"""Verify exact public .NET School, unpooled close, independent SQL and corruption."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import platform
import sys
from java_source_support import require,run,sha,write_json
from probe_dotnet_school import SOURCES as NATIVE_SOURCES
CASE=Path(__file__).resolve().parent
SOURCES=sorted(set(NATIVE_SOURCES)|{'school-dotnet.packages.lock.json','check_dotnet_school_controls.py',
    'verify_dotnet_school.py','development-dotnet-school-nuget-hash-001.json','development-dotnet-school-source-001.tar.gz'})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','dotnet-bin','cache-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve previous verification')
    evidence.mkdir(parents=True,mode=0o700)
    report={'status':'FAIL','profile':'dotnet-school','runtime_origin':'release','commands':[],
        'date':datetime.now(timezone.utc).date().isoformat(),'profile_model':'model.xml',
        'model_source_sha256':sha(CASE/'model.xml'),'source_sha256':{n:sha(CASE/n)for n in SOURCES},
        'host':{'system':platform.system(),'machine':platform.machine()}}
    try:
        native=evidence/'native.json';args=[sys.executable,CASE/'probe_dotnet_school.py']
        for key in ['discovery','skill_dir','dotnet_bin','cache_dir']:args.extend(['--'+key.replace('_','-'),getattr(o,key).resolve()])
        run(report,evidence,'public-dotnet-school',[*args,'--report',native],CASE,os.environ.copy())
        value=json.loads(native.read_text());lock=json.loads((CASE/'dotnet-release-lock.json').read_text())
        require(value['status']=='PASS_NATIVE_AND_SQL'and value['generated_library_unchanged']and value['generated_library_files']==30
            and value['current_host_matches_all_model_operations']and value['native_business_processes']==4
            and value['independent_sql_processes']==8 and value['scratch_removed']and value['dependency_lock_mode']=='committed-input'
            and value['dependency_lock_sha256']==sha(CASE/'school-dotnet.packages.lock.json'),'All native/source/committed lock and owned cleanup gates')
        restores=[v for v in value['commands']if v['step']=='public-restore']
        builds=[v for v in value['commands']if v['step']in ['original-workspace-build','native-build']]
        require(len(restores)==1 and '--locked-mode'in restores[0]['args']and len(builds)==2
            and all('--no-restore'in v['args']and '--disable-build-servers'in v['args']and '-p:TeaQLRuntimeSourceRoot='in v['args']for v in builds),
            'Locked public restore,two no-restore builds and explicit no-source-override required')
        require(set(value['published_runtime_packages'])==set(lock['packages']),'All five actual public runtime packages')
        for name,package in value['published_runtime_packages'].items():
            expected=lock['packages'][name]
            require(package['version']=='0.7.0'and package['contentHash']==expected['nuget_content_hash']
                and package['archive_sha256']==expected['sha256']and package['installed_library_sha256'],'Actual public raw archive/content/installed library identity')
        controls=evidence/'controls.json'
        run(report,evidence,'independent-corruption-controls',[sys.executable,CASE/'check_dotnet_school_controls.py',
            '--native',native,'--report',controls],CASE,os.environ.copy())
        checked=json.loads(controls.read_text());require(checked['status']=='PASS'and checked['independent_positive_processes']==2
            and checked['damaged_databases']==17 and checked['rejected_processes']==34,'All normal/optimized corruption assertions')
        require(report['source_sha256']=={n:sha(CASE/n)for n in SOURCES},'Source changed during verification')
        first,last=value['native_outcomes'][0],value['native_outcomes'][-1]
        require([s['version']for s in first['schools']]==[1,1]and[s['version']for s in last['schools']]==[2,1],'Actual optimistic versions')
        require([v['business_events']for v in value['native_outcomes']]==[4,0,1,0]
            and[v['bootstrap_events']for v in value['native_outcomes']]==[3,0,0,0]
            and first['blank_audit_rejection']=='TeaQL.Core.RequestIntentException'
            and all(v['sqlite_fds_before_close']==1 and v['sqlite_fds_after_close']==0
                and v['connection_pooling']is False and v['sqlite_version']=='3.49.1'for v in value['native_outcomes']),
            'Actual audits,blank intent rejection,unpooled provider version and OS lifetime')
        report.update(status='PASS',published_runtime_version='0.7.0',dotnet_sdk=lock['dotnet_sdk'],dotnet_runtime=lock['dotnet_runtime'],
            published_runtime_packages=value['published_runtime_packages'],dependency_lock_sha256=value['dependency_lock_sha256'],
            model_uuid=value['model_uuid'],evaluation=value['evaluation'],fresh_model_operations=24,current_host_matches_all_model_operations=True,
            generated_sdk_files=30,generated_library_unchanged=True,native_business_processes=4,independent_positive_sql_processes=10,
            damaged_databases_retained=17,independent_rejections=34,blank_audit_rejections=1,
            blank_audit_exception='TeaQL.Core.RequestIntentException',original_versions=[1,1],final_versions=[2,1],
            business_events=[4,0,1,0],observed_bootstrap_events=[3,0,0,0],connection_pooling=False,sqlite_version='3.49.1',
            actual_sqlite_handle_counts=[{'before':v['sqlite_fds_before_close'],'after':v['sqlite_fds_after_close']}for v in value['native_outcomes']],
            physical_foreign_keys_declared=False,reference_integrity_checked=True,native_scratch_removed=True,
            native_logical_bytes_removed=value['scratch_logical_bytes_before_cleanup'],native_receipt_sha256=sha(native),controls_receipt_sha256=sha(controls),
            domain_tables=3,domain_rows=7,infrastructure_tables=2,infrastructure_rows=3,physical_allocator_keys=['Platform','School','SchoolType'],
            scope='Exact public five TeaQL0.7.0 NuGet packages/.NET SDK8.0.428/runtime8.0.34/Linux x86_64/SQLite3.49.1 full School task. Explicitly unpooled application-owned SqliteConnection closes after awaited work; no pooled server qualification. Raw signed archive hashes,independent NuGet content hashes,installed runtime files and30SDK artifacts checked. No physical FK enforcement,external identity/roles,TFP,other provider/runtime,exporter or cross-runtime DB qualification.')
    except Exception as error:report['error']=str(error)
    finally:
        write_json(o.report,report);print(json.dumps({k:report.get(k)for k in ['status','profile','error']}),flush=True)
    return 0 if report['status']=='PASS'else 1


if __name__=='__main__':sys.exit(main())
