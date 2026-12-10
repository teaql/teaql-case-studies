#!/usr/bin/env python3
"""Build the public .NET School workspace and run the application-owned SQLite task."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from java_source_support import require,run,sha,write_json
CASE=Path(__file__).resolve().parent
SOURCES=['model.xml','school_native.cs','dotnet-release-lock.json','discover_dotnet_school.py',
         'probe_dotnet_school.py','java_source_support.py','school-java-fixture.json',
         'NuGetContentHash.cs','nuget-content-hash.csproj','check_dotnet_school_database.py','check_java_school_database.py']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','dotnet-bin','cache-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args()
    for key,value in vars(o).items():setattr(o,key,value.resolve())
    evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve earlier native evidence')
    evidence.mkdir(parents=True,mode=0o700);lockfile=CASE/'school-dotnet.packages.lock.json'
    sources=SOURCES+([lockfile.name]if lockfile.exists()else[])
    report={'status':'FAIL','commands':[],'runtime_origin':'release','source_sha256':{n:sha(CASE/n)for n in sources},
        'dependency_lock_mode':'committed-input'if lockfile.exists()else'initial-resolution-development'}
    try:
        require(shutil.disk_usage(evidence).free>5*1024**3,'Need5GiB before .NET native preparation')
        lock=json.loads((CASE/'dotnet-release-lock.json').read_text());discovery=json.loads((o.discovery/'result.json').read_text())
        require(discovery['status']=='PASS'and discovery['fresh_model_operations']==24
            and discovery['evaluation']=={'errors':0,'warnings':0,'suggestions':0}
            and discovery['source_lock_sha256']==sha(CASE/'dotnet-release-lock.json')
            and discovery['model_source_sha256']==sha(CASE/'model.xml'),'Original whole-model public discovery required')
        marker=o.cache_dir/'.case002-dotnet-owner.json';owner={'owner':'case002-school-dotnet-native','sdk':'8.0.428','runtime':'0.7.0'}
        if marker.exists():require(json.loads(marker.read_text())==owner,'Compatible owned .NET store required')
        else:
            o.cache_dir.mkdir(parents=True,exist_ok=True);require(not any(o.cache_dir.iterdir()),'Refuse unmarked nonempty store');write_json(marker,owner)
        env={**os.environ,'DOTNET_ROOT':str(o.dotnet_bin.parent),'DOTNET_CLI_HOME':str(o.cache_dir/'cli-home'),
            'DOTNET_MULTILEVEL_LOOKUP':'0','DOTNET_CLI_TELEMETRY_OPTOUT':'1','DOTNET_SKIP_FIRST_TIME_EXPERIENCE':'1',
            'DOTNET_NOLOGO':'1','DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER':'1','MSBUILDDISABLENODEREUSE':'1',
            'NUGET_PACKAGES':str(o.cache_dir/'packages'),'NUGET_HTTP_CACHE_PATH':str(o.cache_dir/'http'),
            'NUGET_PLUGINS_CACHE_PATH':str(o.cache_dir/'plugins'),'TEAQL_TELEMETRY_ENABLED':'false','PYTHONDONTWRITEBYTECODE':'1'}
        for key in ['MSBuildSDKsPath','MSBUILD_EXE_PATH','MSBuildExtensionsPath','MSBuildToolsPath',
                    'DOTNET_MSBUILD_SDK_RESOLVER_CLI_DIR','DOTNET_MSBUILD_SDK_RESOLVER_SDKS_DIR',
                    'TeaQLRuntimeSourceRoot','TeaQLRuntimeVersion']:env.pop(key,None)
        actual=json.loads(run(report,evidence,'actual-host',[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture'],CASE,env))
        require(all(all(s['discovery'][k]==actual[k]for k in ['actor','session_id','turn_id'])for s in discovery['stamps']),'Actual host must match every model operation')
        report.update(current_host_matches_all_model_operations=True,fresh_model_operations=24,evaluation=discovery['evaluation'],model_uuid=discovery['model_uuid'])
        config=o.cache_dir/'NuGet.Config';expected_config='<configuration><packageSources><clear/><add key="nuget.org" value="https://api.nuget.org/v3/index.json"/></packageSources></configuration>\n'
        if config.exists():require(config.read_text()==expected_config,'Refuse unexpected package source configuration')
        else:config.write_text(expected_config)
        archive=o.discovery/'generated-workspaces.tar.gz';require(sha(archive)==discovery['generated_archive_sha256'],'Generated archive drift')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-dotnet-native-')as directory:
            own=Path(directory);report['registered_disposable_root']=directory
            tmp=own/'native-temp';tmp.mkdir();env['TMPDIR']=str(tmp)
            with tarfile.open(archive)as bundle:
                for item in bundle.getmembers():require(not item.issym()and not item.islnk()and(own/item.name).resolve().is_relative_to(own),'Archive path escape')
                bundle.extractall(own)
            workspace=own/'dotnet-app-console';library=own/'dotnet-lib-core'
            original={str(f.relative_to(own)):sha(f)for base in [workspace,library]for f in base.rglob('*')if f.is_file()}
            require(original==discovery['workspace_files_sha256'],'Exact original public workspaces required')
            excluded={'dotnet-app-console/'+n for n in ['Program.cs','AGENTS.md','README.md','STANDARD_TELEMETRY.md']}
            sdk={n:h for n,h in original.items()if n not in excluded};report['generated_library_files']=len(sdk);report['generated_library_sha256']=sdk
            project=workspace/'school-management-service-console.csproj'
            fixed=['-p:TeaQLRuntimeVersion=0.7.0','-p:TeaQLRuntimeSourceRoot=','-p:UseSharedCompilation=false']
            def command(label,args,timeout=1800):
                try:return run(report,evidence,label,args,workspace,env,timeout=timeout)
                finally:
                    same=all((own/n).is_file()and sha(own/n)==h for n,h in sdk.items())
                    report['generated_library_unchanged']=same;require(same,'Generated source changed at '+label)
            try:
                require(command('dotnet',[o.dotnet_bin,'--version']).strip()==lock['dotnet_sdk'],'Exact owned SDK')
                if lockfile.exists():shutil.copyfile(lockfile,workspace/'packages.lock.json')
                command('public-restore',[o.dotnet_bin,'restore',project,'--configfile',config,'--packages',o.cache_dir/'packages',
                    '--use-lock-file',*(['--locked-mode']if lockfile.exists()else[]),'--disable-build-servers',*fixed])
                dependency=workspace/'packages.lock.json';shutil.copyfile(dependency,evidence/'packages.lock.json');report['dependency_lock_sha256']=sha(dependency)
                if lockfile.exists():require(sha(dependency)==sha(lockfile),'Restore changed committed dependency lock')
                dependencies=json.loads(dependency.read_text())['dependencies'];require(set(dependencies)=={'net8.0'},'Exact net8.0 target')
                selected={n.lower():v for n,v in dependencies['net8.0'].items()if n.lower().startswith('teaql.')}
                require(set(selected)==set(lock['packages']),'All five exact public TeaQL packages required')
                helper=own/'nuget-content-hash';helper.mkdir()
                for name in ['NuGetContentHash.cs','nuget-content-hash.csproj']:shutil.copyfile(CASE/name,helper/name)
                helper_project=helper/'nuget-content-hash.csproj'
                command('hash-helper-restore',[o.dotnet_bin,'restore',helper_project,'--configfile',config,'--packages',o.cache_dir/'packages','--disable-build-servers'])
                command('hash-helper-build',[o.dotnet_bin,'build',helper_project,'--no-restore','--disable-build-servers','-p:UseSharedCompilation=false','-m:2'])
                archives=[o.cache_dir/'packages'/name/'0.7.0'/(name+'.0.7.0.nupkg')for name in sorted(selected)]
                content=command('independent-content-hashes',[o.dotnet_bin,helper/'bin/Debug/net8.0/nuget-content-hash.dll',*archives])
                content_hashes=json.loads(next(line.removeprefix('NUGET_CONTENT_HASH ')for line in content.splitlines()if line.startswith('NUGET_CONTENT_HASH ')))
                verified={}
                for name,value in selected.items():
                    expected=lock['packages'][name];require(value['resolved']=='0.7.0'and value['contentHash']==expected['nuget_content_hash']
                        ==content_hashes[name+'.0.7.0.nupkg'],'Exact independently computed NuGet package content hash: '+name)
                    installed=o.cache_dir/'packages'/name/'0.7.0';package=installed/(name+'.0.7.0.nupkg')
                    require(sha(package)==expected['sha256']and base64.b64encode(hashlib.sha512(package.read_bytes()).digest()).decode()==expected['sha512_base64'],'Exact public installed archive bytes: '+name)
                    with zipfile.ZipFile(package)as bundle:
                        nuspec=next(n for n in bundle.namelist()if n.endswith('.nuspec'));metadata=ET.fromstring(bundle.read(nuspec));repository=next(n for n in metadata.iter()if n.tag.endswith('repository'))
                        require(repository.get('commit')=='a7c9f944172e5c983c2a34e7e0a14004f8b93978','Actual public source commit in NuGet metadata')
                        hashes={n:hashlib.sha256(bundle.read(n)).hexdigest()for n in bundle.namelist()if n.startswith('lib/')and not n.endswith('/')}
                        actual_files={str(f.relative_to(installed)):sha(f)for f in(installed/'lib').rglob('*')if f.is_file()}
                        require(actual_files==hashes and hashes,'Every public runtime library file required')
                    verified[name]={'version':value['resolved'],'contentHash':value['contentHash'],'archive_sha256':sha(package),'installed_library_sha256':hashes}
                report['published_runtime_packages']=verified
                build=[o.dotnet_bin,'build',project,'--configuration','Release','--no-restore','--disable-build-servers','-m:2',*fixed]
                command('original-workspace-build',build)
                shutil.copyfile(CASE/'school_native.cs',workspace/'Program.cs');command('native-build',build)
                binary=workspace/'bin/Release/net8.0/school-management-service-console.dll';require(binary.is_file(),'Actual managed consumer assembly required');report['binary_sha256']=sha(binary)
                database=evidence/'school.sqlite';identities=evidence/'identities.json';report['native_outcomes']=[];report['time_windows']={};report['independent_sql_states']=[]
                for label,phase in [('seed','seed'),('read-before','read'),('update','update'),('read-after','read')]:
                    before=sha(database)if database.exists()else None;start=time.time_ns()//1000000
                    output=command('native-'+label,[o.dotnet_bin,binary,phase,database,CASE/'school-java-fixture.json',identities])
                    report['time_windows'][label]={'before_ms':start,'after_ms':time.time_ns()//1000000}
                    values=[json.loads(line.removeprefix('SCHOOL_DOTNET_RESULT '))for line in output.splitlines()if line.startswith('SCHOOL_DOTNET_RESULT ')]
                    require(len(values)==1 and values[0]['status']=='PASS_NATIVE_ONLY'and values[0]['sqlite_fds_before_close']>0
                        and values[0]['sqlite_fds_after_close']==0 and values[0]['connection_pooling']is False,'Actual native result and unpooled owned close required')
                    if phase=='read':require(sha(database)==before,'Ordinary read changed original database bytes')
                    report['native_outcomes'].append(values[0]);database.chmod(0o600)
                    window=evidence/('time-window-'+label+'.json');write_json(window,report['time_windows']);checks=[]
                    for suffix,flags in [('normal',[]),('optimized',['-O'])]:
                        sql=command('sql-'+label+'-'+suffix,[sys.executable,*flags,CASE/'check_dotnet_school_database.py',database,
                            '--phase','initial'if label in ['seed','read-before']else'updated','--time-window',window])
                        checks.append(json.loads(next(line.removeprefix('SCHOOL_DOTNET_SQL ')for line in sql.splitlines()if line.startswith('SCHOOL_DOTNET_SQL '))))
                    require(checks[0]==checks[1]and checks[0]['status']=='PASS','Independent normal/optimized .NET SQL mismatch')
                    report['independent_sql_states'].append(checks[0])
                    for native,stored in zip(values[0]['schools'],checks[0]['tables']['school_data']['rows']):
                        require(all(native[k]==stored[k]for k in ['id','version','name','address','established_date','student_capacity'])
                            and native['platform_id']==stored['platform']and native['school_type_id']==stored['school_type']
                            and type(native['active'])is bool and native['active']==bool(stored['active']),'Complete typed E/SQL mismatch')
                        for field in ['create_time','update_time']:
                            match=re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.(\d{7})Z',native[field])
                            require(match is not None and match[2][3:]=='0000'and native[field+'_kind']=='Utc','Actual UTC DateTime with whole millisecond precision')
                            typed=datetime.strptime(match[1],'%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)+timedelta(milliseconds=int(match[2][:3]))
                            require(typed==datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(milliseconds=stored[field]),'Exact native .NET ticks/SQL milliseconds')
                write_json(evidence/'time-windows.json',report['time_windows'])
                require([v['business_events']for v in report['native_outcomes']]==[4,0,1,0]
                    and report['native_outcomes'][0]['blank_audit_rejection'],'Exact business events and actual blank-audit rejection')
                states=report['independent_sql_states'];require(states[0]==states[1]and states[2]==states[3],'Read changed complete SQL state')
                old,new=states[0]['tables'],states[2]['tables'];require(all(old[k]==new[k]for k in ['platform_data','school_type_data','teaql_id_space','teaql_business_id_space']),'School edit changed another table')
                expected=dict(old['school_data']['rows'][0]);expected.update(address=new['school_data']['rows'][0]['address'],version=2,update_time=new['school_data']['rows'][0]['update_time'])
                require(new['school_data']['rows']==[expected,old['school_data']['rows'][1]],'Unrelated School field changed')
                require(report['source_sha256']=={n:sha(CASE/n)for n in sources},'Source changed during native run')
                report.update(status='PASS_NATIVE_AND_SQL',native_business_processes=4,independent_sql_processes=8,database_sha256=sha(database),
                    scope='Actual exact public .NET0.7.0/net8.0/Linux/SQLite native and SQL development task. Corruption controls and cold tutorial reader pending. Pooling explicitly disabled; no pooled host or other runtime/provider qualification.')
            finally:
                snapshot=evidence/'application-source.tar.gz'
                with tarfile.open(snapshot,'w:gz')as bundle:
                    for name in sources:bundle.add(CASE/name,arcname=name)
                report['application_source_archive_sha256']=sha(snapshot)
                report['scratch_logical_bytes_before_cleanup']=sum(f.stat().st_size for f in own.rglob('*')if f.is_file())
    except Exception as error:report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-dotnet')).exists();write_json(o.report,report)
        print(json.dumps({k:report.get(k)for k in ['status','error','scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS_NATIVE_AND_SQL'else 1


if __name__=='__main__':sys.exit(main())
