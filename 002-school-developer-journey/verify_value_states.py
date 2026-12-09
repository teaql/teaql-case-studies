#!/usr/bin/env python3
"""Run seven real School processes and compare every persisted row independently."""
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from verify import CASE, require, sha
from value_states_consumer import public_consumer

SOURCES=('school_app.py','school_value_states.py','school-fixture.json','dependencies.txt',
         'verify.py','value_states_consumer.py','verify_value_states.py')
TABLES=('platform_data','school_type_data','school_data')


def snapshot(database):
    with sqlite3.connect(f'file:{database}?mode=ro',uri=True) as connection:
        connection.row_factory=sqlite3.Row
        return {table:[dict(row) for row in connection.execute(f'SELECT * FROM {table} ORDER BY id')]
                for table in TABLES}


def check_school(state,website,version):
    rows=state['school_data'];require(len(rows)==1,'Exactly one School row must exist')
    row=rows[0];fixture=json.loads((CASE/'school-fixture.json').read_text())
    wanted={'id':1,'platform':1,'school_type':1001,'name':fixture['name'],
        'address':fixture['address'],'established_date':fixture['established_date'],
        'student_capacity':fixture['student_capacity'],'active':1,'website':website,
        'annual_budget':'12345.6700001','campus_code':'CAMPUS-0042','version':version}
    require(set(row)==set(wanted)|{'create_time','update_time'},'Check every School column')
    require(all(row[k]==v for k,v in wanted.items()),'Independent School scalar/relationship mismatch')
    require(type(row['create_time']) is int and row['create_time']>1_000_000_000_000,
            'Creation instant must be positive Unix milliseconds in SQLite')
    require(type(row['update_time']) is int and row['update_time']>=row['create_time'],
            'Update instant must remain valid Unix milliseconds')
    return row


def verify(options,report,evidence):
    with public_consumer(options,report,evidence,SOURCES) as (python,run):
        run('compile',[python,'-m','py_compile',CASE/'school_value_states.py'])
        database=evidence/'school.sqlite';states={};results={}
        for phase in ('empty','create','inspect','empty-string','clear','required','restart'):
            output=run(phase,[python,*(['-O'] if phase=='restart' else []),
                CASE/'school_value_states.py','--database',database,'--phase',phase])
            captures=[json.loads(line.removeprefix('SCHOOL_VALUE_STATES_RESULT '))
                      for line in output.splitlines() if line.startswith('SCHOOL_VALUE_STATES_RESULT ')]
            require(len(captures)==1 and captures[0]['status']=='PASS','Require one actual native result')
            value=captures[0]['value'];results[phase]=value;state=snapshot(database);states[phase]=state
            require(len(state['platform_data'])==1 and state['platform_data'][0]['id']==1,'Keep installation root')
            require([(v['id'],v['code']) for v in state['school_type_data']]==[(1001,'PRIMARY'),(1002,'SECONDARY')],
                    'Keep original constants')
            if phase=='empty':
                require(not state['school_data'] and value['selectedSize']==0,'Loaded empty means zero actual rows')
            else:
                version=1 if phase in ('create','inspect') else 2 if phase=='empty-string' else 3
                row=check_school(state,'' if phase=='empty-string' else None,version)
                baseline=states['create']['school_data'][0]
                require(row['create_time']==baseline['create_time'],'Creation instant must stay unchanged')
                native=value['school'] if 'school' in value else value
                instant=datetime.fromtimestamp(row['create_time']//1000,timezone.utc)+timedelta(milliseconds=row['create_time']%1000)
                require(native['createdType']=='datetime' and native['created']==str(instant),
                        'Native UTC instant must equal independent SQL milliseconds exactly')
                if phase in ('inspect','required','restart'):
                    prior='create' if phase=='inspect' else 'clear'
                    require(state==states[prior],'Read or rejected write changed any stored row/column')
                if phase in ('empty-string','clear'):
                    prior=states['inspect' if phase=='empty-string' else 'empty-string']['school_data'][0]
                    require(all(row[k]==v for k,v in prior.items() if k not in ('website','version','update_time')),
                            'Website edit changed unrelated persisted values')
            if phase!='empty':
                for table in ('platform_data','school_type_data'):
                    require(state[table]==states['empty'][table],'Business task changed installation/constants')
            report.setdefault('cases',[]).append({'phase':phase,'value':value})
        with sqlite3.connect(f'file:{database}?mode=ro',uri=True) as c:
            columns={row[1]:row for row in c.execute('PRAGMA table_info(school_data)')}
            require(columns['website'][3]==0 and columns['name'][3]==1,'Model optionality must reach physical nullability')
            report['column_nullability']={k:{'type':v[2],'not_null':v[3]} for k,v in columns.items()}
        damaged=evidence/'corrupted-website.sqlite';shutil.copyfile(database,damaged)
        with sqlite3.connect(damaged) as c:c.execute("UPDATE school_data SET website='deliberately damaged'")
        try:check_school(snapshot(damaged),None,3)
        except RuntimeError as error:report['negative_oracle']={'status':'PASS','rejected':str(error),'database_sha256':sha(damaged)}
        else:raise RuntimeError('Independent oracle accepted a corrupted optional field')
        report['independent_snapshots']=states;report['database_sha256']=sha(database)
        require(all(sha(CASE/n)==d for n,d in report['source_sha256'].items()),'Application sources drifted during execution')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve()
    evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Protect earlier reports and evidence')
    evidence.mkdir(parents=True)
    report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Public Python 0.7.0 / Linux / SQLite; additive School model on a fresh database, no migration or other-runtime qualification','commands':[]}
    try:
        verify(options,report,evidence);report['status']='PASS'
    except Exception as error:
        report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
