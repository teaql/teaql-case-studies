#!/usr/bin/env python3
"""Verify real retained-ID jumps, expiry, capacity, scope and live-value limits."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from retained_source_consumer import selected_retained_consumer as retained_consumer
from verify import CASE,SOURCES,sha
from check_database import check,require
from check_retained_database import check as check_retained,snapshot

PROFILE_SOURCES=[*SOURCES,'native_consumer.py','graph_consumer.py','graph-fixture.json',
    'order_graph_queries.py','order_aggregate_projection.py','retained_consumer.py','retained_setup.py',
    'retained_store.py','order_retained_pages.py','check_retained_database.py','verify_retained_pages.py',
    'retained-change-fixture.json','retained-assist-customer-order.md','retained-assist-source.json',
    'missing-assist-retained-2026-12-10.json','retained_source_consumer.py','retained-runtime-source.json',
    'build_retained_runtime.py']


def verify(options,report,evidence):
    authority=json.loads((CASE/'retained-assist-source.json').read_text())
    require(authority['status']=='source-rendered-candidate-not-deployed' and
        sha(CASE/'retained-assist-customer-order.md')==authority['rendered_customer_order_sha256'],
        'Preserve current public Assist omission/source candidate identity')
    report['assist_authority']=authority
    fixture=json.loads((CASE/'graph-fixture.json').read_text());change=json.loads((CASE/'retained-change-fixture.json').read_text())
    with retained_consumer(options,report,evidence,PROFILE_SOURCES) as (python,run):
        run('compile',[python,'-m','py_compile',CASE/'order_retained_pages.py',CASE/'retained_setup.py',CASE/'retained_store.py'])
        database=evidence/'order.sqlite'
        run('seed',[python,CASE/'order_app.py','--database',database,'--fixture',CASE/'graph-fixture.json','--phase','seed'])
        check(database,'seed',fixture);baseline=snapshot(database);baseline_file=evidence/'baseline.json'
        baseline_file.write_text(json.dumps(baseline,indent=2)+'\n');report['independent_before']=baseline
        report['cases']=[];failures=[]
        for phase in ['jumps','expiry','capacity','scope','empty','guards','consistency','restart']:
            try:
                output=run(phase,[python,'-O',CASE/'order_retained_pages.py','--database',database,'--phase',phase])
                values=[json.loads(line.removeprefix('ORDER_RETAINED_RESULT ')) for line in output.splitlines() if line.startswith('ORDER_RETAINED_RESULT ')]
                require(len(values)==1 and values[0]['status']=='PASS','Require one complete native retained result')
                report['cases'].append(values[0])
            except RuntimeError as error:
                failures.append(phase);report['cases'].append({'status':'FAIL','phase':phase,'diagnostic':str(error)})
            check_retained(database,baseline,change,phase in ['consistency','restart'])
        report['independent_after']=snapshot(database);report['native_processes_attempted']=9
        require(not failures,'Retained native phases failed (diagnostics preserved): '+', '.join(failures))
        run('oracle-optimized',[sys.executable,'-O',CASE/'check_retained_database.py',database,
            '--baseline',baseline_file,'--fixture',CASE/'retained-change-fixture.json','--changed'])
        damaged=evidence/'corrupted-order.sqlite';shutil.copyfile(database,damaged)
        with sqlite3.connect(damaged) as connection:connection.execute("UPDATE customer_order_data SET order_note='corrupt' WHERE id=1")
        try:check_retained(damaged,baseline,change,True)
        except RuntimeError as error:
            require(str(error)=='Retained updated note mismatch','Precise negative oracle diagnostic')
            report['negative_oracle']={'status':'PASS','diagnostic':str(error),'database_sha256':sha(damaged)}
        else:raise RuntimeError('Independent oracle accepted corrupted retained row data')
        report['database_sha256']=sha(database)
        require(all(sha(CASE/name)==digest for name,digest in report['source_sha256'].items()),'Source drift during native verification')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--runtime-wheel',type=Path,help='Explicit locked local source candidate; never a published-package pass')
    p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Protect earlier native evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':('Local source-candidate Python runtime wheel' if options.runtime_wheel else 'Published Python0.7.0')+
            ' / Linux / SQLite; original model and five-Order graph fixture, source-rendered retained-page Assist candidate; real jump/expiry/capacity/actor+predicate-key/empty/guard/live-values/insertion/invalidation/restart controls, no distributed cache/authorization/other-provider qualification','commands':[]}
    try:verify(options,report,evidence);report['status']='PASS'
    except Exception as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
