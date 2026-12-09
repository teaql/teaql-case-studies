#!/usr/bin/env python3
"""Build a fresh public consumer and verify the native Order business task."""
from datetime import datetime,timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from check_database import check,require

CASE=Path(__file__).resolve().parent
SOURCES=['order_app.py','check_database.py','verify.py','fixture.json','expectations.json','dependencies.txt']
ASSIST=['ensure-schema','query/commerce_platform','write/customer_order','query/customer_order','expression/customer_order',
        'write/order_item','query/order_item','expression/order_item','debug/customer_order',
        'query/customer_order.order_item_list','query/customer_order.order_note','query/customer_order.order_number',
        'query/customer_order.order_status','query/customer_order.currency_code','query/customer_order.total_minor',
        'query/order_item.sku_code','query/order_item.product_name','query/order_item.quantity',
        'query/order_item.unit_price_minor','query/order_item.line_total_minor']


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clone(source,target):
    with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as reader,sqlite3.connect(target) as writer:
        reader.backup(writer)


def verify(options,report,evidence):
    require(shutil.disk_usage(evidence).free>=2*1024**3,'Need 2 GiB free')
    env={**os.environ,'TEAQL_TELEMETRY_ENABLED':'false','PIP_INDEX_URL':'https://pypi.org/simple','PIP_EXTRA_INDEX_URL':'','PIP_CONFIG_FILE':os.devnull,'PYTHONNOUSERSITE':'1'}
    for name in ['PYTHONPATH','PYTHONHOME','PIP_FIND_LINKS']:env.pop(name,None)
    skill=options.skill_dir or os.environ.get('TEAQL_SKILL_DIR');cli=os.environ.get('TEAQL_CLI','cargo-teaql')
    report.update({'case_id':CASE.name,'python':sys.version.split()[0],'source_sha256':{name:sha(CASE/name) for name in SOURCES},'model_source_sha256':sha(CASE/'model.xml')})
    with tempfile.TemporaryDirectory(prefix='teaql-order-case-') as own:
        scratch=Path(own);report['_scratch']=own;model=scratch/'model.xml';shutil.copyfile(CASE/'model.xml',model)
        if not skill:
            tree=ET.parse(model)
            for key in ['agent','agent_version','llm_provider','llm_model','skill_version']:tree.getroot().set(key,'unknown')
            tree.write(model,encoding='utf-8',xml_declaration=True)
        def run(label,argv,cwd=scratch,allowed=(0,)):
            argv=[str(v) for v in argv];start=time.monotonic();r=subprocess.run(argv,cwd=cwd,env=env,text=True,capture_output=True,timeout=300)
            output=r.stdout+r.stderr;log=evidence/(label+'.log');log.write_text(output)
            report['commands'].append({'step':label,'argv':argv,'exit_code':r.returncode,'seconds':round(time.monotonic()-start,3),'log_sha256':sha(log)})
            require(r.returncode in allowed,label+' failed:\n'+output);print('PASS '+label,flush=True);return r.stdout
        def teaql(label,action,extra=()):
            if skill:run('stamp-'+label,[sys.executable,Path(skill)/'scripts/model_provenance.py','stamp','--input',model])
            return run(label,[cli,'--endpoint-prefix','https://api.teaql.io/latest/','--input',model,action,*extra])
        require(run('client',[cli,'--version']).strip()=='teaql 2.0.14','Use pinned client')
        report['deployed_components']=run('deployed-components',[cli,'version'])
        evaluated=teaql('evaluate','evaluate');counts={}
        for key in ['Errors','Warnings','Suggestions']:
            match=re.search(r'\*\*'+key+r'\*\*:\s*(\d+)',evaluated);require(match is not None,'Malformed evaluator result');counts[key.lower()]=int(match[1])
        require(not any(counts.values()),'Repair the model before generation');report['evaluation']=counts
        shutil.copyfile(model,evidence/'evaluated-model.xml');report['submitted_model_sha256']=sha(model)
        app=scratch/'python-app-console';teaql('generate','python-app-console',['--output',app])
        report['generated_instructions']={name:(app/name).read_text() for name in ['AGENTS.md','README.md','pyproject.toml']}
        original={str(p.relative_to(app)):sha(p) for p in app.rglob('*') if p.is_file()}
        for action in ASSIST:teaql('assist-'+action.replace('/','-').replace('.','-'),'python-assist-'+action)
        venv=scratch/'venv';run('venv',[sys.executable,'-m','venv',venv]);python=venv/'bin/python'
        run('install',[python,'-m','pip','install','--disable-pip-version-check','--index-url','https://pypi.org/simple','-c',CASE/'dependencies.txt',app])
        report['resolved_dependencies']=run('resolved-dependencies',[python,'-m','pip','freeze']).splitlines()
        origin=json.loads(run('runtime-origin',[python,'-c',"import importlib.metadata as m,json;d=m.distribution('teaql');print(json.dumps({'version':d.version,'direct_url':d.read_text('direct_url.json')}))"]))
        require(origin=={'version':'0.7.0','direct_url':None},'Only exact public runtime qualifies');report['runtime']=origin
        run('compile',[python,'-m','py_compile',CASE/'order_app.py',CASE/'check_database.py'])
        fixture=json.loads((CASE/'fixture.json').read_text());db=evidence/'order.sqlite';report['cases']=[]
        def execute(phase,database=db,optimized=False):
            output=run(phase,[python,*(['-O'] if optimized else []),CASE/'order_app.py','--database',database,'--phase',phase]);values=[json.loads(line.removeprefix('ORDER_RESULT ')) for line in output.splitlines() if line.startswith('ORDER_RESULT ')]
            require(len(values)==1 and values[0]['status']=='PASS','Require exactly one completed business result');report['cases'].append(values[0]);return values[0]
        execute('bootstrap');report['bootstrap']=check(db,'bootstrap',fixture)
        execute('seed');seed=check(db,'seed',fixture);report['seed_snapshot']=seed
        for phase in ['draft-graph','note-value','note-null','note-not-loaded','note-empty','invalid-quantity']:
            result=execute(phase)
            if phase.startswith('note-') and phase!='note-not-loaded':
                expected={'note-value':{'value':'Leave at reception','fallback':'Leave at reception'},'note-null':{'value':None,'fallback':'No note'},'note-empty':{'value':'','fallback':''}}[phase]
                require(result['value']==expected,'Loaded note state/fallback mismatch')
            if phase=='note-not-loaded':require(len(result['value'])==2 and all(v['type']=='TeaQLNotLoadedError' for v in result['value']),'Both missing-field operations must reject')
            if phase=='invalid-quantity':require(len(result['value'])==5 and all(v['rejected'] for v in result['value']),'All invalid business quantities must reject')
            require(check(db,'seed',fixture)==seed,'Read/rejected operation changed any stored field or timestamp')
        stale=evidence/'stale-order.sqlite';rollback=evidence/'rollback.sqlite';clone(db,stale);clone(db,rollback)
        execute('draft-edit');edited=check(db,'edited',fixture);read=execute('restart-readback',optimized=True)
        require(check(db,'edited',fixture)==edited,'Restart changed stored state');require(read['graph'][0]['totalMinor']==5100,'New process must read committed total')
        report['edited_snapshot']=edited
        execute('stale-order',stale);report['stale_snapshot']=check(stale,'stale-order',fixture)
        execute('rollback-probe',rollback);report['rollback_snapshot']=check(rollback,'rollback-probe',fixture)
        # Read-only oracle must retain its checks when Python optimization is enabled.
        for path,phase in [(db,'edited'),(stale,'stale-order'),(rollback,'rollback-probe')]:run('oracle-optimized-'+phase,[sys.executable,'-O',CASE/'check_database.py',path,phase])
        damaged=evidence/'corrupted-order.sqlite';clone(db,damaged)
        with sqlite3.connect(damaged) as writer:
            writer.execute("UPDATE order_item_data SET quantity=quantity+1 WHERE sku_code='SKU-NOTEBOOK' AND customer_order=(SELECT id FROM customer_order_data WHERE order_number='ORD-2026-1001')")
        run('oracle-negative-optimized',[sys.executable,'-O',CASE/'check_database.py',damaged,'edited'],allowed=(1,))
        require('Item quantity' in (evidence/'oracle-negative-optimized.log').read_text(),'Damaged fixture must fail its precise independent quantity check')
        report['negative_oracle']={'exit_code':1,'python_optimized':True,'diagnostic':'Item quantity','original_databases_preserved':True}
        changed=[name for name,digest in original.items() if not (app/name).is_file() or sha(app/name)!=digest]
        require(not changed,'Generated files changed: '+str(changed));report['generated_files_unchanged']=len(original)
        require(len(report['cases'])==12,'All native business processes must complete');report['native_processes']=12
        report['database_sha256']={p.name:sha(p) for p in evidence.glob('*.sqlite')}
        report['policy_warning']='MUTATION-POLICY-001 generated_default retained; no production authorization approval'
        report['scratch_bytes_before_cleanup']=sum(p.stat().st_size for p in scratch.rglob('*') if p.is_file())


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Choose new receipt/evidence paths')
    evidence.mkdir(parents=True);r={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),'scope':'Fresh public Python 0.7.0 / Linux / SQLite Order graph, note states, audited edit, real stale/rollback SQL controls','commands':[]}
    try:verify(options,r,evidence);r['status']='PASS'
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as error:r['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in r:r['scratch_removed']=not Path(r.pop('_scratch')).exists()
        if not r.get('scratch_removed'):r['status']='FAIL'
        options.report.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({'status':r['status'],'report':str(options.report),'scratch_removed':r.get('scratch_removed')}),flush=True)
    return 0 if r['status']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
