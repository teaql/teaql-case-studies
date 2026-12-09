#!/usr/bin/env python3
"""Verify real Python School work and cleanup with independent retained SQL state."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from verify import CASE,require,sha
from async_consumer import public_consumer

SOURCES=('school_app.py','school_async_owned.py','async_consumer.py','verify_async_owned.py',
         'school-fixture.json','dependencies.txt','verify.py')


def snapshot(database):
    with sqlite3.connect(f'file:{database}?mode=ro',uri=True) as c:
        c.row_factory=sqlite3.Row
        return {t:[dict(v) for v in c.execute(f'SELECT * FROM {t} ORDER BY id')]
                for t in ['platform_data','school_type_data','school_data']}


def check_state(state):
    fixture=json.loads((CASE/'school-fixture.json').read_text());rows=state['school_data']
    require(len(rows)==1,'One actual School must persist')
    expected={k:fixture[k] for k in ['name','address','established_date','student_capacity']}
    expected.update(id=1,platform=1,school_type=1001,active=int(fixture['active']),version=1)
    row=rows[0];require(set(row)==set(expected)|{'create_time','update_time'},'Check every original School column')
    require(all(row[k]==v for k,v in expected.items()),'Independent School business values differ')
    require(type(row['create_time']) is int and row['create_time']>1_000_000_000_000
            and row['update_time']>=row['create_time'],'Keep valid stored millisecond instants')
    require(len(state['platform_data'])==1 and state['platform_data'][0]['id']==1,'Keep installation')
    require([(v['id'],v['code']) for v in state['school_type_data']]==[(1001,'PRIMARY'),(1002,'SECONDARY')],
            'Keep modeled constants')


def verify(options,report,evidence):
    with public_consumer(options,report,evidence,SOURCES) as (python,run):
        run('compile',[python,'-m','py_compile',CASE/'school_async_owned.py'])
        database=evidence/'school.sqlite';states={}
        for phase in ['create','read','fail']:
            output=run(phase,[python,*(['-O'] if phase=='fail' else []),CASE/'school_async_owned.py',
                             '--database',database,'--phase',phase])
            results=[json.loads(s.removeprefix('SCHOOL_ASYNC_OWNER_RESULT ')) for s in output.splitlines()
                     if s.startswith('SCHOOL_ASYNC_OWNER_RESULT ')]
            require(len(results)==1 and results[0]['status']=='PASS','Require one actual native task/control result')
            v=results[0];require(v['providerCloseCalls']==v['telemetryShutdownCalls']==1
                and v['cleanupAwaitedBeforeProcessResult'],'Each owned cleanup must really complete once')
            require(v['taskOutcome']==('expected-application-error' if phase=='fail' else 'completed'),
                    'Keep real application-error control separate from successful business work')
            if phase=='fail':require(v['observedError']['type']=='TaskProbeFailure','Do not swallow a runtime/cleanup error')
            state=snapshot(database);check_state(state);states[phase]=state
            if phase!='create':require(state==states['create'],'Read/failure/cleanup changed stored rows or columns')
            report.setdefault('cases',[]).append(v)
        damaged=evidence/'corrupted-school.sqlite';shutil.copyfile(database,damaged)
        with sqlite3.connect(damaged) as c:c.execute('UPDATE school_data SET student_capacity=801')
        try:check_state(snapshot(damaged))
        except RuntimeError as error:report['negative_oracle']={'status':'PASS','rejected':str(error),'database_sha256':sha(damaged)}
        else:raise RuntimeError('Independent oracle accepted corruption')
        report['independent_snapshots']=states;report['database_sha256']=sha(database)
        require(all(sha(CASE/n)==d for n,d in report['source_sha256'].items()),'Source drift during execution')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve()
    evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Protect earlier reports/evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Public Python 0.7.0 / Python3.10 / Linux / SQLite; real awaited School task and actual provider-close/telemetry-shutdown calls in normal and planned application-error paths; no cancellation/web-host/exporter/other-runtime qualification','commands':[]}
    try:verify(options,report,evidence);report['status']='PASS'
    except Exception as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
