#!/usr/bin/env python3
"""Run an isolated public Rust recovery consumer; retain DB/diagnostics, clean scratch."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
from verify import CASE, sha
from verify_deletion import snapshot
from check_database import require

ASSIST=['ensure-schema','runtime-custom/customer_order','write/customer_order','query/customer_order',
        'expression/customer_order','query/customer_order.id','query/customer_order.version',
        'query/customer_order.order_number','query/commerce_platform','expression/commerce_platform',
        'query/commerce_platform.id','debug/customer_order']
TEAQL={'teaql-core','teaql-macros','teaql-runtime','teaql-sql','teaql-data-service','teaql-provider-sqlite'}


def verify(options, report, evidence):
    require(shutil.disk_usage(evidence).free>=5*1024**3,'Need 5 GiB free before Rust build')
    sources=['order_recovery.rs','rust-recovery.Cargo.toml','verify_rust_recovery.py','verify.py','verify_deletion.py','check_database.py']
    lock=CASE/'rust-recovery.Cargo.lock'
    if lock.exists():sources.append(lock.name)
    report.update(source_sha256={n:sha(CASE/n) for n in sources},model_source_sha256=sha(CASE/'model.xml'),profile_model='model.xml',dependency_lock_mode='committed-input' if lock.exists() else 'initial-resolution-development')
    target=options.target_dir.resolve();require(target!=Path('/home/philip/shared-cargo-target'),'Never build into the inherited shared target')
    target.mkdir(parents=True,exist_ok=True);report['target_directory']=str(target)
    env={**os.environ,'CARGO_TARGET_DIR':str(target),'CARGO_INCREMENTAL':'0','CARGO_PROFILE_DEV_DEBUG':'0',
         'TEAQL_TELEMETRY_ENABLED':'false','TOKIO_WORKER_THREADS':'2'}
    skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR');cli=os.environ.get('TEAQL_CLI','cargo-teaql')
    with tempfile.TemporaryDirectory(prefix='teaql-order-rust-recovery-') as own, ExitStack() as finalizers:
        scratch=Path(own);report['_scratch']=own;model=scratch/'model.xml';shutil.copyfile(CASE/'model.xml',model)
        (scratch/'tmp').mkdir();env['TMPDIR']=str(scratch/'tmp')
        if not skill:
            from xml.etree import ElementTree as ET
            tree=ET.parse(model)
            for key in ['agent','agent_version','llm_provider','llm_model','skill_version']:tree.getroot().set(key,'unknown')
            tree.write(model,encoding='utf-8',xml_declaration=True)
        def run(label, argv, cwd=scratch, timeout=600):
            argv=[str(v) for v in argv];process=subprocess.Popen(argv,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
            timed_out=False
            try:stdout,stderr=process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out=True;os.killpg(process.pid,signal.SIGTERM)
                try:stdout,stderr=process.communicate(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL);stdout,stderr=process.communicate()
            output=stdout+stderr;log=evidence/(label+'.log');log.write_text(output)
            report['commands'].append({'step':label,'argv':argv,'exit_code':process.returncode,'timed_out':timed_out,'log_sha256':sha(log)})
            require(not timed_out and process.returncode==0,label+' failed:\n'+output);print('PASS '+label,flush=True);return stdout
        def teaql(label, action, extra=()):
            if skill:run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            return run(label,[cli,'--endpoint-prefix','https://api.teaql.io/latest/','--input',model,action,*extra])
        require(run('client',[cli,'--version']).strip()=='teaql 2.0.14','Use pinned client');report['rustc']=run('rustc',['rustc','--version']).strip();report['cargo']=run('cargo',['cargo','--version']).strip()
        marker=target/'.case003-owner.json';expected={'owner':'case003-order-recovery','rustc':report['rustc'],'teaql':'8.3.0','debug':0,'incremental':False}
        if marker.exists():require(json.loads(marker.read_text())==expected,'Use a compatible owned target directory')
        else:
            require(not any(target.iterdir()),'Refuse a nonempty target without the case ownership marker')
            marker.write_text(json.dumps(expected,indent=2)+'\n')
        report['deployed_components']=run('deployed-components',[cli,'version']);evaluated=teaql('evaluate','evaluate');counts={}
        for key in ['Errors','Warnings','Suggestions']:
            found=re.search(r'\*\*'+key+r'\*\*:\s*(\d+)',evaluated);require(found is not None,'Malformed evaluation');counts[key.lower()]=int(found[1])
        require(not any(counts.values()),'Repair model before generation');report['evaluation']=counts;shutil.copyfile(model,evidence/'evaluated-model.xml')
        library=scratch/'rust-lib-core';app=scratch/'rust-app-console'
        if options.generator_checkout:
            generator=options.generator_checkout.resolve()
            require(not run('generator-dirty',['git','status','--porcelain'],cwd=generator).strip(),'Source candidate must be committed and clean')
            report['generator_source_candidate']={'commit':run('generator-commit',['git','rev-parse','HEAD'],cwd=generator).strip(),
                'public_generator_qualified':False,'runtime_override':False}
            teaql('generate-workspace','rust-app-console',['--output',app])
            require(not library.exists(),'Source candidate must be generated into a fresh library directory')
            if skill:run('stamp-source-generation',[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            # Local producer test exports its ordinary output; no emitted-file patches.
            env['JAVA_HOME']='/usr/lib/jvm/java-17-openjdk-amd64'
            env['PATH']=env['JAVA_HOME']+'/bin:'+env['PATH']
            run('generate-library-source',['mvn','-B','-pl','generator','-am',
                '-Dtest=RustRepeatedCandidateGenerationTest','-Dsurefire.failIfNoSpecifiedTests=false','-Dexec.skip=true',
                '-Dteaql.video.model='+str(model),'-Dteaql.video.library.dir='+str(library),'test'],cwd=generator,timeout=1800)
            require(not run('generator-dirty-after',['git','status','--porcelain'],cwd=generator).strip(),'Source generator files changed during verification')
        else:
            teaql('generate-library','rust-lib-core',['--output',library]);teaql('generate-workspace','rust-app-console',['--output',app])
        report['generated_instructions']={n:(app/n).read_text() for n in ['AGENTS.md','README.md','Cargo.toml']}
        report['generated_library_cargo']=(library/'lib/Cargo.toml').read_text()
        original={str(p.relative_to(library)):sha(p) for p in library.rglob('*') if p.is_file()}
        def retain_final_integrity():
            changed=[]
            for name,digest in original.items():
                try:unchanged=(library/name).is_file() and sha(library/name)==digest
                except OSError:unchanged=False
                if not unchanged:changed.append(name)
            report['generated_files_changed']=changed
            report['generated_files_unchanged']=len(original)-len(changed)
            report['scratch_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())
        finalizers.callback(retain_final_integrity)
        for action in ASSIST:teaql('assist-'+action.replace('/','-').replace('.','-'),'rust-assist-'+action)
        shutil.copyfile(CASE/'order_recovery.rs',app/'src/main.rs');shutil.copyfile(CASE/'rust-recovery.Cargo.toml',app/'Cargo.toml')
        if lock.exists():shutil.copyfile(lock,app/'Cargo.lock')
        else:run('resolve-lock',['cargo','generate-lockfile','--manifest-path',app/'Cargo.toml'])
        shutil.copyfile(app/'Cargo.lock',evidence/'consumer-Cargo.lock');report['consumer_lock_sha256']=sha(app/'Cargo.lock')
        def cleanup_owned_packages():
            active_failure=sys.exc_info()[0] is not None
            before=sum(p.stat().st_size for p in target.rglob('*') if p.is_file())
            try:
                run('cleanup-owned-consumer-packages',['cargo','clean','--manifest-path',app/'Cargo.toml',
                    '-p','case003-order-recovery','-p','order-processing-service-core'])
                after=sum(p.stat().st_size for p in target.rglob('*') if p.is_file())
                report['owned_package_cleanup']={'status':'PASS','removed_bytes':before-after,
                    'runtime_dependency_cache_retained_bytes':after,'shared_target_touched':False}
            except (OSError,RuntimeError) as error:
                report['owned_package_cleanup']={'status':'FAIL','error':str(error),'shared_target_touched':False}
                if not active_failure:raise
        finalizers.callback(cleanup_owned_packages)
        metadata=json.loads(run('cargo-metadata',['cargo','metadata','--format-version','1','--locked','--manifest-path',app/'Cargo.toml']))
        packages=[{'name':p['name'],'version':p['version'],'source':p['source']} for p in metadata['packages'] if p['name'].startswith('teaql-')]
        require({p['name'] for p in packages}==TEAQL,'Unexpected/missing TeaQL runtime packages')
        require(all(p['version']=='8.3.0' and p['source'] and p['source'].startswith('registry+') for p in packages),'Runtime source must be exact public 8.3.0 registry artifacts')
        report['runtime_packages']=packages
        run('build',['cargo','build','--locked','--manifest-path',app/'Cargo.toml','--jobs','2'],timeout=1800)
        binary=target/'debug/case003-order-recovery';require(binary.is_file(),'Missing built application');report['binary_sha256']=sha(binary)
        db=evidence/'recovery.sqlite';report['cases']=[];initial=None;deleted=None;recovered=None
        for phase in ['seed','delete','mark-only','recover','restart']:
            output=run(phase,[binary,db,phase]);values=[json.loads(v.removeprefix('ORDER_RUST_RECOVERY_RESULT ')) for v in output.splitlines() if v.startswith('ORDER_RUST_RECOVERY_RESULT ')]
            require(len(values)==1 and values[0]['status']=='PASS','Require completed native phase');report['cases'].append(values[0]);current=snapshot(db)
            if phase=='seed':
                initial=current;require([len(current[t]['rows']) for t in ['commerce_platform_data','order_status_data','customer_order_data','order_item_data']]==[1,3,1,0],'Exact independent recovery fixture row counts')
                order=dict(zip(current['customer_order_data']['columns'],current['customer_order_data']['rows'][0]));root=current['commerce_platform_data'];root_id=root['rows'][0][root['columns'].index('id')]
                for key,value in {'commerce_platform':root_id,'order_status':1001,'order_number':'ORD-RECOVERY-1001','buyer_reference':'BUYER-RECOVERY','currency_code':'USD','total_minor':0,'order_note':'Retain this original Order','version':1}.items():require(order[key]==value,'Independent seed mismatch: '+key)
            else:
                require(initial is not None,'Missing seed snapshot')
                for table,data in initial.items():
                    actual=current[table];require(data['columns']==actual['columns'] and len(data['rows'])==len(actual['rows']),'Physical rows/schema changed')
                    if table!='customer_order_data':require(data==actual,'Unrelated root/constants/items changed: '+table)
                    else:
                        before=dict(zip(data['columns'],data['rows'][0]));after=dict(zip(actual['columns'],actual['rows'][0]))
                        for key in before:
                            if key=='version':require(after[key]<0 if phase in ['delete','mark-only'] else after[key]==3,'Independent authoritative version mismatch')
                            elif key=='order_note' and phase in ['recover','restart']:require(after[key]=='Recovered original Order','Independent recovery note')
                            elif key=='update_time' and phase in ['recover','restart']:pass
                            else:require(before[key]==after[key],'Retained Order value changed: '+key)
                if phase=='delete':deleted=current
                if phase=='mark-only':require(current==deleted,'Unsaved recovery changed storage')
                if phase=='recover':recovered=current
                if phase=='restart':require(current==recovered,'New process changed recovered state')
            report.setdefault('independent_snapshots',{})[phase]=current
        require(all((library/n).is_file() and sha(library/n)==d for n,d in original.items()),'Generated library changed');report['generated_files_unchanged']=len(original)
        report['database_sha256']=sha(db);report['scratch_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--skill-dir',type=Path);p.add_argument('--target-dir',type=Path,default=CASE/'.case-runs/rust-target-8.3.0-debug0');p.add_argument('--generator-checkout',type=Path,help='Explicit committed source candidate; never a public generator PASS');options=p.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Choose fresh report/evidence paths')
    evidence.mkdir(parents=True);r={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),'scope':'Public Rust 8.3.0 packages / Linux / SQLite root Order recovery; no Python recovery, child graph or inheritance qualification','commands':[]}
    if options.generator_checkout:r['scope']='Explicit source-generator candidate with public Rust 8.3.0 runtime packages / Linux / SQLite root Order recovery; public generator result remains separately FAIL'
    try:verify(options,r,evidence);r['status']='PASS'
    except (OSError,RuntimeError,ValueError) as error:r['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in r:r['scratch_removed']=not Path(r.pop('_scratch')).exists()
        if not r.get('scratch_removed'):r['status']='FAIL'
        r['stable_target_retained_for_compatible_followups']=str(options.target_dir.resolve())
        options.report.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({'status':r['status'],'report':str(options.report),'scratch_removed':r.get('scratch_removed')}),flush=True)
    return 0 if r['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
