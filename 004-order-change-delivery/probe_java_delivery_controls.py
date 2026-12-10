#!/usr/bin/env python3
"""Retained damaged-database controls for the independent final delivery oracle."""
from decimal import Decimal, InvalidOperation
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import traceback

CASE = Path(__file__).resolve().parent


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decimal_valid(text):
    if type(text) is not str or 'e' in text.lower():
        return 0
    try:
        value = Decimal(text)
        return int(value.is_finite() and format(abs(value) if value.is_zero() else value, 'f') == text)
    except InvalidOperation:
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--delivery', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    o = parser.parse_args()
    e = o.report.with_suffix('.evidence')
    if o.report.exists() or e.exists():
        parser.error('Preserve previous controls and databases; choose a fresh report')
    e.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'scope': 'Independent SQL controls for local source-candidate delivery only',
              'commands': [], 'controls': [], 'oracle_sha256': sha(CASE / 'verify_java_delivery_database.py'),
              'runner_sha256': sha(Path(__file__)), 'native_receipt_sha256': sha(o.delivery)}
    try:
        receipt = json.loads(o.delivery.read_text())
        require(receipt['status'] == 'PASS' and receipt['current_host_matches_all_model_operations']
                and receipt['generated_library_unchanged'], 'Actual native source-candidate PASS required')
        require(shutil.disk_usage(e).free > 1024 ** 3, 'Need1GiB before retained corruption controls')
        original = {lane: o.delivery.with_suffix('.evidence') / (lane + '.sqlite')
                    for lane in ['source', 'primary', 'recovery']}
        original_hashes = {lane: sha(path) for lane, path in original.items()}

        def run(name, databases, expected):
            for mode, flags in [('normal', []), ('optimized', ['-O'])]:
                args = [sys.executable, *flags, str(CASE / 'verify_java_delivery_database.py'),
                        '--native-receipt', str(o.delivery), '--model-hash', receipt['accepted_model_hash']]
                for lane, path in databases.items():
                    args += ['--' + lane, str(path)]
                result = subprocess.run(args, capture_output=True, timeout=60,
                                        env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
                for suffix, data in [('stdout', result.stdout), ('stderr', result.stderr)]:
                    file = e / (name + '-' + mode + '.' + suffix)
                    with os.fdopen(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
                        stream.write(data)
                report['commands'].append({'name': name, 'mode': mode, 'argv': args,
                    'original_exit_code': result.returncode, 'expected_exit_code': expected,
                    'stdout_sha256': sha(e / (name + '-' + mode + '.stdout')),
                    'stderr_sha256': sha(e / (name + '-' + mode + '.stderr'))})
                require(result.returncode == expected, 'Actual oracle returned an unexpected exit code')
                require(json.loads(result.stdout)['status'] == 'PASS' if expected == 0
                        else b'CASE004_DELIVERY_ORACLE_FAIL:' in result.stderr, 'Expected actual oracle result missing')

        run('original', original, 0)

        def sql(statement):
            return lambda connection: connection.execute(statement)

        def wire(table, change, where='source_sequence=1'):
            def mutation(connection):
                rowid, raw = connection.execute('SELECT rowid,payload_json FROM ' + table + ' WHERE ' + where).fetchone()
                value = json.loads(raw)
                change(value)
                encoded = json.dumps(value, separators=(',', ':'))
                connection.execute('UPDATE ' + table + ' SET payload_json=?,payload_sha256=? WHERE rowid=?',
                                   (encoded, hashlib.sha256(encoded.encode()).hexdigest(), rowid))
            return mutation

        def order_fact(value):
            return next(row for row in value['mutations'] if row['entity_type'] == 'customer_order')

        controls = [
            ('all-wrong-amount', list(original), sql('UPDATE customer_order_data SET total_minor=total_minor+1 WHERE id=(SELECT min(id) FROM customer_order_data)')),
            ('all-wrong-constant', list(original), sql("UPDATE order_status_data SET progress='1' WHERE code='DRAFT'")),
            ('all-noncanonical-time', list(original), sql("UPDATE customer_order_data SET create_time=substr(create_time,1,19)||'.000' WHERE id=(SELECT min(id) FROM customer_order_data)")),
            ('target-note', ['primary'], sql("UPDATE customer_order_data SET order_note='UNCOMMITTED-SYNTHETIC-NOTE' WHERE id=(SELECT min(id) FROM customer_order_data)")),
            ('target-quantity', ['recovery'], sql('UPDATE order_item_data SET quantity=quantity+1 WHERE id=(SELECT min(id) FROM order_item_data)')),
            ('source-id-floor', ['source'], sql("UPDATE teaql_id_space SET current_level=0 WHERE type_name='OrderItem'")),
            ('source-high-watermark', ['source'], sql('UPDATE teaql_event_sequence SET current_sequence=3')),
            ('source-ack-cursor', ['source'], sql('UPDATE teaql_event_delivery_cursor SET acked_sequence=3')),
            ('recovery-rewind', ['recovery'], sql('UPDATE teaql_event_checkpoint SET source_sequence=3')),
            ('missing-inbox', ['primary'], sql('DELETE FROM teaql_event_inbox WHERE source_sequence=1')),
            ('changed-retained-event', ['recovery'], sql("UPDATE teaql_event_applied_payload SET payload_json='{}'")),
            ('wire-java-entity', ['source'], wire('teaql_event_outbox', lambda d: order_fact(d).update(entity_type='CustomerOrder'))),
            ('wire-original-note', ['source'], wire('teaql_event_outbox', lambda d: order_fact(d)['fields'].update(order_note='WRONG-INITIAL-NOTE'))),
            ('wire-original-time', ['source'], wire('teaql_event_outbox', lambda d: order_fact(d)['fields'].update(create_time='0'))),
            ('wire-model', ['source'], wire('teaql_event_outbox', lambda d: d.update(source_model_hash='sha256:' + '0' * 64))),
            ('snapshot-semantic', ['source'], wire('teaql_event_snapshot_publication',
                lambda d: next(r for r in d['rows'] if r['entity_type'] == 'customer_order')['fields'].update(order_note='WRONG-FROZEN-NOTE'),
                "target_id='case004-recovery-target'")),
            ('rejection-audit', ['primary'], sql("UPDATE teaql_event_rejection SET reason_code='UNAUTHORIZED_TARGET'")),
            ('retry-count', ['source'], sql("UPDATE teaql_event_delivery_journal SET attempts=attempts-1 WHERE kind='event' AND source_sequence=1")),
            ('failure-count', ['source'], sql('UPDATE teaql_event_delivery_journal SET failures=0')),
        ]
        copies = 0
        for name, lanes, mutation in controls:
            databases = dict(original)
            retained = {}
            for lane in lanes:
                path = e / (name + '-' + lane + '.sqlite')
                reader = sqlite3.connect(original[lane].resolve().as_uri() + '?mode=ro', uri=True)
                writer = sqlite3.connect(path)
                writer.create_function('teaql_decimal_valid', 1, decimal_valid, deterministic=True)
                try:
                    reader.backup(writer)
                    mutation(writer)
                    writer.commit()
                finally:
                    reader.close()
                    writer.close()
                path.chmod(0o600)
                databases[lane] = path
                retained[lane] = sha(path)
                copies += 1
            run(name, databases, 1)
            require(all(sha(databases[lane]) == digest for lane, digest in retained.items()), 'Oracle changed damaged DB bytes')
            report['controls'].append({'name': name, 'damaged_databases_sha256': retained,
                                      'normal_rejected': True, 'optimized_rejected': True, 'databases_retained': True})
        require(original_hashes == {lane: sha(path) for lane, path in original.items()}, 'Controls changed original native DBs')
        report.update(status='PASS', positive_processes=2, control_scenarios=len(controls), damaged_databases=copies,
                      rejected_processes=len(controls) * 2, original_databases_unchanged=True,
                      mutation_setup='Exact public plain-decimal validator only on owned damaged-copy writers; schema triggers and assertions remain enabled')
    except Exception as failure:
        report['error'] = str(failure) if type(failure) is RuntimeError else type(failure).__name__
        with os.fdopen(os.open(e / 'failure.traceback', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
            stream.write(traceback.format_exc())
    finally:
        with os.fdopen(os.open(o.report, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
            stream.write(json.dumps(report, indent=2) + '\n')
        print(json.dumps({k: report.get(k) for k in ['status', 'control_scenarios', 'damaged_databases', 'rejected_processes', 'error']}))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
