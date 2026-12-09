#!/usr/bin/env python3
"""Independent complete SQLite oracle for typed School directory tasks."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from verify import CASE,require,sha
from query_consumer import public_consumer
from verify_value_states import snapshot

SOURCES=('school_app.py','school_value_states.py','school_directory.py','directory-fixture.json',
         'query_consumer.py','verify_directory.py','verify_value_states.py','value_states_consumer.py','verify.py','dependencies.txt')


def check_rows(state,inserted):
    fixture=json.loads((CASE/'directory-fixture.json').read_text())
    expected=fixture['initial']+([fixture['between_pages']] if inserted else [])
    rows=state['school_data'];require(len(rows)==len(expected),'Independent directory row count')
    for index,(row,value) in enumerate(zip(rows,expected),1):
        wanted={k:value[k] for k in ['name','address','established_date','student_capacity','website','annual_budget','campus_code']}
        wanted.update(id=index,platform=1,school_type=1001,active=int(value['active']),version=1)
        require(set(row)==set(wanted)|{'create_time','update_time'},'Check every School column')
        require(all(row[k]==v for k,v in wanted.items()),'Independent directory row mismatch: '+str(index))
        require(type(row['create_time']) is int and row['create_time']>1_000_000_000_000
                and row['update_time']>=row['create_time'],'Independent positive Unix-ms instants')
    require([(v['id'],v['code']) for v in state['school_type_data']]==[(1001,'PRIMARY'),(1002,'SECONDARY')],
            'Keep original constants')
    require(len(state['platform_data'])==1 and state['platform_data'][0]['id']==1,'Keep installation')


def verify(options,report,evidence):
    with public_consumer(options,report,evidence,SOURCES) as (python,run):
        run('compile',[python,'-m','py_compile',CASE/'school_directory.py'])
        database=evidence/'school.sqlite';states={}
        for phase in ('seed','inspect','insert','after'):
            output=run(phase,[python,*(['-O'] if phase=='after' else []),CASE/'school_directory.py',
                             '--database',database,'--phase',phase])
            values=[json.loads(line.removeprefix('SCHOOL_DIRECTORY_RESULT ')) for line in output.splitlines()
                    if line.startswith('SCHOOL_DIRECTORY_RESULT ')]
            require(len(values)==1 and values[0]['status']=='PASS','Require one actual native business result')
            state=snapshot(database);check_rows(state,phase in ('insert','after'));states[phase]=state
            if phase=='inspect':require(state==states['seed'],'Queries and rejected inputs changed stored data')
            if phase=='insert':
                require(state['school_data'][:4]==states['seed']['school_data'],'Insertion changed existing School values')
                for table in ('platform_data','school_type_data'):
                    require(state[table]==states['seed'][table],'Insertion changed installation/constants')
            if phase=='after':require(state==states['insert'],'Final read changed any stored row/column')
            report.setdefault('cases',[]).append({'phase':phase,'value':values[0]['value']})
        damaged=evidence/'corrupted-directory.sqlite';shutil.copyfile(database,damaged)
        with sqlite3.connect(damaged) as c:c.execute('UPDATE school_data SET student_capacity=999 WHERE id=2')
        try:check_rows(snapshot(damaged),True)
        except RuntimeError as error:report['negative_oracle']={'status':'PASS','rejected':str(error),'database_sha256':sha(damaged)}
        else:raise RuntimeError('Independent oracle accepted a corrupted directory')
        report['independent_snapshots']=states;report['database_sha256']=sha(database)
        require(all(sha(CASE/n)==d for n,d in report['source_sha256'].items()),'Source drift during execution')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve()
    evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Protect earlier evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Public Python 0.7.0 / Linux / SQLite; additive School model, four native directory processes on a fresh DB; no grouped OR, snapshot, retained-ID page, TFP or other-runtime qualification','commands':[]}
    try:verify(options,report,evidence);report['status']='PASS'
    except Exception as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
