#!/usr/bin/env python3
"""Development capture probe; full delivery/recovery qualification is still separate."""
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
CASE=Path(__file__).resolve().parent
ACTOR={'agent','agent_version','llm_provider','llm_model','skill_version'}


def require(ok,message):
    if not ok:raise RuntimeError(message)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def semantic(element):
    return element.tag,sorted((k,v)for k,v in element.attrib.items()if k not in ACTOR),[semantic(c)for c in element]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--discovery',type=Path,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--maven',type=Path,required=True);p.add_argument('--cache',type=Path,required=True);p.add_argument('--java-home',type=Path,required=True);p.add_argument('--runtime-profile',choices=['release','source'],default='release');p.add_argument('--source-build',type=Path);p.add_argument('--runtime-config',type=Path);p.add_argument('--kit',type=Path);o=p.parse_args();o.report=o.report.resolve();e=o.report.with_suffix('.evidence')
    if o.report.exists()or e.exists():p.error('Preserve prior native evidence; choose a new report')
    e.mkdir(mode=0o700,parents=True);report=dict(status='FAIL',scope='Development actual audited source capture only. Publisher/receiver/restart/duplicate/snapshot/tail/rollback are NOT qualified by this probe.',commands=[],source_sha256={n:sha(CASE/n)for n in ['model.xml','order-fixture.json','CommittedOrderApp.java','WorkspaceTeaQLDatabase.java','probe_java_capture.py']})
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
        with tempfile.TemporaryDirectory(prefix='teaql-case004-java-capture-')as owned:
            own=Path(owned);report['registered_disposable_root']=owned
            with tarfile.open(archive)as tar:
                for m in tar.getmembers():require(not m.issym()and not m.islnk()and(own/m.name).resolve().is_relative_to(own),'Archive paths must stay owned')
                tar.extractall(own)
            workspace=own/'workspace';observed={str(x.relative_to(workspace)):sha(x)for x in workspace.rglob('*')if x.is_file()};require(observed==proof['workspace_files_sha256'],'Generated fixture source bytes unchanged')
            sdk={n:h for n,h in observed.items()if n.startswith('lib/')};report['generated_library_before']=sdk
            app=workspace/'src/main/java/com/example/orderchangedeliveryservice';require(app.is_dir(),'Use actual generated application package')
            for n in ['CommittedOrderApp.java','WorkspaceTeaQLDatabase.java']:shutil.copyfile(CASE/n,app/n)
            settings=own/'settings.xml';settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"><mirrors><mirror><id>teaql-public-nexus</id><mirrorOf>teaql</mirrorOf><url>https://nexus.teaql.io/repository/maven-releases/</url></mirror><mirror><id>central-public</id><mirrorOf>aliyun-public,central</mirrorOf><url>https://repo.maven.apache.org/maven2/</url></mirror></mirrors></settings>');global_settings=own/'global-settings.xml';global_settings.write_text('<settings xmlns="http://maven.apache.org/SETTINGS/1.2.0"/>');native=own/'native-temp';native.mkdir()
            def run(label,args):
                child=subprocess.Popen(list(map(str,args)),cwd=workspace,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
                timeout=False
                try:a,b=child.communicate(timeout=900)
                except subprocess.TimeoutExpired:timeout=True;os.killpg(child.pid,signal.SIGKILL);a,b=child.communicate()
                finally:
                    if child.poll()is None:os.killpg(child.pid,signal.SIGKILL);child.communicate()
                for suffix,data in [('stdout',a),('stderr',b)]:
                    path=e/(label+'.'+suffix);fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,'wb')as stream:stream.write(data)
                report['commands'].append(dict(step=label,args=list(map(str,args)),original_exit_code=child.returncode,timed_out=timeout,stdout_sha256=sha(e/(label+'.stdout')),stderr_sha256=sha(e/(label+'.stderr'))))
                # Retain source identity and removable size even when compile/run fails.
                latest={str(x.relative_to(workspace)):sha(x)for x in(workspace/'lib').rglob('*')if x.is_file()and not x.is_relative_to(workspace/'lib/target')}
                report.update(generated_library_after=latest,generated_library_unchanged=sdk==latest,
                    scratch_logical_bytes_before_cleanup=sum(x.stat().st_size for x in own.rglob('*')if x.is_file()))
                require(sdk==latest,'Generated library source drift during '+label)
                require(not timeout and child.returncode==0,label+' failed; exact compiler/native diagnostics retained privately');print('PASS '+label,flush=True);return a.decode()
            if o.runtime_profile=='source':
                shutil.copyfile(o.runtime_config,workspace/'teaql-workspace.yaml')
                report['kit_runtime_source']=json.loads(run('runtime-source-verify',[sys.executable,o.kit/'tools/teaql_workspace.py','verify','--config',workspace/'teaql-workspace.yaml','--workspace',workspace]))
                require(report['kit_runtime_source']['runtimes']['java']['commit']==report['source_commit'],'Kit-selected exact Java source candidate')
                report['kit_scope']='Other six declarations are resolver metadata only, not executed runtimes or qualification.'
            report['java_version']=run('java-version',[o.java_home/'bin/java','--version']);run('maven-version',[o.maven,'--version'])
            common=[o.maven,'-B','-ntp','-o','-s',settings,'-gs',global_settings,'-Dmaven.repo.local='+str(o.cache.resolve())]
            run('core-build',[*common,'-f',workspace/'lib/pom.xml','install']);run('application-build',[*common,'-f',workspace/'pom.xml','package'])
            result=run('seed-capture',[o.java_home/'bin/java','-Djava.io.tmpdir='+str(native),'-cp',workspace/'target/order-change-delivery-service-0.0.1-SNAPSHOT.jar','com.example.orderchangedeliveryservice.CommittedOrderApp','seed',e/'source.sqlite',CASE/'order-fixture.json','sha256:'+accepted_hash])
            require('CASE004_REAL_AUDITED_CAPTURE_PASS orders=3 lines=6 outbox=3; DELIVERY_AND_RECOVERY_STILL_REQUIRED'in result,'Full three-Order capture result required')
            after={str(x.relative_to(workspace)):sha(x)for x in(workspace/'lib').rglob('*')if x.is_file()and not x.is_relative_to(workspace/'lib/target')};require(sdk==after,'Generated library unchanged during native execution')
            report.update(status='PASS',native_source_processes=1,orders=3,lines=6,outbox=3,generated_library_after=after,generated_library_unchanged=True,scratch_logical_bytes_removed=sum(x.stat().st_size for x in own.rglob('*')if x.is_file()))
    except Exception as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        report['scratch_removed']=not Path(report.get('registered_disposable_root','/missing-owned-case004')).exists();fd=os.open(o.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w')as f:f.write(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed'],'scope':'capture-only development probe'}),flush=True)
    return 0 if report['status']=='PASS'else 1
if __name__=='__main__':raise SystemExit(main())
