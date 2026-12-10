#!/usr/bin/env python3
"""Compile the public Rust School consumer; retain native results pending full SQL gates."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile
from java_source_support import require, run, sha, write_json
CASE=Path(__file__).resolve().parent
SOURCES=['model.xml','school_native.rs','school-rust.Cargo.toml','rust-release-lock.json',
    'discover_rust_school.py','probe_rust_school.py','java_source_support.py','school-java-fixture.json']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['discovery','skill-dir','target-dir','report']:p.add_argument('--'+key,type=Path,required=True)
    o=p.parse_args()
    for key,value in vars(o).items():setattr(o,key,value.resolve())
    evidence=o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists():p.error('Preserve prior native evidence')
    evidence.mkdir(parents=True,mode=0o700)
    lockfile=CASE/'school-rust.Cargo.lock'
    sources=SOURCES+([lockfile.name]if lockfile.exists()else[])
    report={'status':'FAIL','commands':[],'runtime_origin':'release','source_sha256':{n:sha(CASE/n)for n in sources},
        'model_source_sha256':sha(CASE/'model.xml'),'dependency_lock_mode':'committed-input'if lockfile.exists()else'initial-resolution-development'}
    try:
        require(shutil.disk_usage(evidence).free>5*1024**3,'Need5GiB before native compilation')
        lock=json.loads((CASE/'rust-release-lock.json').read_text());discovery=json.loads((o.discovery/'result.json').read_text())
        require(discovery['status']=='PASS' and discovery['evaluation']=={'errors':0,'warnings':0,'suggestions':0}
            and discovery['fresh_model_operations']==24 and discovery['generator_origin']=='public-service', 'Complete public School generation and fresh progressive Rust Assist required')
        require(discovery['source_lock_sha256']==sha(CASE/'rust-release-lock.json') and discovery['model_source_sha256']==sha(CASE/'model.xml'),'Source/model lock drift')
        env={**os.environ,'CARGO_TARGET_DIR':str(o.target_dir),'CARGO_INCREMENTAL':'0','CARGO_PROFILE_DEV_DEBUG':'0',
            'TEAQL_TELEMETRY_ENABLED':'false','TOKIO_WORKER_THREADS':'2','PYTHONDONTWRITEBYTECODE':'1'}
        for name in ['RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CARGO_BUILD_RUSTFLAGS','CARGO_BUILD_TARGET','RUSTC']:env.pop(name,None)
        actual=json.loads(run(report,evidence,'actual-host',[sys.executable,o.skill_dir/'scripts/model_provenance.py','capture'],CASE,env))
        require(all(all(stamp['discovery'][k]==actual[k]for k in ['actor','session_id','turn_id'])for stamp in discovery['stamps']),'Actual host mismatch in model operations')
        report.update(current_host_matches_all_model_operations=True,fresh_model_operations=24,
            evaluation=discovery['evaluation'],model_uuid=discovery['model_uuid'])
        o.target_dir.mkdir(parents=True,exist_ok=True);marker=o.target_dir/'.case002-rust-owner.json'
        expected={'owner':'case002-school-rust-native','rustc':lock['rustc'],'runtime':lock['runtime_release'],'debug':0,'incremental':False}
        if marker.exists():require(json.loads(marker.read_text())==expected,'Compatible owned target required')
        else:
            require(not any(o.target_dir.iterdir()),'Refuse unmarked nonempty target');write_json(marker,expected)
        report['target_directory']=str(o.target_dir)
        archive=o.discovery/'generated-workspaces.tar.gz';require(sha(archive)==discovery['generated_archive_sha256'],'Generated archive drift')
        with tempfile.TemporaryDirectory(prefix='teaql-case002-rust-native-')as directory:
            own=Path(directory);report['registered_disposable_root']=directory
            native_tmp=own/'native-temp';native_tmp.mkdir();env['TMPDIR']=str(native_tmp)
            with tarfile.open(archive)as bundle:
                for item in bundle.getmembers():require(not item.issym()and not item.islnk()and(own/item.name).resolve().is_relative_to(own),'Archive path escape')
                bundle.extractall(own)
            workspace=own/'rust-app-console';library=own/'rust-lib-core'
            original={str(path.relative_to(own)):sha(path)for base in [library,workspace]for path in base.rglob('*')if path.is_file()}
            require(original==discovery['workspace_files_sha256'],'Exact original public workspaces required')
            sdk=discovery['generated_library_sha256'];report['generated_library_files']=len(sdk)
            def command(label,args,timeout=1800):
                try:return run(report,evidence,label,args,workspace,env,timeout=timeout)
                finally:
                    after={str(path.relative_to(own)):sha(path)for path in library.rglob('*')if path.is_file()}
                    report.update(generated_library_unchanged=after==sdk,scratch_logical_bytes_before_cleanup=sum(path.stat().st_size for path in own.rglob('*')if path.is_file()))
                    require(after==sdk,'Generated library changed at '+label)
            def metadata(label):
                value=json.loads(command(label,['cargo','metadata','--format-version','1','--locked','--manifest-path',workspace/'Cargo.toml']))
                packages=[{'name':v['name'],'version':v['version'],'source':v['source']}for v in value['packages']if v['name'].startswith('teaql-')]
                require({v['name']for v in packages}==set(lock['packages']) and all(v['version']==lock['runtime_release'] and v['source']and v['source'].startswith('registry+')for v in packages),'All six exact public registry artifacts required')
                text=(workspace/'Cargo.lock').read_text();observed={}
                for block in re.split(r'\n\[\[package\]\]\n',text):
                    fields=dict(re.findall(r'^(name|version|source|checksum) = "([^"]+)"$',block,re.M))
                    if fields.get('name')in lock['packages']:
                        public=lock['packages'][fields['name']];require(fields['version']==public['version']and fields['checksum']==public['checksum'],'Exact public crate checksum required');observed[fields['name']]=fields['checksum']
                require(set(observed)==set(lock['packages']),'Every public checksum required');return packages,observed
            require(command('rustc',['rustc','--version']).startswith('rustc '+lock['rustc']+' '),'Exact rustc')
            require(command('cargo',['cargo','--version']).startswith('cargo '+lock['cargo']+' '),'Exact cargo')
            command('original-resolve',['cargo','generate-lockfile','--manifest-path',workspace/'Cargo.toml'])
            metadata('original-public-metadata')
            original_build_passed=False;consumer_installed=False
            try:
                command('original-workspace-build',['cargo','build','--locked','--manifest-path',workspace/'Cargo.toml','--jobs','2'])
                original_build_passed=True
                command('cleanup-original-application',['cargo','clean','--manifest-path',workspace/'Cargo.toml','-p','school-management-service-core-workspace'])
                shutil.copyfile(CASE/'school_native.rs',workspace/'src/main.rs');shutil.copyfile(CASE/'school-rust.Cargo.toml',workspace/'Cargo.toml');consumer_installed=True
                if lockfile.exists():shutil.copyfile(lockfile,workspace/'Cargo.lock')
                else:command('consumer-resolve',['cargo','generate-lockfile','--manifest-path',workspace/'Cargo.toml'])
                shutil.copyfile(workspace/'Cargo.lock',evidence/'consumer-Cargo.lock');report['consumer_lock_sha256']=sha(evidence/'consumer-Cargo.lock')
                packages,checksums=metadata('consumer-public-metadata');report.update(runtime_packages=packages,published_crate_checksums=checksums)
                command('native-build',['cargo','build','--locked','--manifest-path',workspace/'Cargo.toml','--jobs','2'])
                binary=o.target_dir/'debug/case002-school-native';require(binary.is_file(),'Actual consumer binary required');report['binary_sha256']=sha(binary)
                database=evidence/'school.sqlite';identities=evidence/'identities.json';report['native_outcomes']=[]
                for label,phase in [('seed','seed'),('read-before','read'),('update','update'),('read-after','read')]:
                    before=sha(database)if database.exists()else None
                    output=command('native-'+label,[binary,phase,database,CASE/'school-java-fixture.json',identities])
                    values=[json.loads(line.removeprefix('SCHOOL_RUST_RESULT '))for line in output.splitlines()if line.startswith('SCHOOL_RUST_RESULT ')]
                    require(len(values)==1 and values[0]['status']=='PASS_NATIVE_ONLY' and values[0]['sqlite_fds_before_drop']>0
                        and values[0]['sqlite_fds_after_drop']==0,'Actual typed native result and SQLite handle lifetime required')
                    if phase=='read':require(sha(database)==before,'Ordinary read changed original SQLite bytes')
                    report['native_outcomes'].append(values[0]);database.chmod(0o600)
                require(report['source_sha256']=={n:sha(CASE/n)for n in sources},'Source changed during native run')
                report.update(status='PASS_NATIVE_ONLY_SQL_PENDING',database_sha256=sha(database),native_business_processes=4,
                    scope='Actual published Rust8.3.1/Linux/SQLite full School native phases only. Complete independent SQL,corruption,reader and tutorial pending; not a qualified final episode example.')
            finally:
                was_failing=sys.exc_info()[0]is not None
                try:
                    names=['case002-school-native','school-management-service-core']if consumer_installed else ['school-management-service-core-workspace','school-management-service-core']
                    command('cleanup-owned-school-packages',['cargo','clean','--manifest-path',workspace/'Cargo.toml',*[v for name in names for v in ['-p',name]]])
                    report['owned_package_cleanup']='PASS'
                except Exception as error:
                    report['owned_package_cleanup_error']=str(error)
                    if not was_failing:raise
    except Exception as error:report['error']=str(error)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-rust-native')).exists();write_json(o.report,report)
        print(json.dumps({k:report.get(k)for k in ['status','error','scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS_NATIVE_ONLY_SQL_PENDING'else 1


if __name__=='__main__':sys.exit(main())
