#!/usr/bin/env python3
"""Public-package School Boolean queries with a source-rendered Assist recipe."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from verify import CASE, require, sha
from query_consumer import public_consumer
from verify_directory import check_rows
from verify_value_states import snapshot

SOURCES=('school_app.py','school_value_states.py','school_directory.py','directory-fixture.json',
         'query_consumer.py','verify_directory.py','verify_value_states.py','value_states_consumer.py',
         'verify.py','dependencies.txt','school_boolean_groups.py','verify_boolean_groups.py',
         'boolean-assist-school.md','boolean-assist-source.json')


def result(output, prefix):
    values=[json.loads(line.removeprefix(prefix)) for line in output.splitlines() if line.startswith(prefix)]
    require(len(values)==1 and values[0]['status']=='PASS','Require one actual native result')
    return values[0]


def verify(options, report, evidence):
    authority=json.loads((CASE/'boolean-assist-source.json').read_text())
    require(authority['status']=='source-rendered-candidate-not-deployed','Keep public Assist gap explicit')
    require(sha(CASE/'boolean-assist-school.md')==authority['rendered_school_sha256'],'Assist source drift')
    report['assist_authority']=authority
    with public_consumer(options,report,evidence,SOURCES) as (python,run):
        run('compile',[python,'-m','py_compile',CASE/'school_boolean_groups.py'])
        database=evidence/'school.sqlite'
        result(run('seed',[python,CASE/'school_directory.py','--database',database,'--phase','seed']),
               'SCHOOL_DIRECTORY_RESULT ')
        before=snapshot(database);check_rows(before,False)
        for phase in ('grouped','restart'):
            native=result(run(phase,[python,*(['-O'] if phase=='restart' else []),
                CASE/'school_boolean_groups.py','--database',database]),'SCHOOL_BOOLEAN_RESULT ')
            require(snapshot(database)==before,'Read-only grouping changed any stored value')
            report.setdefault('cases',[]).append({'phase':phase,'value':native['value']})
        tombstone=evidence/'tombstone-control.sqlite';shutil.copyfile(database,tombstone)
        with sqlite3.connect(tombstone) as connection:
            connection.execute('UPDATE school_data SET version=-2 WHERE id=2')
        control=snapshot(tombstone)
        expected=json.loads(json.dumps(before));expected['school_data'][1]['version']=-2
        require(control==expected,'Controlled tombstone fixture changed more than its version')
        native=result(run('tombstone-control',[python,'-O',CASE/'school_boolean_groups.py',
            '--database',tombstone,'--tombstone-control']),'SCHOOL_BOOLEAN_RESULT ')
        require(snapshot(tombstone)==control,'Queries changed the tombstone fixture')
        report['tombstone_control']={'fixture':'Independent SQLite copy with School 2 version set to -2; not a TeaQL deletion-API test',
            'value':native['value'],'database_sha256':sha(tombstone)}
        damaged=evidence/'corrupted-directory.sqlite';shutil.copyfile(database,damaged)
        with sqlite3.connect(damaged) as c:c.execute('UPDATE school_data SET student_capacity=999 WHERE id=2')
        try:check_rows(snapshot(damaged),False)
        except RuntimeError as error:report['negative_oracle']={'status':'PASS','rejected':str(error),'database_sha256':sha(damaged)}
        else:raise RuntimeError('Independent oracle accepted corrupted data')
        report['independent_snapshot']=before;report['database_sha256']=sha(database)
        require(all(sha(CASE/n)==d for n,d in report['source_sha256'].items()),'Source drift during execution')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve()
    evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Protect earlier evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Published Python 0.7.0 / Linux / SQLite; public generated additive School SDK plus source-rendered Assist recipe; grouping, count, branch-copy and live-row controls; no public Assist deployment, policy/permission, other runtime or provider qualification',
        'commands':[]}
    try:verify(options,report,evidence);report['status']='PASS'
    except Exception as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
