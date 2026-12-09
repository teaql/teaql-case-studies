"""Fresh public Python consumer for the additive School value-state profile."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET
from verify import CASE, counts, require, sha

MODEL = 'model-value-states.xml'
ASSIST = ('ensure-schema','write/school','query/school','expression/school',
          'query/platform','expression/platform','query/platform.name','query/platform.id',
          'query/school.name','query/school.id','query/school.version','query/platform.school_list',
          'query/school.platform','query/school.school_type','query/school.website',
          'query/school.annual_budget','query/school.campus_code',
          'query/school.established_date','query/school.create_time','debug/school')


@contextmanager
def public_consumer(options, report, evidence, sources):
    require(shutil.disk_usage(evidence).free >= 2*1024**3, 'Need 2 GiB free')
    report.update(source_sha256={n:sha(CASE/n) for n in sources},
                  model_source_sha256=sha(CASE/MODEL), profile_model=MODEL,
                  python=sys.version.split()[0])
    env={**os.environ,'TEAQL_TELEMETRY_ENABLED':'false','PYTHONNOUSERSITE':'1',
         'PYTHONDONTWRITEBYTECODE':'1','PIP_INDEX_URL':'https://pypi.org/simple',
         'PIP_EXTRA_INDEX_URL':'','PIP_CONFIG_FILE':os.devnull}
    for key in ('PYTHONPATH','PYTHONHOME','PIP_FIND_LINKS'): env.pop(key,None)
    skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR')
    cli=os.environ.get('TEAQL_CLI','cargo-teaql')
    with tempfile.TemporaryDirectory(prefix='teaql-school-values-') as owned:
        report['_scratch']=owned;scratch=Path(owned);model=scratch/'model.xml'
        shutil.copyfile(CASE/MODEL,model);(scratch/'tmp').mkdir()
        env.update(TMPDIR=str(scratch/'tmp'),PYTHONPYCACHEPREFIX=str(scratch/'bytecode'))
        if not skill:
            tree=ET.parse(model)
            for key in ('agent','agent_version','llm_provider','llm_model','skill_version'):
                tree.getroot().set(key,'unknown')
            tree.write(model,encoding='utf-8',xml_declaration=True)
        def run(label, argv):
            argv=list(map(str,argv));timed_out=False
            process=subprocess.Popen(argv,cwd=scratch,env=env,text=True,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
            try:
                stdout,stderr=process.communicate(timeout=600)
            except subprocess.TimeoutExpired:
                timed_out=True;os.killpg(process.pid,signal.SIGKILL)
                stdout,stderr=process.communicate()
            finally:
                if process.poll() is None:
                    os.killpg(process.pid,signal.SIGKILL);process.communicate()
            log=evidence/(label+'.log');log.write_text(stdout+stderr)
            report['commands'].append({'step':label,'argv':argv,'exit_code':process.returncode,
                'timed_out':timed_out,'log_sha256':sha(log)})
            require(not timed_out and process.returncode==0,label+' failed:\n'+stdout+stderr)
            print('PASS '+label,flush=True);return stdout
        def teaql(label, action, extra=()):
            if skill:
                run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py',
                                   'stamp','--input',model])
            return run(label,[cli,'--endpoint-prefix','https://api.teaql.io/latest/',
                              '--input',model,action,*extra])
        require(run('client',[cli,'--version']).strip()=='teaql 2.0.14','Use pinned CLI')
        report['deployed_components']=run('deployed-components',[cli,'version'])
        report['evaluation']=counts(teaql('evaluate','evaluate'))
        require(not any(report['evaluation'].values()),'Repair model before generation')
        shutil.copyfile(model,evidence/'evaluated-model.xml')
        app=scratch/'python-app-console';teaql('generate','python-app-console',['--output',app])
        report['generated_instructions']={n:(app/n).read_text() for n in ('AGENTS.md','README.md','pyproject.toml')}
        original={str(p.relative_to(app)):sha(p) for p in app.rglob('*') if p.is_file()}
        failed=False
        try:
            for action in ASSIST:
                teaql('assist-'+action.replace('/','-').replace('.','-'),'python-assist-'+action)
            venv=scratch/'venv';run('venv',[sys.executable,'-m','venv',venv]);python=venv/'bin/python'
            run('install',[python,'-m','pip','install','--disable-pip-version-check',
                '--index-url','https://pypi.org/simple','-c',CASE/'dependencies.txt',app])
            report['resolved_dependencies']=run('resolved-dependencies',[python,'-m','pip','freeze']).splitlines()
            origin=json.loads(run('runtime-origin',[python,'-c',
                "import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
            require(origin=={'version':'0.7.0','direct_url':None},'Require public pinned runtime')
            report['runtime']=origin
            yield python,run
        except BaseException:
            failed=True;raise
        finally:
            changed=[n for n,d in original.items() if not (app/n).is_file() or sha(app/n)!=d]
            report['generated_files_unchanged']=len(original)-len(changed)
            report['generated_files_changed']=changed
            report['scratch_logical_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())
            if not failed:require(not changed,'Generated files changed: '+str(changed))
