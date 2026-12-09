#!/usr/bin/env python3
"""Verify soft deletion with a fresh published consumer and independent SQLite."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from verify import CASE, ASSIST, SOURCES, sha
from check_database import require, check


def snapshot(db):
    with sqlite3.connect(db.as_uri() + '?mode=ro',uri=True) as connection:
        return {table:{'columns':[r[1] for r in connection.execute('PRAGMA table_info('+table+')')],
                'rows':connection.execute('SELECT * FROM '+table+' ORDER BY id').fetchall()}
                for table in ['commerce_platform_data','order_status_data','customer_order_data','order_item_data']}


def verify(args, report, evidence):
    require(shutil.disk_usage(evidence).free >= 2*1024**3, 'Need 2 GiB free')
    env={**os.environ,'TEAQL_TELEMETRY_ENABLED':'false','PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1',
         'PIP_INDEX_URL':'https://pypi.org/simple','PIP_EXTRA_INDEX_URL':'','PIP_CONFIG_FILE':os.devnull}
    for name in ['PYTHONPATH','PYTHONHOME','PIP_FIND_LINKS']:env.pop(name,None)
    skill=args.skill_dir or os.environ.get('TEAQL_SKILL_DIR');cli=os.environ.get('TEAQL_CLI','cargo-teaql')
    report.update(source_sha256={n:sha(CASE/n) for n in [*SOURCES,'order_deletion.py','verify_deletion.py']},
                  model_source_sha256=sha(CASE/'model.xml'),python=sys.version.split()[0])
    from xml.etree import ElementTree as ET
    with tempfile.TemporaryDirectory(prefix='teaql-order-deletion-') as owned:
        scratch=Path(owned);report['_scratch']=owned;model=scratch/'model.xml';shutil.copyfile(CASE/'model.xml',model)
        (scratch/'tmp').mkdir();env.update(TMPDIR=str(scratch/'tmp'),PYTHONPYCACHEPREFIX=str(scratch/'bytecode'))
        if not skill:
            tree=ET.parse(model)
            for key in ['agent','agent_version','llm_provider','llm_model','skill_version']:tree.getroot().set(key,'unknown')
            tree.write(model,encoding='utf-8',xml_declaration=True)
        from hashlib import sha256
        def run(label, argv):
            argv=[str(v) for v in argv];value=subprocess.run(argv,cwd=scratch,env=env,text=True,capture_output=True,timeout=600)
            output=value.stdout+value.stderr;(evidence/(label+'.log')).write_text(output)
            report['commands'].append({'step':label,'argv':argv,'exit_code':value.returncode,'log_sha256':sha256(output.encode()).hexdigest()})
            require(value.returncode==0,label+' failed:\n'+output);print('PASS '+label,flush=True);return value.stdout
        def teaql(label, action, extra=()):
            if skill:run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            return run(label,[cli,'--endpoint-prefix','https://api.teaql.io/latest/','--input',model,action,*extra])
        require(run('client',[cli,'--version']).strip()=='teaql 2.0.14','Use pinned client')
        report['deployed_components']=run('deployed-components',[cli,'version'])
        evaluated=teaql('evaluate','evaluate');counts={}
        for name in ['Errors','Warnings','Suggestions']:
            match=re.search(r'\*\*'+name+r'\*\*:\s*(\d+)',evaluated);require(match is not None,'Malformed evaluation');counts[name.lower()]=int(match[1])
        require(not any(counts.values()),'Repair the model first');report['evaluation']=counts;shutil.copyfile(model,evidence/'evaluated-model.xml')
        app=scratch/'python-app-console';teaql('generate','python-app-console',['--output',app])
        report['generated_instructions']={n:(app/n).read_text() for n in ['AGENTS.md','README.md','pyproject.toml']}
        original={str(p.relative_to(app)):sha(p) for p in app.rglob('*') if p.is_file()}
        for action in [*ASSIST,'query/customer_order.id','query/customer_order.version']:
            teaql('assist-'+action.replace('/','-').replace('.','-'),'python-assist-'+action)
        venv=scratch/'venv';run('venv',[sys.executable,'-m','venv',venv]);python=venv/'bin/python'
        run('install',[python,'-m','pip','install','--disable-pip-version-check','--index-url','https://pypi.org/simple','-c',CASE/'dependencies.txt',app])
        origin=json.loads(run('runtime-origin',[python,'-c',"import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
        require(origin=={'version':'0.7.0','direct_url':None},'Only public pinned runtime qualifies');report['runtime']=origin
        run('compile',[python,'-m','py_compile',CASE/'order_deletion.py']);db=evidence/'order.sqlite'
        for phase in ['bootstrap','seed']:run(phase,[python,CASE/'order_app.py','--database',db,'--phase',phase])
        check(db,'seed',json.loads((CASE/'fixture.json').read_text()));before=snapshot(db)
        report['cases']=[]
        for phase in ['delete','restart']:
            output=run(phase,[python,'-O',CASE/'order_deletion.py','--database',db,'--phase',phase])
            values=[json.loads(line.removeprefix('ORDER_DELETION_RESULT ')) for line in output.splitlines() if line.startswith('ORDER_DELETION_RESULT ')]
            require(len(values)==1 and values[0]['status']=='PASS','Require one complete native result');report['cases'].append(values[0])
        after=snapshot(db);target=report['cases'][0]['value']['before']['id']
        for table,data in before.items():
            actual=after[table];require(data['columns']==actual['columns'] and len(data['rows'])==len(actual['rows']), 'Preserve physical schema/row counts')
            for old,new in zip(data['rows'],actual['rows']):
                if table=='customer_order_data' and old[data['columns'].index('id')]==target:
                    for column,left,right in zip(data['columns'],old,new):
                        if column=='version':require(left>0 and right<0,'Retain a negative stored version')
                        elif column=='update_time':require(right>=left,'Update time must not go backward')
                        else:require(left==right,'Retain deleted Order business identity/value: '+column)
                else:require(old==new,'Unrelated stored row changed: '+table)
        require(report['cases'][1]['value']==report['cases'][0]['value']['tombstone'],'New process must read identical retained tombstone')
        report['independent_before']=before;report['independent_after']=after
        require(all((app/n).is_file() and sha(app/n)==digest for n,digest in original.items()),'Generated library changed')
        report['generated_files_unchanged']=len(original);report['database_sha256']=sha(db)
        report['scratch_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--skill-dir',type=Path);args=p.parse_args();args.report=args.report.resolve();evidence=args.report.with_suffix('.evidence')
    if args.report.exists() or evidence.exists():p.error('Choose a fresh report/evidence path')
    evidence.mkdir(parents=True);r={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),'scope':'Fresh public Python 0.7.0 / Linux / SQLite Order soft deletion; no recovery qualification','commands':[]}
    try:verify(args,r,evidence);r['status']='PASS'
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as error:r['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in r:r['scratch_removed']=not Path(r.pop('_scratch')).exists()
        if not r.get('scratch_removed'):r['status']='FAIL'
        args.report.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({'status':r['status'],'report':str(args.report),'scratch_removed':r.get('scratch_removed')}),flush=True)
    return 0 if r['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
