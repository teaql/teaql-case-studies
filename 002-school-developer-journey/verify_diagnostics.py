#!/usr/bin/env python3
"""Run published Python/SQLite diagnostics; retain original failures and clean consumers."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
from regeneration_consumer import consumer
from check_readiness_database import inspect, verify_values
from verify import CASE, require, sha

SOURCES = ['model-diagnostics.xml', 'diagnostics-fixture.json', 'diagnostics-framework-source.json',
    'school_diagnostics.py', 'sql_evidence.py', 'verify_diagnostics.py', 'school_app.py',
    'school-fixture.json', 'dependencies.txt', 'framework-rules-source.json', 'verify.py',
    'regeneration_consumer.py', 'check_readiness_database.py', 'check_admissions_database.py']


def verify(options, report, evidence):
    current = {}; report['profiles'] = [current]
    try:
        with consumer(options, 'diagnostics', 'model-diagnostics.xml', current, evidence, SOURCES) as (python, run):
            run('compile', [python, '-m', 'py_compile', CASE/'sql_evidence.py', CASE/'school_diagnostics.py'])
            database = evidence/'school.sqlite'; cold = evidence/'cold.sqlite'
            current.update(cases=[], independent_after={})
            private = json.loads((CASE/'diagnostics-fixture.json').read_text())
            fixture = {**json.loads((CASE/'school-fixture.json').read_text()), 'address': private['address']}
            baseline = None
            for phase in ['cold', 'create', 'graph', 'private', 'empty']:
                target = cold if phase == 'cold' else database
                output = run(phase, [python, '-O', CASE/'school_diagnostics.py', '--database', target, '--phase', phase])
                values = [json.loads(line.removeprefix('DIAGNOSTICS_RESULT ')) for line in output.splitlines()
                    if line.startswith('DIAGNOSTICS_RESULT ')]
                require(len(values) == 1 and values[0]['status'] == 'PASS', 'Exactly one actual diagnostics result')
                current['cases'].append(values[0])
                if phase == 'cold':
                    with sqlite3.connect(target.as_uri()+'?mode=ro', uri=True) as db:
                        require(db.execute('SELECT count(*) FROM sqlite_schema').fetchone()[0] == 0,
                            'Failed ordinary read must not bootstrap')
                else:
                    actual = verify_values(inspect(target), fixture, True)
                    if phase == 'create': baseline = actual
                    else: require(actual == baseline, 'Diagnostics read changed schema, allocator or domain values')
                    current['independent_after'][phase] = actual
            current['database_sha256'] = sha(database)
        current['status'] = 'PASS'
    finally:
        if '_scratch' in current: current['scratch_removed'] = not Path(current.pop('_scratch')).exists()
    report.update(status='PASS', native_business_processes=5, runtime_scope='Public Python0.7.0 / Linux / SQLite only; fresh private-field profile, not an existing schema migration or seven-runtime qualification',
        evidence_boundary='Synthetic canaries only; parameterized SQL and native typed trace data; no raw params/debug_sql in SafeSQLExecutionEvidence; masking is not database encryption')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True); parser.add_argument('--skill-dir', type=Path)
    options = parser.parse_args(); options.report = options.report.resolve(); evidence = options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists(): parser.error('Protect previous evidence')
    evidence.mkdir(parents=True); report = {'status': 'FAIL', 'observed_at': datetime.now(timezone.utc).isoformat()}
    try: verify(options, report, evidence)
    except Exception as error: report['status'] = 'FAIL'; report['error'] = str(error); print(error, file=sys.stderr)
    finally:
        report['scratch_removed'] = bool(report.get('profiles')) and all(p.get('scratch_removed') for p in report['profiles'])
        if not report['scratch_removed']: report['status'] = 'FAIL'
        options.report.write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps({'status': report['status'], 'scratch_removed': report['scratch_removed']}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__': raise SystemExit(main())
