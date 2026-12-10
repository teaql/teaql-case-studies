#!/usr/bin/env python3
"""Keep original and damaged native databases while proving SQL-oracle rejection."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from check_java_school_database import register_decimal
from java_source_support import require, run, sha, write_json, clean_env

CASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    o = parser.parse_args()
    o.native, o.report = o.native.resolve(), o.report.resolve()
    evidence = o.report.with_suffix('.evidence')
    if o.report.exists() or evidence.exists():
        parser.error('Preserve original controls; choose a fresh report')
    evidence.mkdir(parents=True, mode=0o700)
    report = {'status': 'FAIL', 'commands': [], 'negative_controls': []}
    try:
        native = json.loads(o.native.read_text())
        require(native['status'] == 'PASS_NATIVE_AND_SQL', 'Full actual native/SQL development run required')
        database = o.native.with_suffix('.evidence') / 'school.sqlite'
        original = sha(database)
        require(original == native['database_sha256'], 'Original native database changed')
        for suffix, flags in [('normal', []), ('optimized', ['-O'])]:
            run(report, evidence, 'positive-' + suffix, [sys.executable, *flags,
                CASE / 'check_java_school_database.py', database, '--phase', 'updated'], CASE, clean_env())
        controls = [
            ('capacity', 'UPDATE school_data SET student_capacity=801 WHERE id=1', 'School business field: student_capacity'),
            ('cross-platform', 'UPDATE school_data SET platform=2 WHERE id=2', 'School identity and trusted Platform relation'),
            ('address', "UPDATE school_data SET address='Wrong address' WHERE id=1", 'School audited address'),
            ('version', 'UPDATE school_data SET version=3 WHERE id=1', 'School original/updated optimistic version'),
            ('constant', "UPDATE school_type_data SET display_order='99' WHERE id=1001", 'Complete immutable SchoolType'),
            ('allocator', "UPDATE teaql_id_space SET current_level=3 WHERE type_name='School'", 'Exact published fixture allocator state'),
            ('schema', 'ALTER TABLE school_data RENAME COLUMN active TO hidden_active', 'Schema and nullability: school_data'),
            ('time-spelling', "UPDATE school_data SET update_time='2026-12-10 00:00:00.090' WHERE id=1", 'Noncanonical JDBC fraction spelling'),
            ('time-precision', "UPDATE school_data SET update_time='2026-12-10 00:00:00.1234' WHERE id=1", 'Invalid JDBC millisecond text shape')]
        # Expected nonzero subprocesses are intentional controls, preserving their original exit codes.
        import subprocess
        for name, sql, diagnostic in controls:
            damaged = evidence / ('damaged-' + name + '.sqlite')
            with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as source:
                with closing(sqlite3.connect(damaged)) as target:
                    source.backup(target)
                    register_decimal(target)
                    target.execute(sql)
                    target.commit()
            damaged.chmod(0o600)
            results = []
            for suffix, flags in [('normal', []), ('optimized', ['-O'])]:
                label = name + '-' + suffix
                args = [sys.executable, *flags, str(CASE / 'check_java_school_database.py'), str(damaged), '--phase', 'updated']
                child = subprocess.run(args, capture_output=True, text=True, timeout=30, env=clean_env())
                for extension, content in [('stdout', child.stdout), ('stderr', child.stderr)]:
                    path = evidence / (label + '.' + extension)
                    path.write_text(content)
                    path.chmod(0o600)
                require(child.returncode == 1, 'Damaged fixture must retain exit1: ' + label)
                value = json.loads(next(line.removeprefix('SCHOOL_JAVA_SQL ') for line in child.stdout.splitlines()
                    if line.startswith('SCHOOL_JAVA_SQL ')))
                require(value['status'] == 'FAIL' and diagnostic in value['diagnostic'], 'Precise semantic rejection required: ' + label)
                results.append({'mode': suffix, 'original_exit_code': child.returncode,
                                'diagnostic': value['diagnostic'], 'stdout_sha256': sha(evidence / (label + '.stdout'))})
            report['negative_controls'].append({'name': name, 'database': damaged.name,
                'database_sha256': sha(damaged), 'rejections': results})
        require(sha(database) == original, 'Corruption controls changed original native database')
        report.update(status='PASS', native_receipt_sha256=sha(o.native), original_database_sha256=original,
            independent_positive_processes=2, damaged_databases=9, rejected_processes=18,
            scope='Independent ordinary/optimized SQL positives and nine retained damaged copies. No new business/native/TFP/authorization execution.')
    except Exception as error:
        report['error'] = str(error)
    finally:
        write_json(o.report, report)
        print(json.dumps({key: report.get(key) for key in ['status', 'error', 'damaged_databases', 'rejected_processes']}), flush=True)
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
