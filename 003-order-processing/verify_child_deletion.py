#!/usr/bin/env python3
"""Verify that native list removal is not saved child-deletion intent."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
from native_consumer import published_consumer
from verify import CASE,SOURCES,sha
from verify_deletion import snapshot
from check_database import require,check


def verify(options,report,evidence):
    sources=[*SOURCES,'verify_deletion.py','native_consumer.py','order_child_deletion.py','verify_child_deletion.py']
    with published_consumer(options,report,evidence,sources) as (python,run):
        run('compile',[python,'-m','py_compile',CASE/'order_child_deletion.py']);db=evidence/'order.sqlite'
        for phase in ['bootstrap','seed']:run(phase,[python,CASE/'order_app.py','--database',db,'--phase',phase])
        check(db,'seed',json.loads((CASE/'fixture.json').read_text()));before=snapshot(db);report['cases']=[]
        for phase in ['remove-only','mark-only','save-child','restart']:
            output=run(phase,[python,'-O',CASE/'order_child_deletion.py','--database',db,'--phase',phase])
            values=[json.loads(v.removeprefix('ORDER_CHILD_DELETE_RESULT ')) for v in output.splitlines() if v.startswith('ORDER_CHILD_DELETE_RESULT ')]
            require(len(values)==1 and values[0]['status']=='PASS','Require complete native child result');report['cases'].append(values[0]);after=snapshot(db)
            if phase in ['remove-only','mark-only']:require(after==before,'Unsaved/list-only action changed stored values')
            else:
                target=report['cases'][0]['value']['removedFromMemory']['id']
                for table,data in before.items():
                    current=after[table];require(data['columns']==current['columns'] and len(data['rows'])==len(current['rows']),'Retain all physical rows/schema')
                    for old,new in zip(data['rows'],current['rows']):
                        if table=='order_item_data' and old[data['columns'].index('id')]==target:
                            for column,left,right in zip(data['columns'],old,new):
                                if column=='version':require(left>0 and right<0,'Only the marked child must receive a negative version')
                                else:require(left==right,'Deleted child payload/relation changed: '+column)
                        else:require(old==new,'Unrelated row/parent changed: '+table)
        report['independent_before']=before;report['independent_after']=after;report['database_sha256']=sha(db)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--skill-dir',type=Path);options=p.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Choose fresh report/evidence paths')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),'scope':'Fresh public Python 0.7.0 / Linux / SQLite; list removal vs explicit child-deletion graph intent; no recovery qualification','commands':[]}
    try:verify(options,report,evidence);report['status']='PASS'
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
