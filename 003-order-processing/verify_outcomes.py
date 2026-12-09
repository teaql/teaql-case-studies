#!/usr/bin/env python3
"""Verify actual rollback/retry, unknown-outcome fences and committed delivery failure."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
from outcome_consumer import outcome_consumer
from verify import CASE, SOURCES, sha, clone
from check_database import check as check_seed, require
from check_retained_database import snapshot
from check_outcome_database import check

PROFILE_SOURCES = [*SOURCES, 'outcome_consumer.py', 'order_outcomes.py', 'outcome_adapter.py',
    'outcome-fixture.json', 'check_retained_database.py', 'check_outcome_database.py', 'verify_outcomes.py',
    'transaction_setup.py', 'transaction-assist-customer-order.md', 'transaction-assist-source.json',
    'outcome-framework-authority.json', 'missing-assist-outcomes-2026-12-10.json']


def verify(options, report, evidence):
    authority = json.loads((CASE/'transaction-assist-source.json').read_text())
    require(authority['status'] == 'source-rendered-candidate-not-deployed'
        and authority['rendered_customer_order_sha256'] == sha(CASE/'transaction-assist-customer-order.md'),
        'Protect source-rendered versus deployed Assist identity')
    report['assist_authority'] = authority
    fixture = json.loads((CASE/'outcome-fixture.json').read_text())
    with outcome_consumer(options, report, evidence, PROFILE_SOURCES) as (python, run):
        run('compile', [python, '-m', 'py_compile', CASE/'order_outcomes.py', CASE/'outcome_adapter.py', CASE/'transaction_setup.py'])
        seed = evidence/'seed.sqlite'
        run('seed', [python, '-O', CASE/'order_app.py', '--database', seed, '--phase', 'seed'])
        check_seed(seed, 'seed', json.loads((CASE/'fixture.json').read_text()))
        baseline = snapshot(seed); baseline_file = evidence/'baseline.json'
        baseline_file.write_text(json.dumps(baseline, indent=2)+'\n')
        report['independent_before'] = baseline
        report['cases'] = []; report['independent_after'] = {}; failures = []
        for phase in ['confirmed', 'unknown-before', 'unknown-after', 'delivery']:
            database = evidence/(phase+'.sqlite'); clone(seed, database)
            try:
                for action in [phase, 'restart-'+phase]:
                    output = run(action, [python, '-O', CASE/'order_outcomes.py', '--database', database, '--phase', action])
                    values = [json.loads(line.removeprefix('ORDER_OUTCOME_RESULT ')) for line in output.splitlines()
                        if line.startswith('ORDER_OUTCOME_RESULT ')]
                    require(len(values) == 1 and values[0]['status'] == 'PASS', 'Require complete native outcome result')
                    report['cases'].append(values[0])
                    report['independent_after'][action] = check(database, baseline, fixture, phase)
            except RuntimeError as error:
                failures.append(phase); report['cases'].append({'status': 'FAIL', 'phase': phase, 'diagnostic': str(error)})
        require(not failures, 'Outcome tasks failed (original diagnostics retained): '+', '.join(failures))
        for phase in ['confirmed', 'unknown-before', 'unknown-after', 'delivery']:
            run('oracle-optimized-'+phase, [sys.executable, '-O', CASE/'check_outcome_database.py',
                evidence/(phase+'.sqlite'), '--baseline', baseline_file, '--fixture', CASE/'outcome-fixture.json', '--phase', phase])
        report['negative_oracles'] = []
        for label, statement, expected in [
            ('wrong-version', 'UPDATE customer_order_data SET version=version+1 WHERE id=1', 'Outcome version mismatch'),
            ('changed-item', 'UPDATE order_item_data SET quantity=quantity+1 WHERE id=1', 'Unrelated domain table changed: order_item_data')]:
            damaged = evidence/('corrupted-'+label+'.sqlite'); clone(evidence/'delivery.sqlite', damaged)
            with sqlite3.connect(damaged) as connection: connection.execute(statement)
            try: check(damaged, baseline, fixture, 'delivery')
            except RuntimeError as error:
                require(str(error) == expected, 'Precise negative outcome diagnostic')
                report['negative_oracles'].append({'status': 'PASS', 'diagnostic': str(error), 'database_sha256': sha(damaged)})
            else: raise RuntimeError('Independent oracle accepted corrupted outcome '+label)
        report['native_processes'] = 9
        report['database_sha256'] = {p.name: sha(p) for p in evidence.glob('*.sqlite')}
        require(all(sha(CASE/name) == digest for name, digest in report['source_sha256'].items()), 'Source drift during outcome run')
        report['policy_warning'] = 'Generated-default mutation policy retained; no production authorization approval'


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--report', type=Path, required=True)
    p.add_argument('--skill-dir', type=Path); options = p.parse_args(); options.report = options.report.resolve()
    evidence = options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists(): p.error('Protect previous execution evidence')
    evidence.mkdir(parents=True)
    report = {'status': 'FAIL', 'observed_at': datetime.now(timezone.utc).isoformat(), 'commands': [],
        'scope': 'Published Python0.7.0 / Python3.10 / Linux / file SQLite original Order model. Actual explicit transactions: rollback and retained intent/retry, injected before/after delegate commit acknowledgement loss with native unknown fences, post-commit App Audit failure and separate volatile delivery retry. Source-rendered Assist candidate undeployed. No natural SQLite network fault, durable Outbox, production policy or other-runtime/provider qualification.'}
    try: verify(options, report, evidence); report['status'] = 'PASS'
    except Exception as error: report['error'] = str(error); print(error, file=sys.stderr)
    finally:
        if '_scratch' in report: report['scratch_removed'] = not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'): report['status'] = 'FAIL'
        options.report.write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps({'status': report['status'], 'report': str(options.report), 'scratch_removed': report.get('scratch_removed')}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__': raise SystemExit(main())
