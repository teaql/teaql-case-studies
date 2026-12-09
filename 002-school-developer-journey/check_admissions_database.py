"""Independent complete SQLite oracle for the additive admissions model."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def snapshot(database):
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro', uri=True) as connection:
        require(connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'SQLite integrity')
        require(not connection.execute('PRAGMA foreign_key_check').fetchall(), 'SQLite foreign keys')
        return {table: {'columns': [row[1] for row in connection.execute('PRAGMA table_info('+table+')')],
            'rows': [list(row) for row in connection.execute('SELECT * FROM '+table+' ORDER BY id')]}
            for table in ['platform_data', 'school_type_data', 'school_data']}


def dict_rows(data):
    return [dict(zip(data['columns'], row)) for row in data['rows']]


def check_created(database, fixture):
    actual = snapshot(database); roots = dict_rows(actual['platform_data'])
    require(len(roots) == 1 and roots[0]['id'] == 1 and roots[0]['version'] == 1
        and roots[0]['name'] == 'Campus Learning Platform'
        and roots[0]['base_url'] == 'https://campus.example.com', 'Root identity/business values')
    types = dict_rows(actual['school_type_data'])
    require(len(types) == 2, 'Exactly two modeled School Types')
    for row, (identity, name, code, display) in zip(types,
        [(1001, 'Primary', 'PRIMARY', 1), (1002, 'Secondary', 'SECONDARY', 2)]):
        require((row['id'], row['name'], row['code'], row['platform'], row['version'])
            == (identity, name, code, 1, 1), 'Constant values/relationships')
        require(Decimal(str(row['display_order'])) == display, 'Constant numeric order')
    schools = dict_rows(actual['school_data'])
    require(len(schools) == 1, 'Exactly one new School')
    row = schools[0]
    require((row['id'], row['version'], row['platform'], row['school_type']) == (1, 1, 1, 1001), 'School identity/version/relations')
    for field in ['name', 'address', 'established_date', 'student_capacity']:
        require(row[field] == fixture[field], 'Created School '+field)
    require(row['active'] == 1 and row['reviewed_by_reference'] == 'registry-admin-7', 'Actual trusted create attribution')
    for row in roots+schools:
        for field in ['create_time', 'update_time']:
            require(type(row[field]) is int and row[field] > 0, 'Unix millisecond timestamp')
            datetime.fromtimestamp(row[field]/1000, timezone.utc)
        require(row['update_time'] >= row['create_time'], 'Timestamp ordering')
    return actual


def check(database, baseline, phase):
    actual = snapshot(database)
    for table in baseline:
        require(actual[table]['columns'] == baseline[table]['columns'], 'Admissions schema changed: '+table)
        if table != 'school_data':
            require(actual[table] == baseline[table], 'Unrelated admissions domain table changed: '+table)
    initial = dict_rows(baseline['school_data']); current = dict_rows(actual['school_data'])
    require(len(initial) == len(current) == 1, 'Admissions School count changed')
    before, after = initial[0], current[0]
    stages = {
        'create': (1, 800, 1, 'registry-admin-7', before['address']),
        'capacity-reject': (1, 800, 1, 'registry-admin-7', before['address']),
        'close': (2, 800, 0, 'registry-admin-9', before['address']),
        'zero-capacity': (3, 0, 0, 'registry-admin-9', before['address']),
        'reopen-reject': (3, 0, 0, 'registry-admin-9', before['address']),
        'positive-reopen': (4, 400, 1, 'registry-admin-9', before['address']),
        'unrelated-edit': (5, 400, 1, 'registry-admin-7', '18 River Road, Springfield'),
        'guards': (5, 400, 1, 'registry-admin-7', '18 River Road, Springfield'),
        'restart': (5, 400, 1, 'registry-admin-7', '18 River Road, Springfield'),
        'concurrency': (3, 800, 1, 'registry-admin-7', before['address']),
        'restart-concurrency': (3, 800, 1, 'registry-admin-7', before['address'])}
    version, capacity, active, actor, address = stages[phase]
    expected = {**before, 'version': version, 'student_capacity': capacity, 'active': active,
        'reviewed_by_reference': actor, 'address': address}
    for field in baseline['school_data']['columns']:
        if field == 'update_time':
            require(type(after[field]) is int and after[field] >= before[field], 'Admissions update timestamp')
        else:
            require(after[field] == expected[field], 'Admissions field mismatch: '+field)
    return actual


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('database',type=Path)
    p.add_argument('--baseline',type=Path,required=True);p.add_argument('--phase',required=True)
    args=p.parse_args();check(args.database,json.loads(args.baseline.read_text()),args.phase)
    print('PASS complete three-table admissions oracle')
