#!/usr/bin/env python3
"""Fresh published-package readiness consumer with eight actual process phases."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import sys
from async_consumer import public_consumer
from check_readiness_database import inspect, verify_values
from verify import CASE, require, sha

SOURCES = ['model.xml', 'school_app.py', 'school-fixture.json', 'dependencies.txt',
    'verify.py', 'async_consumer.py', 'school_readiness.py', 'check_readiness_database.py',
    'check_admissions_database.py', 'verify_readiness.py', 'probe_bad_health.py']
PHASES = ['cold-read', 'bootstrap', 'warm-read', 'repeat-bootstrap',
          'create-business', 'restart', 'restart-bootstrap', 'startup-error']


def verify(options, report, evidence):
    fixture = json.loads((CASE/'school-fixture.json').read_text())
    with public_consumer(options, report, evidence, SOURCES) as (python, run):
        run('compile', [python, '-m', 'py_compile', CASE/'school_readiness.py', CASE/'check_readiness_database.py'])
        database = evidence/'readiness.sqlite'; report['cases'] = []; report['independent_after'] = {}
        before = None; seed = None; created = None
        for phase in PHASES:
            selected = evidence if phase == 'startup-error' else database
            output = run(phase, [python, '-O', CASE/'school_readiness.py', '--database', selected, '--phase', phase])
            values = [json.loads(line.removeprefix('SCHOOL_READINESS_RESULT ')) for line in output.splitlines() if line.startswith('SCHOOL_READINESS_RESULT ')]
            require(len(values) == 1 and values[0]['status'] == 'PASS' and values[0]['cleanupAwaited'], 'Actual readiness result and real awaited cleanup')
            value = values[0]; report['cases'].append(value)
            if phase == 'cold-read':
                with sqlite3.connect(database.as_uri()+'?mode=ro', uri=True) as connection:
                    require(connection.execute('SELECT COUNT(*) FROM sqlite_schema').fetchone()[0] == 0
                        and connection.execute('PRAGMA schema_version').fetchone()[0] == 0, 'Cold query must leave schema empty')
                report['cold_schema'] = {'objects': 0, 'version': 0, 'audits': 0}
                continue
            has_school = phase in {'create-business', 'restart', 'restart-bootstrap', 'startup-error'}
            actual = verify_values(inspect(database), fixture, has_school)
            report['independent_after'][phase] = actual
            if phase == 'bootstrap': seed = actual
            elif phase in {'warm-read', 'repeat-bootstrap'}:
                require(actual == seed, 'Repeated readiness/read changed schema, allocator or any domain value')
            elif phase == 'create-business':
                created = actual
                require(actual['schema'] == seed['schema'], 'Business create changed schema')
                for table in ['platform_data', 'school_type_data']:
                    require(actual['domain'][table] == seed['domain'][table], 'Business create changed an existing seed value')
                require(actual['allocator']['teaql_id_space'] == sorted(seed['allocator']['teaql_id_space']+[['School', 1]])
                    and actual['allocator']['teaql_business_id_space'] == seed['allocator']['teaql_business_id_space'],
                    'Business create may add only the actual School allocator floor')
            else:
                require(actual == created, 'Restart or failed startup changed the complete prepared database')
            before = actual
        require(len(report['cases']) == 8 and all(c['passiveAssemblyConnections'] == 0 for c in report['cases']), 'Passive assembly for every process')
        for c in report['cases']:
            if c['phase'] in {'warm-read', 'restart'}:
                require(c['connectionsOpened'] >= 1 and c['kinds']['selects'] >= 1
                    and c['kinds']['ddl'] == c['kinds']['mutations'] == c['committedAudits'] == 0,
                    'Real driver trace must observe ordinary reads without DDL/mutations/audits')
        output = run('bad-health-control', [python, '-O', CASE/'probe_bad_health.py', '--database', database])
        control = [json.loads(line.removeprefix('BAD_HEALTH_CONTROL_RESULT ')) for line in output.splitlines()
            if line.startswith('BAD_HEALTH_CONTROL_RESULT ')]
        require(len(control) == 1 and control[0]['status'] == 'PASS' and inspect(database) == created,
            'Real implicit-readiness control must reject without changing the prepared database')
        report['bad_health_control'] = control[0]
        run('oracle-optimized', [sys.executable, '-O', CASE/'check_readiness_database.py', database, '--has-school'])
        report['negative_oracles'] = []
        for label, statement, expected in [
            ('constant', "UPDATE school_type_data SET display_order='9' WHERE id=1002", 'Readiness constant values'),
            ('school', "UPDATE school_data SET student_capacity=7 WHERE id=1", 'Readiness business field: student_capacity')]:
            damaged = evidence/('corrupted-'+label+'.sqlite')
            with sqlite3.connect(database.as_uri()+'?mode=ro', uri=True) as source, sqlite3.connect(damaged) as target:
                source.backup(target)
            with sqlite3.connect(damaged) as target:
                target.create_collation('TEAQL_DECIMAL', lambda a,b: (a>b)-(a<b))
                target.create_function('teaql_decimal_valid', 1, lambda value: int(Decimal(str(value)).is_finite()), deterministic=True)
                target.execute(statement)
            try: verify_values(inspect(damaged), fixture, True)
            except RuntimeError as error:
                require(str(error) == expected, 'Precise damaged-copy rejection')
                report['negative_oracles'].append({'status': 'PASS', 'diagnostic': str(error), 'database_sha256': sha(damaged)})
            else: raise RuntimeError('Oracle accepted damaged readiness data')
        require(all(sha(CASE/n) == v for n,v in report['source_sha256'].items()), 'Readiness source changed during execution')
        report.update(native_processes=9, database_sha256={f.name: sha(f) for f in evidence.glob('*.sqlite')},
            trace_scope='Real sqlite3.connect delegation plus set_trace_callback; strings replaced with placeholders, synthetic inputs only. Failed preparation is not a successful trace statement. No SDK/runtime source modifications.',
            policy_boundary='Original School1.0.0 / published Python0.7.0 / Linux / SQLite only; no HTTP host, schema migration, changed constants, production policy or other-provider/runtime qualification')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True); parser.add_argument('--skill-dir', type=Path)
    options = parser.parse_args(); options.report = options.report.resolve(); evidence = options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists(): parser.error('Protect earlier readiness evidence')
    evidence.mkdir(parents=True); report = {'status': 'FAIL', 'observed_at': datetime.now(timezone.utc).isoformat(), 'commands': [],
        'scope': 'Eight real School Python0.7.0 SQLite processes: passive install, failed cold read, explicit bootstrap twice, ordinary warm query, new-process bootstrap, audited business create, restart, and actual invalid-path startup failure. Full independent schema/allocator/domain snapshots and unchanged generated SDK.'}
    try: verify(options, report, evidence); report['status'] = 'PASS'
    except Exception as error: report['error'] = str(error); print(error, file=sys.stderr)
    finally:
        if '_scratch' in report: report['scratch_removed'] = not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'): report['status'] = 'FAIL'
        options.report.write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps({'status': report['status'], 'scratch_removed': report.get('scratch_removed')}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__': raise SystemExit(main())
