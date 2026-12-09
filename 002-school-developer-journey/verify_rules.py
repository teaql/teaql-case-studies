#!/usr/bin/env python3
"""Verify published-runtime registered rules/i18n with real generated School saves."""
import sys
sys.dont_write_bytecode=True
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from verify import CASE,command,counts,require,sha

SOURCES=['school_app.py','school_rules.py','school-fixture.json','dependencies.txt','verify.py','verify_rules.py','framework-rules-source.json']


def verify(options,report,evidence):
    require(shutil.disk_usage(evidence).free>=2*1024**3,'Need 2 GiB free')
    env={**os.environ,'TEAQL_TELEMETRY_ENABLED':'false','PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1','PIP_INDEX_URL':'https://pypi.org/simple','PIP_EXTRA_INDEX_URL':'','PIP_CONFIG_FILE':os.devnull}
    for key in ['PYTHONPATH','PYTHONHOME','PIP_FIND_LINKS']:env.pop(key,None)
    skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR');cli=os.environ.get('TEAQL_CLI','cargo-teaql')
    report.update({'case_id':CASE.name,'python':sys.version.split()[0],'model_source_sha256':sha(CASE/'model.xml'),'source_sha256':{name:sha(CASE/name) for name in SOURCES}})
    with tempfile.TemporaryDirectory(prefix='teaql-school-rules-') as own:
        scratch=Path(own);report['_scratch']=own;model=scratch/'model.xml';shutil.copyfile(CASE/'model.xml',model)
        (scratch/'tmp').mkdir();env['TMPDIR']=str(scratch/'tmp');env['PYTHONPYCACHEPREFIX']=str(scratch/'bytecode')
        if not skill:
            tree=ET.parse(model)
            for key in ['agent','agent_version','llm_provider','llm_model','skill_version']:tree.getroot().set(key,'unknown')
            tree.write(model,encoding='utf-8',xml_declaration=True)
        def run(label,argv):return command(label,[str(v) for v in argv],scratch,env,report,evidence)
        def teaql(label,action,extra=()):
            if skill:run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            return run(label,[cli,'--endpoint-prefix','https://api.teaql.io/latest/','--input',model,action,*extra])
        require(run('client',[cli,'--version']).strip()=='teaql 2.0.14','Use pinned client')
        report['deployed_components']=run('deployed-components',[cli,'version'])
        report['evaluation']=counts(teaql('evaluate','evaluate'));require(not any(report['evaluation'].values()),'Repair model before generation')
        shutil.copyfile(model,evidence/'evaluated-model.xml');report['submitted_model_sha256']=sha(model)
        app=scratch/'python-app-console';teaql('generate','python-app-console',['--output',app])
        report['generated_instructions']={name:(app/name).read_text() for name in ['AGENTS.md','README.md','pyproject.toml']}
        original={str(p.relative_to(app)):sha(p) for p in app.rglob('*') if p.is_file()}
        for action in ['ensure-schema','write/school','query/school','expression/school','query/platform','runtime-custom/school','i18n/school','query/school.name','query/school.address','query/school.student_capacity']:
            teaql('assist-'+action.replace('/','-').replace('.','-'),'python-assist-'+action)
        venv=scratch/'venv';run('venv',[sys.executable,'-m','venv',venv]);python=venv/'bin/python'
        run('install',[python,'-m','pip','install','--disable-pip-version-check','--index-url','https://pypi.org/simple','-c',CASE/'dependencies.txt',app])
        report['resolved_dependencies']=run('resolved-dependencies',[python,'-m','pip','freeze']).splitlines()
        origin=json.loads(run('runtime-origin',[python,'-c',"import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
        require(origin=={'version':'0.7.0','direct_url':None},'Only exact public runtime qualifies');report['runtime']=origin
        authority=json.loads((CASE/'framework-rules-source.json').read_text())
        probe="import importlib.metadata as m,hashlib,json;d=m.distribution('teaql');names="+repr(list(authority['files']))+";print(json.dumps({n:hashlib.sha256(d.locate_file(n).read_bytes()).hexdigest() for n in names}))"
        hashes=json.loads(run('framework-artifact-hashes',[python,'-c',probe]));require(hashes==authority['files'],'Public framework interfaces must match reviewed release source');report['framework_files']=hashes
        run('compile',[python,'-m','py_compile',CASE/'school_rules.py'])
        catalog=app/'teaql-i18n.json';shutil.copyfile(catalog,evidence/'generated-i18n-catalog.json');report['catalog_sha256']=sha(catalog)
        db=evidence/'school.sqlite';output=run('native-rules',[python,'-O',CASE/'school_rules.py','--database',db,'--catalog',catalog])
        values=[json.loads(line.removeprefix('SCHOOL_RULES_RESULT ')) for line in output.splitlines() if line.startswith('SCHOOL_RULES_RESULT ')];require(len(values)==1 and values[0]['status']=='PASS','One complete actual rule result required');report['business']=values[0]
        fixture=json.loads((CASE/'school-fixture.json').read_text())
        with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as connection:
            rows=connection.execute('SELECT id,platform,school_type,name,address,established_date,student_capacity,active,version FROM school_data').fetchall()
            require(rows==[(1,1,1001,fixture['name'],fixture['address'],fixture['established_date'],fixture['student_capacity'],1,1)],'Independent complete stored School values/version must match normalized fixture')
            require(connection.execute('SELECT count(*) FROM platform_data').fetchone()==(1,),'No duplicate root')
            require(connection.execute('SELECT id,code FROM school_type_data ORDER BY id').fetchall()==[(1001,'PRIMARY'),(1002,'SECONDARY')],'No duplicate or altered constants')
        report['independent_sql']=rows;report['database_sha256']=sha(db)
        require(all((app/name).is_file() and sha(app/name)==digest for name,digest in original.items()),'Generated library changed');report['generated_files_unchanged']=len(original)
        report['assist_boundary']='Public runtime-custom Assist lacks the registration recipe. Domain Q/E comes from current Assist; framework-only CheckerRegistry/Value/CheckResult interfaces are verified against the exact public wheel, never generated domain implementation.'
        report['scratch_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Choose a fresh report/evidence path')
    evidence.mkdir(parents=True);r={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),'scope':'Fresh public Python 0.7.0 / Linux / SQLite; registered custom Fix/Checker preserving generated checks; en and zh-CN presentation; no other runtime qualification','commands':[]}
    try:verify(options,r,evidence);r['status']='PASS'
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as error:r['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in r:r['scratch_removed']=not Path(r.pop('_scratch')).exists()
        if not r.get('scratch_removed'):r['status']='FAIL'
        options.report.write_text(json.dumps(r,indent=2,ensure_ascii=False)+'\n');print(json.dumps({'status':r['status'],'report':str(options.report),'scratch_removed':r.get('scratch_removed')}),flush=True)
    return 0 if r['status']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
