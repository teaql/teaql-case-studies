"""Run the development probe in an owned published-package consumer."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from admissions_consumer import admissions_consumer
from verify import CASE


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--skill-dir',type=Path);args=p.parse_args();args.report=args.report.resolve();evidence=args.report.with_suffix('.evidence')
    if args.report.exists() or evidence.exists():p.error('Protect earlier probe diagnostics')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),
        'scope':'Development probe only, not complete cross-field feature qualification','commands':[]}
    try:
        with admissions_consumer(args,report,evidence,['school_app.py','school-fixture.json','dependencies.txt',
            'verify.py','admissions_consumer.py','probe_admissions_protocol.py','probe_admissions_profile.py']) as (python,run):
            result=run('probe',[python,'-O',CASE/'probe_admissions_protocol.py','--database',evidence/'probe.sqlite'])
            records=[json.loads(line.removeprefix('ADMISSIONS_PROBE_RESULT ')) for line in result.splitlines() if line.startswith('ADMISSIONS_PROBE_RESULT ')]
            if len(records)!=1:raise RuntimeError('Require one complete development result')
            report['probe']=records[0];report['status']='PASS'
    except Exception as error:report['error']=str(error);print(error,file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        args.report.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'status':report['status'],'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
