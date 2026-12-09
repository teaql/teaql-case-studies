#!/usr/bin/env python3
"""Retain actual readiness observations before authoring a working tutorial."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from async_consumer import public_consumer
from verify import CASE, require, sha

SOURCES = ['model.xml', 'school_app.py', 'school-fixture.json', 'dependencies.txt',
           'verify.py', 'async_consumer.py', 'probe_school_readiness.py', 'probe_readiness_profile.py']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True); parser.add_argument('--skill-dir', type=Path)
    options = parser.parse_args(); options.report = options.report.resolve(); evidence = options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists(): parser.error('Protect earlier readiness diagnostics')
    evidence.mkdir(parents=True)
    report = {'status': 'FAIL', 'observed_at': datetime.now(timezone.utc).isoformat(), 'commands': [],
              'scope': 'Development observations using the original School1.0.0 model and published Python0.7.0/SQLite; not a working tutorial receipt'}
    try:
        with public_consumer(options, report, evidence, SOURCES) as (python, run):
            run('compile', [python, '-m', 'py_compile', CASE/'probe_school_readiness.py'])
            output = run('observe-readiness', [python, '-O', CASE/'probe_school_readiness.py', '--database', evidence/'readiness.sqlite'])
            values = [json.loads(line.removeprefix('READINESS_PROBE_RESULT ')) for line in output.splitlines() if line.startswith('READINESS_PROBE_RESULT ')]
            require(len(values) == 1, 'Require actual native readiness observations'); report['observations'] = values[0]
            require(all(sha(CASE/n) == v for n, v in report['source_sha256'].items()), 'Sources changed during probe')
        report['status'] = 'PASS'
    except Exception as error:
        report['error'] = str(error); print(error, file=sys.stderr)
    finally:
        if '_scratch' in report: report['scratch_removed'] = not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'): report['status'] = 'FAIL'
        options.report.write_text(json.dumps(report, indent=2)+'\n'); print(json.dumps({'status': report['status'], 'scratch_removed': report.get('scratch_removed')}))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__': raise SystemExit(main())
