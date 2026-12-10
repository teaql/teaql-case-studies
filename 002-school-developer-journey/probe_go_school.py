#!/usr/bin/env python3
"""Build the public Go School workspace and execute the application-owned task."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import time
from java_source_support import require, run, sha, write_json
CASE=Path(__file__).resolve().parent
SOURCES=['model.xml','school_native.go','go-release-lock.json','discover_go_school.py',
         'probe_go_school.py','java_source_support.py','school-java-fixture.json',
         'check_go_school_database.py','check_java_school_database.py']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','go-bin','cache-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args()
    for key,value in vars(o).items():setattr(o,key,value.resolve())
    evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve earlier native evidence')
    evidence.mkdir(parents=True,mode=0o700)
    locks=[CASE/'school-go.mod',CASE/'school-go.sum'];present=all(f.exists()for f in locks)
    sources=SOURCES+([f.name for f in locks]if present else[])
    report={'status':'FAIL','commands':[],'runtime_origin':'release',
        'source_sha256':{n:sha(CASE/n)for n in sources},'dependency_lock_mode':'committed-input'if present else'initial-resolution-development'}
    try:
        require(shutil.disk_usage(evidence).free>5*1024**3,'Need5GiB before Go native build')
        lock=json.loads((CASE/'go-release-lock.json').read_text());discovery=json.loads((o.discovery/'result.json').read_text())
        require(discovery['status']=='PASS'and discovery['fresh_model_operations']==24
            and discovery['evaluation']=={'errors':0,'warnings':0,'suggestions':0}
            and discovery['source_lock_sha256']==sha(CASE/'go-release-lock.json')
            and discovery['model_source_sha256']==sha(CASE/'model.xml'),'Exact whole-model public discovery required')
        marker=o.cache_dir/'.case002-go-owner.json';owner={'owner':'case002-school-go-native','go':'1.27.4','runtime':'v0.7.0'}
        if marker.exists():require(json.loads(marker.read_text())==owner,'Compatible owned Go store required')
        else:
            o.cache_dir.mkdir(parents=True,exist_ok=True);require(not any(o.cache_dir.iterdir()),'Refuse unmarked nonempty Go store');write_json(marker,owner)
        env={**os.environ,'GOPATH':str(o.cache_dir/'gopath'),'GOMODCACHE':str(o.cache_dir/'modules'),
            'GOCACHE':str(o.cache_dir/'build'),'GOPROXY':'https://proxy.golang.org','GOSUMDB':'sum.golang.org',
            'GOPRIVATE':'','GONOSUMDB':'','GONOPROXY':'','GOFLAGS':'','GOWORK':'off','GOENV':'off',
            'GOROOT':str(o.go_bin.parent.parent),'GOTOOLCHAIN':'local','GOMAXPROCS':'2','CGO_ENABLED':'1',
            'TEAQL_TELEMETRY_ENABLED':'false','PYTHONDONTWRITEBYTECODE':'1'}
        for key in ['CC','CXX','CGO_CFLAGS','CGO_CPPFLAGS','CGO_CXXFLAGS','CGO_LDFLAGS']:env.pop(key,None)
        actual=json.loads(run(report,evidence,'actual-host',[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture'],CASE,env))
        require(all(all(s['discovery'][k]==actual[k]for k in ['actor','session_id','turn_id'])for s in discovery['stamps']),'Actual host must match all model operations')
        report.update(current_host_matches_all_model_operations=True,fresh_model_operations=24,evaluation=discovery['evaluation'],model_uuid=discovery['model_uuid'])
        archive=o.discovery/'generated-workspaces.tar.gz';require(sha(archive)==discovery['generated_archive_sha256'],'Generated archive drift')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-go-native-')as directory:
            own=Path(directory);report['registered_disposable_root']=directory
            tmp=own/'native-temp';tmp.mkdir();env['GOTMPDIR']=str(tmp);env['TMPDIR']=str(tmp)
            with tarfile.open(archive)as bundle:
                for item in bundle.getmembers():require(not item.issym()and not item.islnk()and(own/item.name).resolve().is_relative_to(own),'Archive path escape')
                bundle.extractall(own)
            workspace=own/'golang-app-console';library=own/'golang-lib-core';sdk=discovery['generated_library_sha256']
            original={str(f.relative_to(own)):sha(f)for base in [workspace,library]for f in base.rglob('*')if f.is_file()}
            require(original==discovery['workspace_files_sha256'],'Exact original generated workspaces required')
            report['generated_library_files']=len(sdk);report['generated_library_sha256']=sdk
            def command(label,args,timeout=1800,directory=None):
                try:return run(report,evidence,label,args,directory or workspace,env,timeout=timeout)
                finally:
                    unchanged=all((own/n).is_file()and sha(own/n)==h for n,h in sdk.items())
                    report['generated_library_unchanged']=unchanged;require(unchanged,'Generated library changed at '+label)
            try:
                require(command('go',[o.go_bin,'version']).strip()=='go version go'+lock['go']+' linux/amd64','Exact pinned Go tools')
                if present:
                    shutil.copyfile(locks[0],workspace/'go.mod');shutil.copyfile(locks[1],workspace/'go.sum')
                    command('dependencies',[o.go_bin,'mod','download','all'])
                else:command('dependencies',[o.go_bin,'mod','tidy'])
                if present:require(all(sha(workspace/name)==sha(source)for name,source in zip(['go.mod','go.sum'],locks)),
                    'Public dependency preparation changed committed module/sum inputs')
                for name in ['go.mod','go.sum']:shutil.copyfile(workspace/name,evidence/name)
                report['dependency_lock_sha256']={name:sha(evidence/name)for name in ['go.mod','go.sum']}
                module=json.loads(command('public-runtime',[o.go_bin,'list','-m','-json','github.com/teaql/teaql-golang']))
                require(module['Path']==lock['runtime_module']and module['Version']==lock['runtime_release']
                    and module.get('Sum')==lock['module_sum']and module.get('GoModSum')==lock['go_mod_sum']
                    and not module.get('Replace'),'Exact public Go module/checksums without runtime replacement')
                public_zip=o.cache_dir/'modules/cache/download/github.com/teaql/teaql-golang/@v/v0.7.0.zip'
                require(sha(public_zip)==lock['public_zip_sha256']and sha(Path(module['GoMod']))==lock['public_go_mod_sha256'],'Exact public proxy archive and manifest bytes')
                # Go1.27.4's workspace verify also attempts a ziphash for the
                # local generated module (which has no public zip). Preserve
                # that failed development run; verify the identical complete
                # public module graph in an owned view without the local entry.
                def public_graph(output):
                    decoder=json.JSONDecoder();modules={}
                    while output.strip():
                        output=output.lstrip();value,end=decoder.raw_decode(output);output=output[end:]
                        if value.get('Main')or value['Path']=='school-management-service-core-workspace/lib':continue
                        require(not value.get('Replace'),'Public dependency replacement forbidden')
                        modules[value['Path']]={k:value.get(k)for k in ['Version','Sum','GoModSum']}
                    return modules
                selected=public_graph(command('workspace-public-graph',[o.go_bin,'list','-m','-json','all']))
                public_view=own/'public-verification';public_view.mkdir()
                for name in ['go.mod','go.sum']:shutil.copyfile(workspace/name,public_view/name)
                command('public-verification-view',[o.go_bin,'mod','edit','-module=case002-public-verification',
                    '-droprequire=school-management-service-core-workspace/lib','-dropreplace=school-management-service-core-workspace/lib'],directory=public_view)
                observed=public_graph(command('verification-public-graph',[o.go_bin,'list','-m','-json','all'],directory=public_view))
                require(selected==observed and selected,'Verify exactly the same public dependency graph')
                command('public-module-verify',[o.go_bin,'mod','verify'],directory=public_view)
                require(report['dependency_lock_sha256']=={name:sha(workspace/name)for name in ['go.mod','go.sum']},'Metadata/verification changed the effective lock')
                report['public_dependency_modules_verified']=len(selected)
                report['runtime_module']={k:module[k]for k in ['Path','Version','Sum','GoModSum']}
                runtime=Path(module['Dir']);report['public_runtime_readiness_sha256']=sha(runtime/'runtime/context.go')
                command('original-workspace-build',[o.go_bin,'build','-mod=readonly','-p','2','-o',own/'original-console','./src'])
                shutil.copyfile(CASE/'school_native.go',workspace/'src/main.go')
                binary=own/'school-native';command('native-build',[o.go_bin,'build','-mod=readonly','-p','2','-o',binary,'./src'])
                report['binary_sha256']=sha(binary);report['native_outcomes']=[];report['time_windows']={};report['independent_sql_states']=[]
                database=evidence/'school.sqlite';identities=evidence/'identities.json'
                for label,phase in [('seed','seed'),('read-before','read'),('update','update'),('read-after','read')]:
                    before=sha(database)if database.exists()else None;start=time.time_ns()//1000000
                    output=command('native-'+label,[binary,phase,database,CASE/'school-java-fixture.json',identities])
                    report['time_windows'][label]={'before_ms':start,'after_ms':time.time_ns()//1000000}
                    values=[json.loads(line.removeprefix('SCHOOL_GO_RESULT '))for line in output.splitlines()if line.startswith('SCHOOL_GO_RESULT ')]
                    require(len(values)==1 and values[0]['status']=='PASS_NATIVE_ONLY'and values[0]['sqlite_fds_before_close']>0
                        and values[0]['sqlite_fds_after_close']==0,'Actual native result and pool close required')
                    if phase=='read':require(sha(database)==before,'Ordinary read changed DB bytes')
                    report['native_outcomes'].append(values[0]);database.chmod(0o600)
                    window=evidence/('time-window-'+label+'.json');write_json(window,report['time_windows']);checks=[]
                    for suffix,flags in [('normal',[]),('optimized',['-O'])]:
                        sql=command('sql-'+label+'-'+suffix,[sys.executable,*flags,CASE/'check_go_school_database.py',
                            database,'--phase','initial'if label in ['seed','read-before']else'updated','--time-window',window])
                        checks.append(json.loads(next(line.removeprefix('SCHOOL_GO_SQL ')for line in sql.splitlines()if line.startswith('SCHOOL_GO_SQL '))))
                    require(checks[0]==checks[1]and checks[0]['status']=='PASS','Independent normal/optimized Go SQL mismatch')
                    report['independent_sql_states'].append(checks[0])
                    for native,stored in zip(values[0]['schools'],checks[0]['tables']['school_data']['rows']):
                        require(all(native[k]==stored[k]for k in ['id','version','name','address','established_date','student_capacity']),'Typed scalar/SQL mismatch')
                        require(native['platform_id']==stored['platform']and native['school_type_id']==stored['school_type']
                            and type(native['active'])is bool and native['active']==bool(stored['active']),'Typed ID/bool mismatch')
                        for field in ['create_time','update_time']:
                            fmt='%Y-%m-%dT%H:%M:%S.%fZ'if'.'in native[field]else'%Y-%m-%dT%H:%M:%SZ'
                            typed=datetime.strptime(native[field],fmt).replace(tzinfo=timezone.utc)
                            require(native[field].endswith('Z')and typed.microsecond%1000==0 and typed
                                ==datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(milliseconds=stored[field]),'Typed UTC/SQL milliseconds mismatch')
                write_json(evidence/'time-windows.json',report['time_windows'])
                require([v['business_events']for v in report['native_outcomes']]==[4,0,1,0],'Exact business audit operations')
                states=report['independent_sql_states'];require(states[0]==states[1]and states[2]==states[3],'Read changed complete SQL state')
                old,new=states[0]['tables'],states[2]['tables']
                require(all(old[k]==new[k]for k in ['platform_data','school_type_data','teaql_id_space','teaql_business_id_space']),'School update changed another table')
                expected=dict(old['school_data']['rows'][0]);expected.update(address=new['school_data']['rows'][0]['address'],version=2,update_time=new['school_data']['rows'][0]['update_time'])
                require(new['school_data']['rows']==[expected,old['school_data']['rows'][1]],'Update changed an unrelated School field')
                require(report['source_sha256']=={n:sha(CASE/n)for n in sources},'Source changed during execution')
                report.update(status='PASS_NATIVE_AND_SQL',native_business_processes=4,independent_sql_processes=8,database_sha256=sha(database),
                    scope='Exact public Go native and independent SQL development School task only. Corruption controls,cold reader and final episode qualification pending.')
            finally:
                # Preserve the exact handwritten recipe and effective lock even on failure.
                for name in ['go.mod','go.sum']:
                    if(workspace/name).exists():shutil.copyfile(workspace/name,evidence/('effective-'+name))
                snapshot=evidence/'application-source.tar.gz'
                with tarfile.open(snapshot,'w:gz')as bundle:
                    for name in sources:bundle.add(CASE/name,arcname=name)
                report['application_source_archive_sha256']=sha(snapshot)
                report['scratch_logical_bytes_before_cleanup']=sum(f.stat().st_size for f in own.rglob('*')if f.is_file())
    except Exception as error:report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-go')).exists();write_json(o.report,report)
        print(json.dumps({k:report.get(k)for k in ['status','error','scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS_NATIVE_AND_SQL'else 1


if __name__=='__main__':sys.exit(main())
