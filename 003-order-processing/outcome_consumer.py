"""Owned outcome-profile consumer with process-group cleanup and public dependencies."""
from contextlib import contextmanager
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
from verify import CASE, ASSIST, sha
from check_database import require


@contextmanager
def outcome_consumer(options, report, evidence, sources):
    require(shutil.disk_usage(evidence).free>=2*1024**3,'Need 2 GiB free')
    report.update(source_sha256={n:sha(CASE/n) for n in sources},model_source_sha256=sha(CASE/'model.xml'),python=sys.version.split()[0])
    env={**os.environ,'TEAQL_TELEMETRY_ENABLED':'false','PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1',
         'PIP_INDEX_URL':'https://pypi.org/simple','PIP_EXTRA_INDEX_URL':'','PIP_CONFIG_FILE':os.devnull}
    for key in ['PYTHONPATH','PYTHONHOME','PIP_FIND_LINKS']:env.pop(key,None)
    skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR');cli=os.environ.get('TEAQL_CLI','cargo-teaql')
    with tempfile.TemporaryDirectory(prefix='teaql-order-outcomes-') as owned:
        report['_scratch']=owned;scratch=Path(owned);model=scratch/'model.xml';shutil.copyfile(CASE/'model.xml',model)
        (scratch/'tmp').mkdir();env.update(TMPDIR=str(scratch/'tmp'),PYTHONPYCACHEPREFIX=str(scratch/'bytecode'))
        if not skill:
            tree=ET.parse(model)
            for key in ['agent','agent_version','llm_provider','llm_model','skill_version']:tree.getroot().set(key,'unknown')
            tree.write(model,encoding='utf-8',xml_declaration=True)
        def run(label, argv):
            argv=[str(v) for v in argv];timed_out=False
            process=subprocess.Popen(argv,cwd=scratch,env=env,text=True,stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,start_new_session=True)
            try:stdout,stderr=process.communicate(timeout=600)
            except subprocess.TimeoutExpired:
                timed_out=True;os.killpg(process.pid,signal.SIGKILL);stdout,stderr=process.communicate()
            finally:
                if process.poll() is None:os.killpg(process.pid,signal.SIGKILL);process.communicate()
            output=stdout+stderr;log=evidence/(label+'.log');log.write_text(output)
            report['commands'].append({'step':label,'argv':argv,'exit_code':process.returncode,
                'timed_out':timed_out,'log_sha256':sha(log)})
            require(not timed_out and process.returncode==0,label+' failed:\n'+output)
            print('PASS '+label,flush=True);return stdout
        def teaql(label, action, extra=()):
            if skill:run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            return run(label,[cli,'--endpoint-prefix','https://api.teaql.io/latest/','--input',model,action,*extra])
        require(run('client',[cli,'--version']).strip()=='teaql 2.0.14','Use pinned client')
        report['deployed_components']=run('deployed-components',[cli,'version']);evaluated=teaql('evaluate','evaluate');counts={}
        for key in ['Errors','Warnings','Suggestions']:
            match=re.search(r'\*\*'+key+r'\*\*:\s*(\d+)',evaluated);require(match is not None,'Malformed evaluator result');counts[key.lower()]=int(match[1])
        require(not any(counts.values()),'Repair model before generation');report['evaluation']=counts;shutil.copyfile(model,evidence/'evaluated-model.xml')
        app=scratch/'python-app-console';teaql('generate','python-app-console',['--output',app])
        report['generated_instructions']={n:(app/n).read_text() for n in ['AGENTS.md','README.md','pyproject.toml']}
        original={str(p.relative_to(app)):sha(p) for p in app.rglob('*') if p.is_file()}
        for action in [*ASSIST,'query/customer_order.id','query/customer_order.version','runtime-custom/customer_order']:teaql('assist-'+action.replace('/','-').replace('.','-'),'python-assist-'+action)
        venv=scratch/'venv';run('venv',[sys.executable,'-m','venv',venv]);python=venv/'bin/python'
        run('install',[python,'-m','pip','install','--disable-pip-version-check','--index-url','https://pypi.org/simple','-c',CASE/'dependencies.txt',app])
        report['resolved_dependencies']=run('resolved-dependencies',[python,'-m','pip','freeze']).splitlines()
        origin=json.loads(run('runtime-origin',[python,'-c',"import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
        require(origin=={'version':'0.7.0','direct_url':None},'Only pinned public runtime qualifies');report['runtime']=origin
        failed=False
        try:
            yield python,run
        except BaseException:
            failed=True
            raise
        finally:
            changed=[n for n,d in original.items() if not (app/n).is_file() or sha(app/n)!=d]
            report['generated_files_unchanged']=len(original)-len(changed);report['generated_files_changed']=changed
            report['scratch_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())
            if not failed:require(not changed,'Generated files changed: '+str(changed))
