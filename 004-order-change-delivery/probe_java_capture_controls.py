#!/usr/bin/env python3
"""Run the independent capture oracle against an original and retained damaged DBs."""
import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import traceback

CASE = Path(__file__).resolve().parent


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def require(value, message):
    if not value:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    o = parser.parse_args()
    e = o.report.with_suffix('.evidence')
    if o.report.exists() or e.exists():
        parser.error('Preserve prior evidence and damaged databases; choose a fresh report')
    e.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'scope': 'Independent capture-stage oracle controls only; no delivery qualification',
              'commands': [], 'controls': [], 'oracle_sha256': sha(CASE / 'verify_java_capture_database.py'),
              'runner_sha256': sha(Path(__file__))}
    try:
        capture = json.loads(o.capture.read_text())
        require(capture['status'] == 'PASS' and capture['runtime_origin'] == 'source'
                and capture['generator_origin'] == 'source' and capture['generated_library_unchanged'],
                'Exact source-candidate capture receipt required')
        source = o.capture.with_suffix('.evidence') / 'source.sqlite'
        before = sha(source)
        report.update(capture_receipt_sha256=sha(o.capture), source_database_sha256=before,
                      runtime_source_commit=capture['source_commit'], generator_source_commit=capture['generator_source_commit'])

        def run(name, database, expected):
            for label, flags in [('normal', []), ('optimized', ['-O'])]:
                args = [sys.executable, *flags, str(CASE / 'verify_java_capture_database.py'),
                        '--database', str(database), '--model-hash', capture['accepted_model_hash']]
                result = subprocess.run(args, capture_output=True, timeout=60, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
                for suffix, data in [('stdout', result.stdout), ('stderr', result.stderr)]:
                    p = e / (name + '-' + label + '.' + suffix)
                    with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
                        stream.write(data)
                report['commands'].append({'name': name, 'mode': label, 'argv': args,
                    'original_exit_code': result.returncode, 'expected_exit_code': expected,
                    'stdout_sha256': sha(e / (name + '-' + label + '.stdout')),
                    'stderr_sha256': sha(e / (name + '-' + label + '.stderr'))})
                require(result.returncode == expected, 'Independent oracle control returned wrong original exit code')
                if expected == 0:
                    require(json.loads(result.stdout)['status'] == 'PASS', 'Positive oracle result missing')
                else:
                    require(b'CASE004_CAPTURE_ORACLE_FAIL:' in result.stderr, 'Expected bounded oracle rejection missing')

        run('original', source, 0)

        def sql(statement):
            return lambda connection: connection.execute(statement)

        def payload(change):
            def mutate(connection):
                sequence, raw = connection.execute('SELECT source_sequence,payload_json FROM teaql_event_outbox ORDER BY source_sequence LIMIT 1').fetchone()
                data = json.loads(raw)
                change(data)
                encoded = json.dumps(data, separators=(',', ':'))
                # Repair the outer digest so semantic checks, not only checksums, must reject.
                connection.execute('UPDATE teaql_event_outbox SET payload_json=?,payload_sha256=? WHERE source_sequence=?',
                    (encoded, hashlib.sha256(encoded.encode()).hexdigest(), sequence))
            return mutate

        def fact(data, entity):
            return next(m for m in data['mutations'] if m['entity_type'] == entity)

        controls = [
            ('order-total', sql('UPDATE customer_order_data SET total_minor=total_minor+1 WHERE id=(SELECT min(id) FROM customer_order_data)')),
            ('line-quantity', sql('UPDATE order_item_data SET quantity=quantity+1 WHERE id=(SELECT min(id) FROM order_item_data)')),
            ('timestamp-storage', sql("UPDATE customer_order_data SET create_time='invalid-time' WHERE id=(SELECT min(id) FROM customer_order_data)")),
            ('null-versus-empty', sql("UPDATE customer_order_data SET order_note='' WHERE order_note IS NULL")),
            ('constant-progress', sql("UPDATE order_status_data SET progress='1' WHERE code='DRAFT'")),
            ('id-floor', sql("UPDATE teaql_id_space SET current_level=0 WHERE type_name='OrderItem'")),
            ('source-sequence', sql('UPDATE teaql_event_sequence SET current_sequence=4')),
            ('java-entity', payload(lambda d: fact(d, 'order_item').update(entity_type='OrderItem'))),
            ('java-reference', payload(lambda d: fact(d, 'order_item')['fields']['customer_order'].update(entity_type='CustomerOrder'))),
            ('wire-time', payload(lambda d: fact(d, 'customer_order')['fields'].update(create_time='0'))),
            ('wire-business-value', payload(lambda d: fact(d, 'customer_order')['fields'].update(order_number='DIFFERENT-SYNTHETIC-ORDER'))),
            ('wire-number-type', payload(lambda d: fact(d, 'order_item')['fields'].update(quantity=2))),
            ('missing-line-fact', payload(lambda d: d['mutations'].pop())),
            ('missing-modeled-field', payload(lambda d: fact(d, 'customer_order')['fields'].pop('update_time'))),
            ('wire-model', payload(lambda d: d.update(source_model_hash='sha256:' + '0' * 64))),
            ('wire-actor', payload(lambda d: d['audit'].update(actor_ref='different-synthetic-actor'))),
        ]
        for name, mutation in controls:
            damaged = e / (name + '.sqlite')
            reader = sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)
            writer = sqlite3.connect(damaged)
            def decimal_valid(text):
                # Real schema triggers stay enabled on these damaged copies.
                # Mirror the public one-argument plain-text validator solely so
                # Python can write a valid, deliberately wrong constant value.
                if type(text) is not str or 'e' in text.lower():
                    return 0
                try:
                    value = Decimal(text)
                    if not value.is_finite():
                        return 0
                    return int(format(abs(value) if value.is_zero() else value, 'f') == text)
                except InvalidOperation:
                    return 0
            writer.create_function('teaql_decimal_valid', 1, decimal_valid, deterministic=True)
            try:
                reader.backup(writer)
                mutation(writer)
                writer.commit()
            finally:
                writer.close()
                reader.close()
            damaged.chmod(0o600)
            damaged_before = sha(damaged)
            run(name, damaged, 1)
            require(sha(damaged) == damaged_before, 'Oracle changed damaged input bytes')
            report['controls'].append({'name': name, 'database_sha256': damaged_before,
                                       'normal_rejected': True, 'optimized_rejected': True, 'database_retained': True})
        require(sha(source) == before, 'Controls changed original source database')
        report.update(status='PASS', positive_processes=2, damaged_databases=len(controls),
                      rejected_processes=2 * len(controls), source_bytes_unchanged=True,
                      all_damaged_databases_retained=True)
    except Exception as failure:
        report['error'] = str(failure) if type(failure) is RuntimeError else type(failure).__name__
        with os.fdopen(os.open(e / 'failure.traceback', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
            stream.write(traceback.format_exc())
    finally:
        with os.fdopen(os.open(o.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
            stream.write(json.dumps(report, indent=2) + '\n')
        print(json.dumps({k: report.get(k) for k in ['status', 'positive_processes', 'damaged_databases', 'rejected_processes', 'error']}))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
