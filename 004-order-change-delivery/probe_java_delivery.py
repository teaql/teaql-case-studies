#!/usr/bin/env python3
"""Development native publisher/receiver/recovery probe; source candidates are never public release passes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
import sqlite3
CASE=Path(__file__).resolve().parent
ACTOR={'agent','agent_version','llm_provider','llm_model','skill_version'}


def require(ok,message):
    if not ok:raise RuntimeError(message)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def semantic(element):
    return element.tag,sorted((k,v)for k,v in element.attrib.items()if k not in ACTOR),[semantic(c)for c in element]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--discovery',type=Path,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--maven',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);p.add_argument('--java-home',type=Path,required=True);p.add_argument('--runtime-profile',choices=['release','source'],default='release');p.add_argument('--source-build',type=Path);p.add_argument('--runtime-config',type=Path);p.add_argument('--kit',type=Path);p.add_argument('--prepare-dependencies-only',action='store_true');o=p.parse_args();o.report=o.report.resolve();e=o.report.with_suffix('.evidence')
    if o.report.exists()or e.exists():p.error('Preserve prior native evidence; choose a new report')
    e.mkdir(mode=0o700,parents=True);report=dict(status='FAIL',scope='SOURCE DEVELOPMENT ONLY: actual separate JVM delivery, rollback, restart and snapshot/tail. No published-package qualification.',commands=[],source_sha256={n:sha(CASE/n)for n in ['model.xml','order-fixture.json','CommittedOrderApp.java','WorkspaceTeaQLDatabase.java','CommittedDeliveryApp.java','probe_java_delivery.py']})
    try:
        d=o.discovery.resolve();proof=json.loads((d/'result.json').read_text());require(proof['status']=='PASS'and proof['evaluation']=={'Errors':0,'Warnings':0,'Suggestions':0},'Complete corrected discovery/evaluation required')
        submitted=ET.parse(d/'submitted-model.xml').getroot();original=ET.parse(CASE/'model.xml').getroot();require(semantic(submitted)==semantic(original),'Complete model unchanged except fresh declared actor')
        require(all(x['original_exit_code']==0 for x in proof['commands'])and len({x['submitted_model_sha256']for x in proof['stamps']})==1,'Fresh stable caller/model and all actual Assist operations required')
        require(sha(d/'submitted-model.xml')==proof['submitted_model_sha256'],'Exact submitted model identity')
        archive=d/'generated-workspace.tar.gz';require(sha(archive)==proof['generated_archive_sha256'],'Exact generated source fixture archive')
        require(shutil.disk_usage(e).free>8*1024**3,'Need8GiB before native build')
        report.update(model_uuid=original.get('model_uuid'),model_source_sha256=sha(CASE/'model.xml'),submitted_model_sha256=proof['submitted_model_sha256'],discovery_receipt_sha256=sha(d/'result.json'),runtime_version='6.4.0',maven_cache=str(o.cache.resolve()))
        profile={'profile':'java-sqlite-explicit-utc-localdatetime-millis-v1','business_zone':'UTC','submitted_model_sha256':proof['submitted_model_sha256']}
        accepted_hash=hashlib.sha256(json.dumps(profile,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        report.update(runtime_origin=o.runtime_profile,accepted_semantic_profile=profile,accepted_model_hash='sha256:'+accepted_hash)
        if proof.get('generator_origin')=='source':
            require(o.runtime_profile=='source','A source-generated SDK is never a public-generator/package pass')
            generator_build=Path(proof['generator_source_build'])
            require(sha(generator_build)==proof['generator_source_build_sha256'],'Exact generator build receipt')
            generated=json.loads(generator_build.read_text())
            require(generated['status']=='PASS'and generated['profile']=='SOURCE-CANDIDATE-NOT-PUBLISHED','Passing source generator regression required')
            require(generated['source_commit']==proof['generator_source_commit'],'Exact source generator identity')
            require(subprocess.check_output(['git','rev-parse','HEAD'],cwd=generated['source_checkout'],text=True).strip()==generated['source_commit']
                and not subprocess.check_output(['git','status','--porcelain'],cwd=generated['source_checkout']),'Clean exact source generator candidate')
            generator_jar=Path(generated['source_maven_cache'])/'io/teaql/generator/1.1.0/generator-1.1.0.jar'
            require(sha(generator_jar)==proof['generator_artifact_sha256'],'Exact source generator artifact')
            report.update(generator_origin='source',generator_source_commit=proof['generator_source_commit'],generator_source_build_sha256=sha(generator_build),generator_artifact_sha256=sha(generator_jar))
        if o.runtime_profile=='source':
            require(o.source_build and o.runtime_config and o.kit,'Source profile needs exact build receipt/config/current Kit')
            built=json.loads(o.source_build.read_text());require(built['status']=='PASS'and built['profile']=='SOURCE-CANDIDATE-NOT-PUBLISHED','Verified source build, never public-package relabel')
            require(Path(built['source_maven_cache']).resolve()==o.cache.resolve(),'Exact isolated source dependency store')
            commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=built['source_checkout'],text=True).strip()
            require(commit==built['source_commit']and not subprocess.check_output(['git','status','--porcelain'],cwd=built['source_checkout']),'Clean exact committed source candidate')
            for name,h in built['source_artifacts'].items():require(sha(o.cache/name)==h,'Selected source jar drift: '+name)
            report.update(source_commit=commit,source_build_receipt_sha256=sha(o.source_build),source_artifacts=built['source_artifacts'])

        env={**os.environ,'JAVA_HOME':str(o.java_home.resolve()),'MAVEN_SKIP_RC':'true','TEAQL_TELEMETRY_ENABLED':'false','PYTHONDONTWRITEBYTECODE':'1'}
        for key in ['MAVEN_ARGS','MAVEN_OPTS','JAVA_TOOL_OPTIONS','JDK_JAVA_OPTIONS']:env.pop(key,None)
        require(o.kit is not None,'Current Kit required for actual-host verification')
        host_env={**env,'TEAQL_SKILL_DIR':str(o.kit/'skills/build-teaql-app')}
        actual=subprocess.run([sys.executable,str(o.kit/'skills/build-teaql-app/scripts/model_provenance.py'),'capture'],
            capture_output=True,timeout=60,check=True,env=host_env)
        current=json.loads(actual.stdout)
        for stamp in proof['stamps']:
            require(all(stamp['discovery'][key]==current[key]for key in ['actor','session_id','turn_id']),
                'Discovery must match the actual current nested actor/session/turn, not inherited tmux identity')
        host_file=e/'actual-host-provenance.json';fd=os.open(host_file,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'wb')as stream:stream.write(actual.stdout)
        report.update(actual_host_capture_sha256=sha(host_file),current_host_matches_all_model_operations=True)
        with tempfile.TemporaryDirectory(prefix='teaql-case004-java-delivery-')as owned:
            own=Path(owned);report['registered_disposable_root']=owned
            with tarfile.open(archive)as tar:
                for m in tar.getmembers():require(not m.issym()and not m.islnk()and(own/m.name).resolve().is_relative_to(own),'Archive paths must stay owned')
                tar.extractall(own)
            workspace=own/'workspace';observed={str(x.relative_to(workspace)):sha(x)for x in workspace.rglob('*')if x.is_file()};require(observed==proof['workspace_files_sha256'],'Generated fixture source bytes unchanged')
            sdk={n:h for n,h in observed.items()if n.startswith('lib/')};report['generated_library_before']=sdk
            app=workspace/'src/main/java/com/example/orderchangedeliveryservice';require(app.is_dir(),'Use actual generated application package')
            for n in ['CommittedOrderApp.java','WorkspaceTeaQLDatabase.java','CommittedDeliveryApp.java']:shutil.copyfile(CASE/n,app/n)
            settings=own/'settings.xml';settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"><mirrors><mirror><id>teaql-public-nexus</id><mirrorOf>teaql</mirrorOf><url>https://nexus.teaql.io/repository/maven-releases/</url></mirror><mirror><id>central-public</id><mirrorOf>aliyun-public,central</mirrorOf><url>https://repo.maven.apache.org/maven2/</url></mirror></mirrors></settings>');global_settings=own/'global-settings.xml';global_settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"/>');native=own/'native-temp';native.mkdir()
            def run(label,args,expected=0):
                child=subprocess.Popen(list(map(str,args)),cwd=workspace,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
                timeout=False
                try:a,b=child.communicate(timeout=900)
                except subprocess.TimeoutExpired:timeout=True;os.killpg(child.pid,signal.SIGKILL);a,b=child.communicate()
                finally:
                    if child.poll()is None:os.killpg(child.pid,signal.SIGKILL);child.communicate()
                for suffix,data in [('stdout',a),('stderr',b)]:
                    path=e/(label+'.'+suffix);fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,'wb')as stream:stream.write(data)
                report['commands'].append(dict(step=label,args=list(map(str,args)),original_exit_code=child.returncode,timed_out=timeout,expected_exit_code=expected,stdout_sha256=sha(e/(label+'.stdout')),stderr_sha256=sha(e/(label+'.stderr'))))
                # Retain source identity and removable size even when compile/run fails.
                latest={str(x.relative_to(workspace)):sha(x)for x in(workspace/'lib').rglob('*')if x.is_file()and not x.is_relative_to(workspace/'lib/target')}
                report.update(generated_library_after=latest,generated_library_unchanged=sdk==latest,
                    scratch_logical_bytes_before_cleanup=sum(x.stat().st_size for x in own.rglob('*')if x.is_file()))
                require(sdk==latest,'Generated library source drift during '+label)
                require(not timeout and child.returncode==expected,label+' failed; exact compiler/native diagnostics retained privately');print('PASS '+label,flush=True);return a.decode()
            if o.runtime_profile=='source':
                shutil.copyfile(o.runtime_config,workspace/'teaql-workspace.yaml')
                report['kit_runtime_source']=json.loads(run('runtime-source-verify',[sys.executable,o.kit/'tools/teaql_workspace.py','verify','--config',workspace/'teaql-workspace.yaml','--workspace',workspace]))
                require(report['kit_runtime_source']['runtimes']['java']['commit']==report['source_commit'],'Kit-selected exact Java source candidate')
                report['kit_scope']='Other six declarations are resolver metadata only, not executed runtimes or qualification.'
            report['java_version']=run('java-version',[o.java_home/'bin/java','--version']);run('maven-version',[o.maven,'--version'])
            require(o.runtime_profile=='source'and report.get('generator_origin')=='source','Current native profile requires explicit paired source candidates')
            require(not o.prepare_dependencies_only or o.runtime_profile=='source', 'Online preparation is source-preview setup only')
            common=[o.maven,'-B','-ntp',*([] if o.prepare_dependencies_only else ['-o']),'-s',settings,'-gs',global_settings,'-Dmaven.repo.local='+str(o.cache.resolve())]
            run('core-build',[*common,'-f',workspace/'lib/pom.xml','install']);run('application-build',[*common,'-f',workspace/'pom.xml','package'])
            if o.prepare_dependencies_only:
                for name,h in built['source_artifacts'].items():require(sha(o.cache/name)==h,'Online setup changed pinned source artifact: '+name)
                report.update(status='PASS_DEPENDENCY_PREPARATION', native_parent_commands=0,
                    scope='Online dependency preparation only; no business/database/transport execution or native qualification.',
                    scratch_logical_bytes_removed=report['scratch_logical_bytes_before_cleanup'])
                return 0
            deployment=e/'deployment.key';fd=os.open(deployment,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,'wb')as stream:stream.write(os.urandom(32))
            transport=e/'transport';transport.mkdir(mode=0o700)
            databases={n:e/(n+'.sqlite')for n in ['source','primary','recovery']}
            configs={}
            for lane in ['primary','recovery']:
                config=dict(sourceDatabase=str(databases['source']),targetDatabase=str(databases[lane]),
                    fixture=str(CASE/'order-fixture.json'),keyFile=str(deployment),spoolDirectory=str(transport),
                    modelHash='sha256:'+accepted_hash,lane=lane)
                path=e/(lane+'-startup.json');fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                with os.fdopen(fd,'w')as stream:stream.write(json.dumps(config,indent=2)+'\n')
                configs[lane]=path
            command=[o.java_home/'bin/java','-Djava.io.tmpdir='+str(native),'-cp',workspace/'target/order-change-delivery-service-0.0.1-SNAPSHOT.jar','com.example.orderchangedeliveryservice.CommittedDeliveryApp']
            report['observations']=[]
            def observe(label):
                state={}
                for name,path in databases.items():
                    if not path.exists():continue
                    path.chmod(0o600);before=sha(path);conn=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
                    try:
                        conn.execute('PRAGMA query_only=ON');tables=[r[0]for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
                        state[name]={table:{'columns':[r[1]for r in conn.execute('PRAGMA table_info("'+table+'")')],
                            'rows':[list(r)for r in conn.execute('SELECT * FROM "'+table+'" ORDER BY 1,2')]}for table in tables}
                    finally:conn.close()
                    require(before==sha(path),'Read-only observation changed database bytes')
                path=e/(label+'-state.json');fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                with os.fdopen(fd,'w')as stream:stream.write(json.dumps(state,indent=2)+'\n')
                report['observations'].append(dict(label=label,sha256=sha(path),databases={n:sha(p)for n,p in databases.items()if p.exists()}));return state
            def rows(state,lane,table):return state[lane][table]['rows']
            def domain(state,lane):return{t:v for t,v in state[lane].items()if t in ['commerce_platform_data','order_status_data','customer_order_data','order_item_data']}
            def native_step(label,mode,lane='primary',expected=0):
                output=run(label,[*command,mode,configs[lane]],expected)
                return output,observe(label)
            native_step('init-source','init-source')
            native_step('init-primary','init-target')
            native_step('prepare-zero','prepare')
            _,zero_lost=native_step('snapshot-zero-lost-ack','snapshot-crash',expected=73)
            require(len(rows(zero_lost,'primary','teaql_event_snapshot'))==1 and not rows(zero_lost,'source','teaql_event_delivery_cursor'),'Actual target snapshot commit precedes lost source ACK')
            _,zero=native_step('snapshot-zero-retry','snapshot')
            require(len(rows(zero,'primary','teaql_event_snapshot'))==1,'Snapshot retry cannot create a second identity')
            _,seeded=native_step('seed-three-order-graphs','seed')
            require(len(rows(seeded,'source','customer_order_data'))==3 and len(rows(seeded,'source','order_item_data'))==6 and len(rows(seeded,'source','teaql_event_outbox'))==3,'Complete actual source capture required')
            _,failed=native_step('delivery-before-target-failure','publish-fail',expected=18)
            require(domain(failed,'source')==domain(seeded,'source')and not rows(failed,'primary','customer_order_data'),'Delivery failure cannot undo committed source business state or apply target rows')
            _,lost=native_step('event-one-lost-ack','publish-crash',expected=73)
            require(len(rows(lost,'primary','customer_order_data'))==1 and len(rows(lost,'primary','order_item_data'))==2 and len(rows(lost,'primary','teaql_event_inbox'))==1,'Actual receiver graph and Inbox must commit before publisher crash')
            output,delivered=native_step('event-restart-retry','publish')
            require('acknowledged=3 duplicate=1 cursor=3 backlog=0'in output,'Actual receiver duplicate ACK and publisher cursor required')
            require(domain(delivered,'source')==domain(delivered,'primary'),'Primary replica must contain all committed source fields exactly')
            output,again=native_step('event-duplicate-noop','publish')
            require('acknowledged=0 duplicate=0 cursor=3 backlog=0'in output and domain(again,'primary')==domain(delivered,'primary'),'No-op restart cannot duplicate business writes')
            native_step('init-recovery','init-target','recovery')
            _,prepared=native_step('prepare-nonzero','prepare','recovery')
            snapshot_bytes=rows(prepared,'source','teaql_event_snapshot_publication')
            _,restored=native_step('restore-nonzero','snapshot','recovery')
            require(domain(restored,'source')==domain(restored,'recovery'),'Nonzero snapshot must restore every persisted business field')
            _,updated=native_step('audited-tail-update','update')
            require(len(rows(updated,'source','teaql_event_outbox'))==4,'One actual audited update must append exactly one new set')
            _,rolled=native_step('outer-transaction-rollback','rollback',expected=17)
            require(rolled['source']==updated['source'],'Actual outer rollback must preserve all source tables including business, Outbox and sequence')
            output,tail=native_step('recovery-tail-next','publish','recovery')
            require('acknowledged=1 duplicate=0 cursor=4 backlog=0'in output and domain(tail,'source')==domain(tail,'recovery'),'Nonzero snapshot3 must continue with exact tail4')
            _,both=native_step('primary-tail-next','publish')
            require(domain(both,'source')==domain(both,'primary')==domain(both,'recovery'),'Both replicas must converge to full source state')
            _,replayed=native_step('original-snapshot-after-tail','snapshot-replay','recovery')
            require(replayed['recovery']==both['recovery'],'Actual duplicate snapshot after tail must not rewind any target table')
            _,rejected=native_step('invalid-signature-rejected','bad-signature',expected=1)
            require(domain(rejected,'primary')==domain(replayed,'primary')and rows(rejected,'primary','teaql_event_inbox')==rows(replayed,'primary','teaql_event_inbox'),'Authentication failure cannot alter business or Inbox')
            require(len(rows(rejected,'primary','teaql_event_rejection'))==1,'Actual receiver rejection audit required')
            _,readonly=native_step('target-ordinary-write-denied','target-write-denied',expected=19)
            require(readonly['primary']==rejected['primary'],'Read-only target must reject actual generated audited save without changing any table')
            children=[]
            for path in sorted(transport.glob('*/process.json')):
                item=json.loads(path.read_text());item['result_sha256']=sha(path);item['job']=path.parent.name;children.append(item)
            require(children and all(not c['timedOut']for c in children),'Every actual receiver child must finish and be reaped')
            rejected_children=[x for x in children if x['originalExitCode']!=0]
            require(len(rejected_children)==1 and rejected_children[0]['originalExitCode']==21,'Only the actual invalid-signature receiver may fail')
            require('INVALID_SIGNATURE'in(transport/rejected_children[0]['job']/'receiver.stderr').read_text(),'Exact native authentication rejection required')
            after={str(x.relative_to(workspace)):sha(x)for x in(workspace/'lib').rglob('*')if x.is_file()and not x.is_relative_to(workspace/'lib/target')};require(sdk==after,'Generated library unchanged during every native process')
            report.update(status='PASS',native_parent_commands=sum('com.example.orderchangedeliveryservice.CommittedDeliveryApp'in c['args']for c in report['commands']),native_receiver_children=children,orders=3,lines=6,outbox=4,
                generated_library_after=after,generated_library_unchanged=True,scratch_logical_bytes_removed=sum(x.stat().st_size for x in own.rglob('*')if x.is_file()),
                transport_scope='Bounded signed local IPC between actual separate JVMs. No HTTP/cloud/TFP transport or other runtime/provider qualification.',
                independently_observed_rollback=True,nonzero_snapshot_sequence=3,tail_sequence=4,duplicate_snapshot_no_rewind=True)
    except Exception as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-case004')).exists();fd=os.open(o.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w')as f:f.write(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed'],'scope':'source-only delivery development probe'}),flush=True)
    return 0 if report['status']=='PASS'else 1
if __name__=='__main__':raise SystemExit(main())
