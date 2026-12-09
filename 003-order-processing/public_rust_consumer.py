"""Owned published Rust consumer lifecycle for the minimal record-recovery profile."""
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET
from verify import CASE,sha
from check_database import require

ASSIST=['ensure-schema','runtime-custom/customer_order','write/customer_order','query/customer_order',
        'expression/customer_order','query/customer_order.id','query/customer_order.version',
        'query/customer_order.order_number','query/commerce_platform','expression/commerce_platform',
        'query/commerce_platform.id','debug/customer_order']
TEAQL={'teaql-core','teaql-macros','teaql-runtime','teaql-sql','teaql-data-service','teaql-provider-sqlite'}


@contextmanager
def consumer(options,report,evidence):
    require(shutil.disk_usage(evidence).free>=5*1024**3,'Need 5 GiB free')
    sources=['record_recovery.rs','record-recovery.Cargo.toml','model-record-recovery.xml',
             'record-recovery-model-source.json','public_rust_consumer.py','verify_record_recovery.py','verify.py','check_database.py']
    lock=CASE/'record-recovery.Cargo.lock'
    if lock.exists():sources.append(lock.name)
    report.update(source_sha256={n:sha(CASE/n) for n in sources},model_source_sha256=sha(CASE/'model-record-recovery.xml'),profile_model='model-record-recovery.xml',
                  dependency_lock_mode='committed-input' if lock.exists() else 'initial-resolution-development')
    target=options.target_dir.resolve();require(target!=Path('/home/philip/shared-cargo-target'),'Never use the inherited shared target')
    target.mkdir(parents=True,exist_ok=True);report['target_directory']=str(target)
    env={**os.environ,'CARGO_TARGET_DIR':str(target),'CARGO_INCREMENTAL':'0','CARGO_PROFILE_DEV_DEBUG':'0',
         'TEAQL_TELEMETRY_ENABLED':'false','TOKIO_WORKER_THREADS':'2'}
    skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR');cli=os.environ.get('TEAQL_CLI','cargo-teaql')
    with tempfile.TemporaryDirectory(prefix='teaql-public-order-record-') as own, ExitStack() as finalizers:
        scratch=Path(own);report['_scratch']=own;model=scratch/'model.xml';shutil.copyfile(CASE/'model-record-recovery.xml',model)
        (scratch/'tmp').mkdir();env['TMPDIR']=str(scratch/'tmp')
        if not skill:
            tree=ET.parse(model)
            for key in ['agent','agent_version','llm_provider','llm_model','skill_version']:tree.getroot().set(key,'unknown')
            tree.write(model,encoding='utf-8',xml_declaration=True)
        def run(label,argv,cwd=scratch,timeout=600):
            argv=[str(v) for v in argv];process=subprocess.Popen(argv,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
            timed_out=False
            try:stdout,stderr=process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out=True;os.killpg(process.pid,signal.SIGTERM)
                try:stdout,stderr=process.communicate(timeout=15)
                except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);stdout,stderr=process.communicate()
            log=evidence/(label+'.log');log.write_text(stdout+stderr);report['commands'].append({'step':label,'argv':argv,'exit_code':process.returncode,'timed_out':timed_out,'log_sha256':sha(log)})
            require(not timed_out and process.returncode==0,label+' failed:\n'+stdout+stderr);print('PASS '+label,flush=True);return stdout
        def teaql(label,action,extra=()):
            if skill:run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            return run(label,[cli,'--endpoint-prefix','https://api.teaql.io/latest/','--input',model,action,*extra])
        require(run('client',[cli,'--version']).strip()=='teaql 2.0.14','Use pinned client')
        report['rustc']=run('rustc',['rustc','--version']).strip();report['cargo']=run('cargo',['cargo','--version']).strip()
        marker=target/'.case003-owner.json';expected={'owner':'case003-order-recovery','rustc':report['rustc'],'teaql':'8.3.0','debug':0,'incremental':False}
        if marker.exists():require(json.loads(marker.read_text())==expected,'Use a compatible owned target directory')
        else:
            require(not any(target.iterdir()),'Refuse a nonempty target without the case ownership marker')
            marker.write_text(json.dumps(expected,indent=2)+'\n')
        report['deployed_components']=run('deployed-components',[cli,'version']);evaluated=teaql('evaluate','evaluate');counts={}
        for key in ['Errors','Warnings','Suggestions']:
            found=re.search(r'\*\*'+key+r'\*\*:\s*(\d+)',evaluated);require(found is not None,'Malformed evaluation');counts[key.lower()]=int(found[1])
        require(not any(counts.values()),'Repair all diagnostics before generation');report['evaluation']=counts;shutil.copyfile(model,evidence/'evaluated-model.xml')
        library=scratch/'rust-lib-core';app=scratch/'rust-app-console';teaql('generate-library','rust-lib-core',['--output',library]);teaql('generate-workspace','rust-app-console',['--output',app])
        report['generated_instructions']={n:(app/n).read_text() for n in ['AGENTS.md','README.md','Cargo.toml']};report['generated_library_cargo']=(library/'lib/Cargo.toml').read_text()
        original={str(p.relative_to(library)):sha(p) for p in library.rglob('*') if p.is_file()}
        def integrity():
            changed=[]
            for n,digest in original.items():
                try:ok=(library/n).is_file() and sha(library/n)==digest
                except OSError:ok=False
                if not ok:changed.append(n)
            report['generated_files_changed']=changed;report['generated_files_unchanged']=len(original)-len(changed)
            report['scratch_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())
        finalizers.callback(integrity)
        for action in ASSIST:teaql('assist-'+action.replace('/','-').replace('.','-'),'rust-assist-'+action)
        shutil.copyfile(CASE/'record_recovery.rs',app/'src/main.rs');shutil.copyfile(CASE/'record-recovery.Cargo.toml',app/'Cargo.toml')
        if lock.exists():shutil.copyfile(lock,app/'Cargo.lock')
        else:run('resolve-lock',['cargo','generate-lockfile','--manifest-path',app/'Cargo.toml'])
        shutil.copyfile(app/'Cargo.lock',evidence/'consumer-Cargo.lock');report['consumer_lock_sha256']=sha(app/'Cargo.lock')
        def cleanup():
            failed=sys.exc_info()[0] is not None;before=sum(p.stat().st_size for p in target.rglob('*') if p.is_file())
            try:
                run('cleanup-owned-record-packages',['cargo','clean','--manifest-path',app/'Cargo.toml','-p','case003-order-record-recovery','-p','order-record-recovery-service-core'])
                after=sum(p.stat().st_size for p in target.rglob('*') if p.is_file());report['owned_package_cleanup']={'status':'PASS','removed_logical_file_bytes':before-after,'runtime_dependency_cache_retained_logical_bytes':after,'shared_target_touched':False}
            except (OSError,RuntimeError) as error:
                report['owned_package_cleanup']={'status':'FAIL','error':str(error)}
                if not failed:raise
        finalizers.callback(cleanup)
        metadata=json.loads(run('cargo-metadata',['cargo','metadata','--format-version','1','--locked','--manifest-path',app/'Cargo.toml']))
        packages=[{'name':p['name'],'version':p['version'],'source':p['source']} for p in metadata['packages'] if p['name'].startswith('teaql-')]
        require({p['name'] for p in packages}==TEAQL and all(p['version']=='8.3.0' and p['source'] and p['source'].startswith('registry+') for p in packages),'Only exact public 8.3.0 runtime artifacts qualify');report['runtime_packages']=packages
        run('build',['cargo','build','--locked','--manifest-path',app/'Cargo.toml','--jobs','2'],timeout=1800)
        binary=target/'debug/case003-order-record-recovery';require(binary.is_file(),'Missing application binary');report['binary_sha256']=sha(binary)
        yield binary,run
        require(all((library/n).is_file() and sha(library/n)==digest for n,digest in original.items()),'Generated library changed')
