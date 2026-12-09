"""Owned release-only C++ consumers; preserve origin bytes and private evidence."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

CASE=Path(__file__).resolve().parent
ACTOR=('agent','agent_version','llm_provider','llm_model','skill_version')
SCHOOL_FIELDS=['id','version','platform','school_type','name','address','established_date','student_capacity','active','contract_key','cover_key']
ORDER_FIELDS={'customer_order':['id','version','commerce_platform','order_status','order_number','buyer_reference','currency_code','total_minor','order_note'],
    'order_item':['id','version','customer_order','sku_code','product_name','quantity','unit_price_minor','line_total_minor']}

def require(ok,message):
    if not ok:raise RuntimeError(message)

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def fingerprints(root):return {str(p.relative_to(root)):sha(p)for p in root.rglob('*')if p.is_file()}

def verify(options,report,evidence,kind):
    lock_name='cpp_'+kind+'_source.json';lock=json.loads((CASE/lock_name).read_text())
    model_source=CASE/lock['source_model'];original=ET.parse(model_source).getroot()
    require(original.get('model_uuid')and len(list(original))>=3,'Complete existing committed model required before any TeaQL command')
    source_names=set(lock['sha256'])|{lock_name,'cpp_release_consumer.py',Path(sys.argv[0]).name,'cpp-attachments.md' if kind=='attachment' else 'cpp-documents.md'}
    sources={name:sha(CASE/name)for name in source_names}
    for name,expected in lock['sha256'].items():require(sources[name]==expected,'Origin source/fixture byte drift: '+name)
    skill=Path(options.skill_dir or os.environ.get('TEAQL_SKILL_DIR','')).resolve()
    require((skill/'scripts/model_provenance.py').is_file(),'Set TEAQL_SKILL_DIR or --skill-dir to current Agent Kit')
    tool=options.toolchain_root.resolve();conan=options.conan.resolve();home=options.conan_home.resolve()
    require(conan.is_file()and home.is_dir(),'Explicit compatible Conan executable and owned cache are required')
    require(shutil.disk_usage(evidence).free>=8*1024**3,'Need8GiB free before generation/build')
    report.update(source_sha256=sources,profile_model=lock['source_model'],model_source_sha256=sources[lock['source_model']],origin=lock,
        model_uuid=original.get('model_uuid'),parent_model_uuid=original.get('parent_model_uuid'),commands=[],stamp_records=[],status='FAIL')
    env={**os.environ,'CONAN_HOME':str(home),'CC':str(tool/'llvm-23.1.3/bin/clang'),'CXX':str(tool/'llvm-23.1.3/bin/clang++'),
        'LD_LIBRARY_PATH':str(tool/'gcc-16.2.0/lib'),'PYTHONDONTWRITEBYTECODE':'1','TEAQL_TELEMETRY_ENABLED':'false'}
    env['PATH']=':'.join(str(tool/p)for p in ['cmake-4.4.4/bin','ninja-1.13.2','llvm-23.1.3/bin','gcc-16.2.0/bin'])+':'+str(conan.parent)+':'+env['PATH']
    for name in ['STAGING_DIR','PYTHONPATH','PYTHONHOME','CMAKE_PREFIX_PATH','TEAQL_RUNTIME_SOURCE']:env.pop(name,None)
    with tempfile.TemporaryDirectory(prefix='teaql-case-cpp-'+kind+'-')as owned:
        scratch=Path(owned);report['registered_disposable_root']=str(scratch)
        source=scratch/'source';source.mkdir();models=scratch/'models';models.mkdir();model=models/'main.xml'
        for local,relative in lock['files'].items():
            target=source/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(CASE/local,target)
        shutil.copyfile(model_source,model);workspace=scratch/'workspace';sdk=workspace/'cpp_lib_core/lib';before={}
        def run(label,argv,cwd=scratch,environment=None):
            argv=list(map(str,argv));process=subprocess.Popen(argv,cwd=cwd,env=environment or env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
            timed_out=False
            try:stdout,stderr=process.communicate(timeout=900)
            except subprocess.TimeoutExpired:
                timed_out=True;os.killpg(process.pid,signal.SIGKILL);stdout,stderr=process.communicate()
            finally:
                if process.poll()is None:os.killpg(process.pid,signal.SIGKILL);process.communicate()
            paths=[]
            for suffix,data in [('stdout',stdout),('stderr',stderr)]:
                path=evidence/(label+'.'+suffix);fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,'wb')as f:f.write(data)
                paths.append(path)
            report['commands'].append(dict(step=label,argv=argv,cwd=str(cwd),exit_code=process.returncode,timed_out=timed_out,stdout_sha256=sha(paths[0]),stderr_sha256=sha(paths[1])))
            require(not timed_out and process.returncode==0,label+' failed; full streams retained privately')
            print('PASS '+kind+'-'+label,flush=True);return stdout.decode(errors='replace')
        evaluated=None
        def model_call(label,action,extra=()):
            nonlocal evaluated
            cap=json.loads(run('capture-'+label,[sys.executable,skill/'scripts/model_provenance.py','capture']))
            run('stamp-'+label,[sys.executable,skill/'scripts/model_provenance.py','stamp','--input',models])
            current=ET.parse(model).getroot();actor={k:current.get(k)for k in ACTOR}
            require(current.get('model_uuid')==original.get('model_uuid')and current.get('parent_model_uuid')==original.get('parent_model_uuid'),'Preserve original model lineage')
            require(cap['actor']=={k:actor[k]for k in cap['actor']}and(not env.get('CODEX_THREAD_ID')or cap['session_id']==env['CODEX_THREAD_ID']),'Fresh actual host declaration, never old XML or another session')
            if action!='evaluate'and evaluated!=actor:
                model_call('identity-refresh-'+str(len(report['stamp_records'])),'evaluate')
                return model_call(label+'-after-refresh',action,extra)
            report['stamp_records'].append(dict(operation=label,actor=actor,discovery=cap,model_sha256=sha(model)))
            out=run(label,['cargo-teaql','--endpoint-prefix','https://api.teaql.io/latest/','--input',models,action,*extra])
            if action=='evaluate':
                counts={k:int(re.search(r'\*\*'+k+r'\*\*:\s*(\d+)',out).group(1))for k in ['Errors','Warnings','Suggestions']}
                expected={'Errors':0,'Warnings':2 if kind=='attachment'else 1,'Suggestions':0 if kind=='attachment'else 2}
                require(counts==expected,'Review actual model diagnostics before generation')
                require('KSML-BUSINESS-002'in out and all(field in out for field in(['school.contract_key','school.cover_key']if kind=='attachment'else['customer_order.order_note'])),'Retain reviewed manual-key/note warnings')
                evaluated=actor;report['evaluation']=counts
                print('Model Ready '+kind+' '+json.dumps(counts),flush=True)
            return out
        try:
            require(run('client',['cargo-teaql','--version']).strip()=='teaql 2.0.14','Exact CLI2.0.14 required')
            # Even --version can migrate Conan state. Probe in a registered owned
            # empty home before the compatible package cache is ever accessed.
            probe=scratch/'conan-version-home';probe.mkdir();probe_cwd=scratch/'conan-version-cwd';probe_cwd.mkdir()
            # .conanrc overrides CONAN_HOME in both old and current clients.
            # Own the nearest configuration too, rather than inheriting one.
            (probe_cwd/'.conanrc').write_text('conan_home='+str(probe)+'\n')
            version_env={**env,'CONAN_HOME':str(probe)}
            require(run('conan-version',[conan,'--version'],cwd=probe_cwd,environment=version_env).strip()=='Conan version 2.35.0','Exact Conan2.35.0 required; incompatible probe cannot touch shared/default caches')
            require((home/'version.txt').read_text().strip()=='2.35.0','Compatible cache version required, no migration permitted')
            report['toolchain']={}
            for name,path,version in [('clang',tool/'llvm-23.1.3/bin/clang++','23.1.3'),('gcc',tool/'gcc-16.2.0/bin/g++','16.2.0'),('cmake',tool/'cmake-4.4.4/bin/cmake','4.4.4'),('ninja',tool/'ninja-1.13.2/ninja','1.13.2')]:
                output=run('tool-'+name,[path,'--version']);require(version in output,'Exact pinned native tool required: '+name)
                report['toolchain'][name]=dict(version=version,path=str(path),binary_sha256=sha(path))
            report['deployed_components']=run('deployed-components',['cargo-teaql','version'])
            require('20261203.115143'in report['deployed_components'],'Public generator identity drift; review before generation')
            require('cpp-app-console'in run('services',['cargo-teaql','services']),'Use advertised C++ application target')
            model_call('evaluate','evaluate');shutil.copyfile(model,evidence/'evaluated-model.xml')
            model_call('generate','cpp-app-console',['--output',workspace])
            report['generated_instructions']={str(p.relative_to(workspace)):p.read_text()for p in [workspace/'AGENTS.md',workspace/'cpp_app_console/AGENTS.md',workspace/'cpp_lib_core/AGENTS.md']}
            run('context-markers',[sys.executable,workspace/'tools/context_markers.py','--check'],cwd=workspace)
            for entity in (['school']if kind=='attachment'else['customer_order','order_item']):
                for action in ['query','write','expression']:model_call('assist-'+action+'-'+entity,'cpp-assist-'+action+'/'+entity)
            for entity,fields in ({'school':SCHOOL_FIELDS}if kind=='attachment'else ORDER_FIELDS).items():
                for field in fields:model_call('field-'+entity+'-'+field,'cpp-assist-query/'+entity+'.'+field)
            report['submitted_model_sha256']=sha(model);shutil.copyfile(model,evidence/'submitted-model.xml')
            before=fingerprints(sdk);identity=json.loads((CASE/('cpp_'+kind+'_package_identity.json')).read_text())
            require(len(before)==13 and before==identity['sdkFiles'],'All13 generated SDK identities must match original public producer; no source discovery/edit')
            report['generated_files_before']=before
            files=['main.cpp','file_store.hpp','provider-controls.cpp','lifetime-controls.cpp']if kind=='attachment'else['main.cpp','document_support.hpp','document_service.hpp','strict_json.hpp']
            for filename in files:shutil.copyfile(source/filename,workspace/'cpp_app_console/src'/filename)
            if kind=='attachment':
                with(workspace/'cpp_app_console/CMakeLists.txt').open('a')as f:f.write('\n'+(source/'app-targets.cmake').read_text())
            profile='profiles/linux-x86_64-clang23-debug'
            config=workspace/'.conanrc';require(not config.exists(),'Review unexpected generated cache configuration')
            config.write_text('conan_home='+str(home)+'\n')
            report['conan_configuration']=dict(explicit_home=str(home),workspace_rc_sha256=sha(config),version_probe_home_is_disposable=True)
            graph=json.loads(run('conan-install',[conan,'install','.','-r','teaql','--build=never','-pr:h',profile,'-pr:b',profile,'-of','build/conan','--format=json'],cwd=workspace))
            nodes=[v for v in graph['graph']['nodes'].values()if v.get('package_id')];require(len(nodes)==2,'Exact two published dependencies required')
            public=None;report['packages']=[]
            for pin in identity['packages']:
                actual=next((v for v in nodes if v['ref']==pin['ref']),None)
                require(actual is not None and actual['binary']in['Cache','Download']and all(actual[k]==pin[k]for k in ['rrev','package_id','prev'])and all(actual['settings'].get(k)==v for k,v in pin['settings'].items()),'Exact public Conan reference/revisions/settings; source builds forbidden')
                report['packages'].append({k:actual[k]for k in ['ref','rrev','package_id','prev','binary','settings','package_folder']})
                require(Path(actual['package_folder']).resolve().is_relative_to(home),'Selected package must belong to the explicit compatible cache')
                if actual['ref'].startswith('teaql-cpp/'):
                    public=Path(actual['package_folder']);observed=fingerprints(public);expected=identity['publishedFiles'if kind=='attachment'else'installedFiles']
                    require(len(observed)==338 and observed==expected,'All338 installed public runtime files must match, not a local candidate')
                    report['published_runtime_files']=observed
            run('configure',['cmake','-S','.','-B','build','-G','Ninja','-DCMAKE_TOOLCHAIN_FILE=conan/conan_toolchain.cmake','-DCMAKE_BUILD_TYPE=Debug','-DTEAQL_RUNTIME_MODE=release','-DTEAQL_RUNTIME_SOURCE='],cwd=workspace)
            cache=(workspace/'build/CMakeCache.txt').read_text();package_dir=public/'lib/cmake/teaql_cpp'
            require('TEAQL_RUNTIME_MODE:STRING=release'in cache and re.search(r'^teaql_cpp_DIR:PATH='+re.escape(str(package_dir))+r'$',cache,re.M),'CMake must select the exact verified installed package')
            report['runtime_selection']=dict(mode='release',package_folder=str(public),cmake_cache_sha256=sha(workspace/'build/CMakeCache.txt'))
            shutil.copyfile(workspace/'build/CMakeCache.txt',evidence/'CMakeCache.txt')
            run('build',['cmake','--build','build','--parallel','2'],cwd=workspace)
            run('ctest',['ctest','--test-dir','build','--output-on-failure','--no-tests=error'],cwd=workspace)
            binary=workspace/'build/cpp_app_console/teaql_console';report['binary_sha256']=sha(binary)
            verify_business(options,report,evidence,kind,source,workspace,run)
            require(all(sha(CASE/n)==digest for n,digest in sources.items()),'Case source changed during execution')
            report['status']='PASS'
        finally:
            report.update(generated_files_after=fingerprints(sdk)if sdk.is_dir()else{},scratch_logical_bytes_before_cleanup=sum(p.stat().st_size for p in scratch.rglob('*')if p.is_file()))
            report['generated_files_changed']=[n for n,h in before.items()if report['generated_files_after'].get(n)!=h]
            report['generated_files_unchanged']=len(before)-len(report['generated_files_changed'])
            if report['status']=='PASS':require(not report['generated_files_changed']and len(before)==13,'Generated SDK unchanged through native workflow')
    report['scratch_removed']=not Path(report['registered_disposable_root']).exists()


def verify_business(options,report,evidence,kind,source,workspace,run):
    binary=workspace/'build/cpp_app_console/teaql_console'
    if kind=='attachment':
        output=evidence/'business';run('native-workflow',[sys.executable,source/'verify.py',binary,workspace/'build/cpp_app_console/teaql_storage_controls',workspace/'build/cpp_app_console/teaql_copy_controls',output])
        task=json.loads((output/'receipt.json').read_text());require(task['status']=='PASS'and[task[k]for k in ['nativeCommands','independentSQLCommands','nativeBoundaryChecks','negativeCopies','negativeChecks','independentReadbacks']]==[12,20,90,46,92,5],'Complete native/file/SQL/boundary/corruption task, no reduced gate')
        report.update(task=task,scope='Published C++0.2.0/C++20/Linux/SQLite3.53.2; application-owned local file/SQLite provider and explicit nullable string keys. Optional Blob module, content verification, cloud/HTTP read URLs, encryption and other-runtime/provider support are not qualified.')
    else:
        private=evidence/'private-run';private.mkdir(mode=0o700);output=evidence/'business';output.mkdir(mode=0o700)
        scenarios={}
        for name,count in [('business',15),('boundaries',37),('recovery',10)]:
            run('native-'+name,[sys.executable,source/'verify.py','--binary',binary,'--private-root',private,'--output',output,'--scenario',name])
            receipt=json.loads((output/name/'receipt.json').read_text());require(receipt['status']=='PASS'and len(receipt['commands'])==count,'Full native document scenario required: '+name);scenarios[name]=receipt
        run('sql-controls',[sys.executable,source/'verify_database_controls.py','--private-root',private,'--output',output])
        sql=json.loads((output/'sql/sql-verification.json').read_text());require(sql['status']=='PASS'and(sql['positiveExecutions'],sql['negativeExecutions'],sql['corruptionCopies'])==(18,94,47),'Complete independent ordinary/optimized original and damaged database controls')
        report.update(scenarios=scenarios,sql=sql,private_credentials_and_databases_retained=True,scope='Published C++0.2.0/C++20/Linux/SQLite3.53.2; application adapter over public document/reference/transaction SPI. Synthetic trusted CLI principal, protected snapshot metadata, real Order edits/deletes, replay/permissions/version/expiry/rotation/recovery/concurrency; no optional SecureDocumentReferenceModule, HTTP/browser authentication, cloud/KMS, field-body/journal encryption or other runtime/provider qualification.')


def main(kind):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--report',type=Path,required=True);parser.add_argument('--conan',type=Path,required=True);parser.add_argument('--conan-home',type=Path,required=True);parser.add_argument('--toolchain-root',type=Path,required=True);parser.add_argument('--skill-dir',type=Path);o=parser.parse_args();o.report=o.report.resolve();e=o.report.with_suffix('.evidence')
    if o.report.exists()or e.exists():parser.error('Protect prior native evidence')
    e.mkdir(mode=0o700,parents=True);r=dict(status='FAIL',observed_at=datetime.now(timezone.utc).isoformat(),kind=kind)
    try:verify(o,r,e,kind)
    except Exception as error:r.update(status='FAIL',error=str(error));print(str(error),file=sys.stderr)
    finally:
        r['scratch_removed']=not Path(r['registered_disposable_root']).exists()if'registered_disposable_root'in r else True
        if not r['scratch_removed']:r['status']='FAIL'
        fd=os.open(o.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w')as f:f.write(json.dumps(r,indent=2)+'\n')
        print(json.dumps({'status':r['status'],'scratch_removed':r['scratch_removed']}),flush=True)
    return 0 if r['status']=='PASS'else 1
