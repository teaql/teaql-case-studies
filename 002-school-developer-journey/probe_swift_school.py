#!/usr/bin/env python3
"""Compile the public Swift School consumer and retain native SQLite phase evidence."""
import argparse
from datetime import datetime,timedelta,timezone
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import time
from java_source_support import require,run,sha,write_json
CASE=Path(__file__).resolve().parent
SOURCES=['model.xml','swift-release-lock.json','discover_swift_school.py','school_native.swift',
         'probe_swift_school.py','java_source_support.py','school-java-fixture.json',
         'check_swift_school_database.py','check_java_school_database.py',
         'development-swift-school-tool-dispatch-001.json','development-swift-school-tool-dispatch-source-001.tar.gz']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','swift-bin','cache-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args()
    for key,value in vars(o).items():setattr(o,key,value.absolute()if key=='swift_bin'else value.resolve())
    evidence=o.report.with_suffix('.evidence');lockfile=CASE/'school-swift.Package.resolved'
    if o.report.exists()or evidence.exists():p.error('Preserve earlier native evidence')
    evidence.mkdir(parents=True,mode=0o700);sources=SOURCES+([lockfile.name]if lockfile.exists()else[])
    report={'status':'FAIL','commands':[],'runtime_origin':'release','source_sha256':{n:sha(CASE/n)for n in sources},
        'dependency_lock_mode':'committed-input'if lockfile.exists()else'initial-resolution-development'}
    try:
        require(shutil.disk_usage(evidence).free>5*1024**3,'Need5GiB before native Swift preparation')
        lock=json.loads((CASE/'swift-release-lock.json').read_text());d=json.loads((o.discovery/'result.json').read_text())
        require(d['status']=='PASS'and d['fresh_model_operations']==24 and d['evaluation']=={'errors':0,'warnings':0,'suggestions':0}
            and d['source_lock_sha256']==sha(CASE/'swift-release-lock.json')and d['model_source_sha256']==sha(CASE/'model.xml'),'Original full-model public discovery required')
        marker=o.cache_dir/'.case002-swift-owner.json';owner={'owner':'case002-school-swift-native','compiler':'6.3.3','runtime':'0.7.0'}
        if marker.exists():require(json.loads(marker.read_text())==owner,'Compatible owned Swift store required')
        else:
            o.cache_dir.mkdir(parents=True,exist_ok=True);require(not any(o.cache_dir.iterdir()),'Refuse unmarked nonempty store');write_json(marker,owner)
        env={**os.environ,'TEAQL_TELEMETRY_ENABLED':'false','PYTHONDONTWRITEBYTECODE':'1'}
        for key in ['SWIFTPM_MIRROR_CONFIG','SWIFTPM_CUSTOM_LIBS_DIR','SWIFT_PACKAGE_PATH','SWIFT_EXEC','SWIFT_DRIVER_SWIFT_FRONTEND_EXEC']:
            env.pop(key,None)
        actual=json.loads(run(report,evidence,'actual-host',[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture'],CASE,env))
        require(all(all(s['discovery'][k]==actual[k]for k in ['actor','session_id','turn_id'])for s in d['stamps']),'Actual host must match every model operation')
        report.update(current_host_matches_all_model_operations=True,fresh_model_operations=24,evaluation=d['evaluation'],model_uuid=d['model_uuid'])
        archive=o.discovery/'generated-workspaces.tar.gz';require(sha(archive)==d['generated_archive_sha256'],'Generated archive drift')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-swift-native-')as directory:
            own=Path(directory);report['registered_disposable_root']=directory
            with tarfile.open(archive)as bundle:
                for item in bundle.getmembers():require(not item.issym()and not item.islnk()and(own/item.name).resolve().is_relative_to(own),'Archive path escape')
                bundle.extractall(own)
            app=own/'swift-app-console';library=own/'swift-lib-core';scratch=own/'build'
            original={str(f.relative_to(own)):sha(f)for base in [library,app]for f in base.rglob('*')if f.is_file()}
            require(original==d['workspace_files_sha256'],'Exact original public workspaces required')
            excluded={'swift-app-console/'+n for n in ['Sources/TeaQLConsole/main.swift','AGENTS.md','README.md','STANDARD_TELEMETRY.md']}
            sdk={n:h for n,h in original.items()if n not in excluded};report.update(generated_library_files=len(sdk),generated_library_sha256=sdk)
            env.update(TMPDIR=str(own/'temp'),CLANG_MODULE_CACHE_PATH=str(own/'clang-cache'),SWIFTPM_MODULECACHE_OVERRIDE=str(own/'swift-module-cache'))
            Path(env['TMPDIR']).mkdir()
            fixed=['--package-path',app,'--cache-path',o.cache_dir/'cache','--config-path',o.cache_dir/'config',
                '--security-path',o.cache_dir/'security','--scratch-path',scratch,'--disable-netrc']
            def command(label,args,timeout=1800):
                try:return run(report,evidence,label,args,app,env,timeout=timeout)
                finally:
                    same=all((own/n).is_file()and sha(own/n)==h for n,h in sdk.items());report['generated_library_unchanged']=same;require(same,'Generated source changed at '+label)
            try:
                version=command('swift',[o.swift_bin,'--version']);require('Swift version '+lock['swift']+' 'in version and lock['swift_target']in version,'Exact native Swift compiler/target')
                if lockfile.exists():shutil.copyfile(lockfile,app/'Package.resolved')
                command('public-resolve',[o.swift_bin,'package',*fixed,*(['--force-resolved-versions']if lockfile.exists()else[]),'resolve'])
                dependency=app/'Package.resolved';shutil.copyfile(dependency,evidence/'Package.resolved');report['dependency_lock_sha256']=sha(dependency)
                if lockfile.exists():require(sha(dependency)==sha(lockfile),'Resolve changed committed package lock')
                pins=json.loads(dependency.read_text())['pins'];runtime=next(v for v in pins if v['identity']=='teaql-swift')
                require(runtime['kind']=='remoteSourceControl'and runtime['location']==lock['runtime_repository']+'.git'
                    and runtime['state']=={'revision':lock['runtime_source_commit'],'version':'0.7.0'},'Exact public runtime release/source selection')
                report['public_resolved_packages']=pins
                state=json.loads((scratch/'workspace-state.json').read_text());dependencies={v['packageRef']['identity']:v for v in state['object']['dependencies']}
                require(set(dependencies)=={v['identity']for v in pins},'Every public resolved package must have an actual checkout')
                report['public_package_checkouts']=[]
                for pin in pins:
                    value=dependencies[pin['identity']];actual=scratch/'checkouts'/value['subpath']
                    require(pin['kind']=='remoteSourceControl'and pin['location'].startswith('https://github.com/')
                        and value['packageRef']['location']==pin['location'],'Public source-control dependency only;no override')
                    head=command('package-head-'+pin['identity'],['git','-C',actual,'rev-parse','HEAD']).strip()
                    require(head==pin['state']['revision']and not command('package-clean-'+pin['identity'],['git','-C',actual,'status','--porcelain']).strip(),'Exact clean public package checkout: '+pin['identity'])
                    report['public_package_checkouts'].append({'identity':pin['identity'],'location':pin['location'],'revision':head,'clean':True})
                checkout=scratch/'checkouts/teaql-swift'
                require(command('public-runtime-head',['git','-C',checkout,'rev-parse','HEAD']).strip()==lock['runtime_source_commit']
                    and not command('public-runtime-clean',['git','-C',checkout,'status','--porcelain']).strip(),'Exact clean public runtime checkout')
                require(sha(checkout/'Package.swift')==lock['public_manifest_sha256'],'Actual public runtime manifest bytes')
                report['public_runtime_source_sha256']={str(f.relative_to(checkout)):sha(f)for base in ['TeaQLCore','TeaQLSQL','TeaQLSQLite']
                    for f in(checkout/'Sources'/base).rglob('*')if f.is_file()}
                build=[o.swift_bin,'build',*fixed,'--force-resolved-versions','--configuration','debug','--jobs','2','--product','TeaQLConsole']
                command('original-workspace-build',build)
                shutil.copyfile(CASE/'school_native.swift',app/'Sources/TeaQLConsole/main.swift');command('native-build',build)
                binary=scratch/'debug/TeaQLConsole';require(binary.is_file(),'Actual native Swift consumer binary required')
                report['binary_sha256']=sha(binary);command('actual-linked-libraries',['ldd',binary])
                database=evidence/'school.sqlite';identities=evidence/'identities.json';report['native_outcomes']=[];report['time_windows']={};report['independent_sql_states']=[]
                for label,phase in [('seed','seed'),('read-before','read'),('update','update'),('read-after','read')]:
                    before=sha(database)if database.exists()else None;start=time.time_ns()//1000000
                    output=command('native-'+label,[binary,phase,database,CASE/'school-java-fixture.json',identities])
                    report['time_windows'][label]={'before_ms':start,'after_ms':time.time_ns()//1000000}
                    values=[json.loads(line.removeprefix('SCHOOL_SWIFT_RESULT '))for line in output.splitlines()if line.startswith('SCHOOL_SWIFT_RESULT ')]
                    require(len(values)==1 and values[0]['status']=='PASS_NATIVE_ONLY'and values[0]['sqlite_fds_before_release']==1
                        and values[0]['sqlite_fds_after_release']==0,'Actual native result and scope-owned release required')
                    if phase=='read':require(sha(database)==before,'Ordinary read changed original database bytes')
                    report['native_outcomes'].append(values[0]);database.chmod(0o600)
                    window=evidence/('time-window-'+label+'.json');write_json(window,report['time_windows']);checks=[]
                    for suffix,flags in [('normal',[]),('optimized',['-O'])]:
                        output=command('sql-'+label+'-'+suffix,[sys.executable,*flags,CASE/'check_swift_school_database.py',database,
                            '--phase','initial'if label in ['seed','read-before']else'updated','--time-window',window])
                        checks.append(json.loads(next(line.removeprefix('SCHOOL_SWIFT_SQL ')for line in output.splitlines()if line.startswith('SCHOOL_SWIFT_SQL '))))
                    require(checks[0]==checks[1]and checks[0]['status']=='PASS','Independent normal/optimized Swift SQL mismatch')
                    report['independent_sql_states'].append(checks[0])
                    for typed,stored in zip(values[0]['schools'],checks[0]['tables']['school_data']['rows']):
                        require(all(typed[k]==stored[k]for k in ['id','version','name','address','established_date','student_capacity'])
                            and typed['platform_id']==stored['platform']and typed['school_type_id']==stored['school_type']
                            and type(typed['active'])is bool and typed['active']==bool(stored['active']),'Complete typed E/SQL mismatch')
                        for field in ['create_time','update_time']:
                            instant=datetime.strptime(typed[field],'%Y-%m-%dT%H:%M:%S.%fZ').replace(tzinfo=timezone.utc)
                            require(instant.microsecond%1000==0 and instant==datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(milliseconds=stored[field])
                                and typed[field+'_milliseconds']==stored[field],'Exact native Date/ISO/SQL whole milliseconds')
                    for event in values[0]['audit_events']:
                        milliseconds=(event['occurredAt']+978307200)*1000
                        require(start<=milliseconds<=report['time_windows'][label]['after_ms'],'Native audit Date outside caller window')
                write_json(evidence/'time-windows.json',report['time_windows'])
                require([v['business_events']for v in report['native_outcomes']]==[4,0,1,0]
                    and[ v['version']for v in report['native_outcomes'][-1]['schools']]==[2,1]
                    and report['native_outcomes'][0]['blank_audit_rejection'],'Actual audit/blank intent/version outcomes')
                states=report['independent_sql_states'];require(states[0]==states[1]and states[2]==states[3],'Read changed complete SQL state')
                old,new=states[0]['tables'],states[2]['tables']
                require(all(old[k]==new[k]for k in ['platform_data','school_type_data','teaql_id_space']),'School edit changed another business/allocator table')
                expected=dict(old['school_data']['rows'][0]);expected.update(address=new['school_data']['rows'][0]['address'],version=2,update_time=new['school_data']['rows'][0]['update_time'])
                require(new['school_data']['rows']==[expected,old['school_data']['rows'][1]],'Unrelated School field changed')
                require(new['teaql_row_audit_event']['rows'][:-1]==old['teaql_row_audit_event']['rows'],'Previously persisted row audit changed')
                require(report['source_sha256']=={n:sha(CASE/n)for n in sources},'Source changed during native run')
                report.update(status='PASS_NATIVE_AND_SQL',native_business_processes=4,independent_sql_processes=8,database_sha256=sha(database),
                    scope='Exact public Swift0.7.0/Swift6.3.3/Linux file SQLite full School native/independent SQL phases only. Corruption controls and fresh committed-lock reader pending. No iOS/macOS,TFP,external auth,other provider/exporter/cross-runtime database qualification.')
            finally:
                with tarfile.open(evidence/'application-source.tar.gz','w:gz')as bundle:
                    for name in sources:bundle.add(CASE/name,arcname=name)
                report['application_source_archive_sha256']=sha(evidence/'application-source.tar.gz')
                report['scratch_logical_bytes_before_cleanup']=sum(f.stat().st_size for f in own.rglob('*')if f.is_file())
    except Exception as error:report['status']='FAIL';report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-swift-native')).exists();write_json(o.report,report)
        print(json.dumps({k:report.get(k)for k in ['status','error','generated_library_files','native_business_processes','scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS_NATIVE_AND_SQL'else 1


if __name__=='__main__':sys.exit(main())
