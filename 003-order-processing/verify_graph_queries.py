#!/usr/bin/env python3
"""Fresh public-package graph queries with a complete independent four-table oracle."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from graph_consumer import graph_consumer
from verify import CASE, SOURCES, sha
from check_database import check, require

PROFILE_SOURCES=[*SOURCES,'native_consumer.py','graph_consumer.py','graph-fixture.json',
    'order_graph_queries.py','verify_graph_queries.py','order_query_guards.py',
    'order_aggregate_projection.py','aggregate-assist-customer-order.md','aggregate-assist-source.json',
    'missing-assist-aggregate-2026-12-10.json']


def verify(options, report, evidence):
    fixture=json.loads((CASE/'graph-fixture.json').read_text())
    authority=json.loads((CASE/'aggregate-assist-source.json').read_text())
    rendered=(CASE/'aggregate-assist-customer-order.md').read_text()
    require(authority['status']=='source-rendered-candidate-not-deployed' and
        sha(CASE/'aggregate-assist-customer-order.md')==authority['rendered_customer_order_sha256'],
        'Preserve the aggregate Assist candidate/source distinction')
    recipe=(CASE/'order_aggregate_projection.py').read_text().split('\n',1)[1].strip()
    require(recipe in rendered,'Application aggregate preparation must match retained Assist exactly')
    report['aggregate_assist_authority']=authority
    with graph_consumer(options,report,evidence,PROFILE_SOURCES) as (python,run):
        run('compile',[python,'-m','py_compile',CASE/'order_graph_queries.py'])
        database=evidence/'order.sqlite'
        run('seed',[python,CASE/'order_app.py','--database',database,'--fixture',CASE/'graph-fixture.json','--phase','seed'])
        before=check(database,'seed',fixture)
        require(len(before['orders'])==5 and len(before['items'])==7,'Require multiple parents and null/zero controls')
        report['cases']=[];failures=[]
        for phase in ('deep','top','n-plus-one','statistics','grouped','facets','deep-restart'):
            actual='deep' if phase=='deep-restart' else phase
            try:
                output=run(phase,[python,*(['-O'] if phase=='deep-restart' else []),
                    CASE/'order_graph_queries.py','--database',database,'--phase',actual])
                values=[json.loads(line.removeprefix('ORDER_GRAPH_QUERY_RESULT ')) for line in output.splitlines()
                    if line.startswith('ORDER_GRAPH_QUERY_RESULT ')]
                require(len(values)==1 and values[0]['status']=='PASS','Require exactly one actual native task result')
                report['cases'].append({'phase':phase,'status':'PASS','value':values[0]['value']})
            except RuntimeError as error:
                failures.append(phase)
                report['cases'].append({'phase':phase,'status':'FAIL','diagnostic':str(error)})
            require(check(database,'seed',fixture)==before,'Read changed stored values in the complete graph')
        require(not failures,'Native phases failed (original diagnostics retained): '+', '.join(failures))
        output=run('query-guards',[python,'-O',CASE/'order_query_guards.py','--database',database])
        guards=[json.loads(line.removeprefix('ORDER_QUERY_GUARDS_RESULT ')) for line in output.splitlines()
            if line.startswith('ORDER_QUERY_GUARDS_RESULT ')]
        require(len(guards)==1 and guards[0]['status']=='PASS' and len(guards[0]['cases'])==4,
            'Require four real query guard rejections')
        report['query_guards']=guards[0]['cases'];report['native_processes']=9
        require(check(database,'seed',fixture)==before,'Rejected query changed the complete stored graph')
        # Derive the amount grouping independently from retained SQLite rows, not app output.
        with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as connection:
            grouped=[dict(zip(['buyer','amount','orders'],row)) for row in connection.execute(
                "SELECT buyer_reference,SUM(total_minor),COUNT(id) FROM customer_order_data "
                "WHERE version>=1 AND currency_code='USD' GROUP BY buyer_reference ORDER BY buyer_reference")]
        native=next(case['value']['rows'] for case in report['cases'] if case['phase']=='grouped')
        require(grouped==native,'Independent SQLite grouping differs from native result')
        damaged=evidence/'corrupted-order.sqlite';shutil.copyfile(database,damaged)
        with sqlite3.connect(damaged) as connection:
            connection.execute("UPDATE order_item_data SET quantity=quantity+1 WHERE id=1")
        try:check(damaged,'seed',fixture)
        except RuntimeError as error:
            require(str(error)=='Item quantity','Require the precise independent negative diagnostic')
            report['negative_oracle']={'status':'PASS','diagnostic':str(error),'database_sha256':sha(damaged)}
        else:raise RuntimeError('Independent oracle accepted corrupted quantities')
        report['independent_snapshot']=before;report['independent_grouped_rows']=grouped
        report['database_sha256']=sha(database)
        require(all(sha(CASE/name)==digest for name,digest in report['source_sha256'].items()),'Source drift during execution')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve()
    evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Protect previous execution evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Published Python 0.7.0 / Linux / SQLite; original Order model with a fresh five-parent/seven-item graph fixture; bounded deep graph, SQLite per-parent TopN, application-loop versus native forward selection, relation COUNT/SUM, grouped rows and Facets; no server window-plan, retained-ID pagination, TFP, permissions or other-runtime qualification',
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
