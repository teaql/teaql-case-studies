#!/usr/bin/env python3
"""Independent read-only SQL oracle for the pinned public Java School fixture."""
import argparse
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys

CASE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def decimal_valid(value):
    if not isinstance(value, str) or not re.fullmatch(r'-?(0|[1-9][0-9]*)(\.[0-9]+)?', value):
        return False
    try:
        number = Decimal(value)
        canonical = format(number.normalize(), 'f')
        return number.is_finite() and canonical == value and len(number.as_tuple().digits) <= 19 and max(0, -number.as_tuple().exponent) <= 7
    except InvalidOperation:
        return False


def register_decimal(connection):
    # Retain the real Decimal CHECK while mutating negative copies or checking integrity.
    # This validates canonical precision/scale; it is never an unconditional-true stub.
    connection.create_function('teaql_decimal_valid', 1, decimal_valid, deterministic=True)
    connection.create_collation('TEAQL_DECIMAL', lambda left, right: (Decimal(left) > Decimal(right)) - (Decimal(left) < Decimal(right)))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sql_time(value):
    require(type(value) is str and re.fullmatch(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{1,3}', value),
            'Invalid JDBC millisecond text shape')
    fraction = value.rsplit('.', 1)[1]
    require(len(fraction) == 1 or not fraction.endswith('0'), 'Noncanonical JDBC fraction spelling')
    # strptime accepts the actual JDBC1-3 digit shape on Python3.10;
    # fromisoformat on that interpreter accepts only3/6 fractional digits.
    return datetime.strptime(value, '%Y-%m-%d %H:%M:%S.%f')


def check(database, phase):
    require(phase in ['initial', 'updated'], 'Explicit expected SQL phase required')
    require(database.is_file(), 'Expected retained database')
    before = digest(database)
    fixture = json.loads((CASE / 'school-java-fixture.json').read_text())
    schema = {
        'platform_data': [('id', 'BIGINT', 1), ('name', 'VARCHAR(100)', 1), ('base_url', 'VARCHAR(100)', 1),
            ('create_time', 'TIMESTAMP', 1), ('update_time', 'TIMESTAMP', 1), ('version', 'BIGINT', 1)],
        'school_type_data': [('platform', 'BIGINT', 1), ('id', 'BIGINT', 1), ('name', 'VARCHAR(100)', 1),
            ('code', 'VARCHAR(100)', 1), ('display_order', 'DECIMAL_TEXT(19,7)', 1), ('version', 'BIGINT', 1)],
        'school_data': [('id', 'BIGINT', 1), ('platform', 'BIGINT', 1), ('school_type', 'BIGINT', 1),
            ('name', 'VARCHAR(100)', 1), ('address', 'VARCHAR(100)', 1), ('established_date', 'DATE', 1),
            ('student_capacity', 'INTEGER', 1), ('active', 'BOOLEAN', 1), ('create_time', 'TIMESTAMP', 1),
            ('update_time', 'TIMESTAMP', 1), ('version', 'BIGINT', 1)],
        'teaql_id_space': [('type_name', 'varchar(100)', 1), ('current_level', 'bigint', 0)]}
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as connection:
        connection.execute('PRAGMA query_only=ON')
        register_decimal(connection)
        require(connection.execute('PRAGMA integrity_check').fetchone() == ('ok',), 'SQLite integrity/Decimal CHECK')
        tables = sorted(row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        require(tables == sorted(schema), 'Complete native table inventory')
        output = {}
        for table, expected in schema.items():
            columns = list(connection.execute('PRAGMA table_info("' + table + '")'))
            require([(row[1], row[2], row[3]) for row in columns] == expected, 'Schema and nullability: ' + table)
            require([row[1] for row in columns if row[5]] == ['type_name' if table == 'teaql_id_space' else 'id'], 'Primary key: ' + table)
            names = [row[1] for row in columns]
            values = list(connection.execute('SELECT * FROM "' + table + '" ORDER BY "' + names[[row[5] for row in columns].index(1)] + '"'))
            types = list(connection.execute('SELECT ' + ','.join('typeof("' + name + '")' for name in names) + ' FROM "' + table + '" ORDER BY "' + names[[row[5] for row in columns].index(1)] + '"'))
            output[table] = {'columns': names, 'rows': [dict(zip(names, row)) for row in values], 'storage_types': types}
            for row, storage in zip(values, types):
                for name, kind, value in zip(names, storage, row):
                    integer = name in ['id', 'platform', 'school_type', 'version', 'student_capacity', 'active', 'current_level']
                    require(kind == ('integer' if integer else 'text'), 'SQLite storage class: ' + table + '.' + name)
        platforms = output['platform_data']['rows']
        require(len(platforms) == 3, 'Bootstrap and two explicit platforms')
        for row, expected in zip(platforms, [fixture['platforms'][0], *fixture['platforms']]):
            require(row['id'] == platforms.index(row) + 1 and row['version'] == 1
                    and row['name'] == expected['name'] and row['base_url'] == expected['base_url'], 'Complete Platform business values')
            require(sql_time(row['create_time']) == sql_time(row['update_time']), 'Platform managed timestamps unchanged')
        constants = output['school_type_data']['rows']
        require(constants == [{'platform': 1, 'id': 1001, 'name': 'Primary', 'code': 'PRIMARY', 'display_order': '1', 'version': 1},
                              {'platform': 1, 'id': 1002, 'name': 'Secondary', 'code': 'SECONDARY', 'display_order': '2', 'version': 1}], 'Complete immutable SchoolType values and Decimal text')
        schools = output['school_data']['rows']
        require(len(schools) == 2, 'Exactly two School rows')
        for index, (row, expected) in enumerate(zip(schools, fixture['schools'])):
            require(row['id'] == index + 1 and row['platform'] == index + 2 and row['school_type'] == 1001, 'School identity and trusted Platform relation')
            for name in ['name', 'established_date', 'student_capacity']:
                require(row[name] == expected[name], 'School business field: ' + name)
            require(row['active'] == int(expected['active']) and date.fromisoformat(row['established_date']), 'School bool/date values')
            updated = phase == 'updated' and index == 0
            require(row['address'] == expected['updated_address' if updated else 'address'], 'School audited address')
            require(row['version'] == (2 if updated else 1), 'School original/updated optimistic version')
            created, changed = sql_time(row['create_time']), sql_time(row['update_time'])
            require(created.tzinfo is None and changed.tzinfo is None and changed >= created
                    and created.microsecond % 1000 == changed.microsecond % 1000 == 0, 'School local millisecond timestamp types')
            require((changed > created) if updated else changed == created, 'School managed timestamp progression')
        require(output['teaql_id_space']['rows'] == [{'type_name': 'Platform', 'current_level': 3},
            {'type_name': 'School', 'current_level': 2}, {'type_name': 'SchoolType', 'current_level': 1002}], 'Exact published fixture allocator state')
    require(digest(database) == before, 'Independent SQL oracle must not change database bytes')
    return {'status': 'PASS', 'phase': phase, 'database_sha256': before, 'tables': output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('--phase', choices=['initial', 'updated'], required=True)
    o = parser.parse_args()
    try:
        value = check(o.database, o.phase)
    except Exception as error:
        print('SCHOOL_JAVA_SQL ' + json.dumps({'status': 'FAIL', 'diagnostic': str(error)}))
        return 1
    print('SCHOOL_JAVA_SQL ' + json.dumps(value))
    return 0


if __name__ == '__main__':
    sys.exit(main())
