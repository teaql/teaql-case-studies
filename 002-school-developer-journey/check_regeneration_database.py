"""Independent whole-domain oracle for original and optional-website School runs."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from check_readiness_database import inspect
from check_admissions_database import dict_rows
from verify import require

COLUMNS = {
    'platform_data': {'id', 'name', 'base_url', 'create_time', 'update_time', 'version'},
    'school_type_data': {'platform', 'id', 'name', 'code', 'display_order', 'version'},
    'school_data': {'id', 'platform', 'school_type', 'name', 'address', 'established_date',
        'student_capacity', 'active', 'create_time', 'update_time', 'version'}}


def capture(database):
    actual = inspect(database)
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro', uri=True) as connection:
        actual['column_metadata'] = {table: {row[1]: list(row[2:])
            for row in connection.execute('PRAGMA table_info('+table+')')} for table in COLUMNS}
    return actual


def check(database, fixture, profile, phase, created=None):
    actual = capture(database); domain = actual['domain']; additive = profile == 'regenerated'
    for table, columns in COLUMNS.items():
        expected = columns | ({'website'} if additive and table == 'school_data' else set())
        require(set(domain[table]['columns']) == expected, 'Regeneration column inventory: '+table)
    roots = dict_rows(domain['platform_data']); types = dict_rows(domain['school_type_data'])
    schools = dict_rows(domain['school_data'])
    require(len(roots) == len(schools) == 1 and len(types) == 2, 'Exact regeneration row counts')
    root, school = roots[0], schools[0]
    require((root['id'], root['name'], root['base_url'], root['version']) ==
        (1, 'Campus Learning Platform', 'https://campus.example.com', 1), 'Regeneration Platform values')
    for row, values in zip(types, [(1001, 'Primary', 'PRIMARY', 1), (1002, 'Secondary', 'SECONDARY', 2)]):
        identity, name, code, order = values
        require((row['id'], row['name'], row['code'], row['platform'], row['version']) ==
            (identity, name, code, 1, 1) and Decimal(row['display_order']) == order, 'Regeneration constant values')
    require((school['id'], school['platform'], school['school_type'], school['version']) ==
        (1, 1, 1001, 1 if phase == 'create' else 3 if phase == 'website' else 2), 'Regeneration School identity/references/version')
    expected = {field: fixture[field] for field in ['name', 'address', 'established_date', 'student_capacity']}
    if phase != 'create': expected['address'] = fixture['updated_address']
    for field, value in expected.items():
        require(school[field] == value, 'Regeneration School field: '+field)
    require(type(school['active']) is int and school['active'] == int(fixture['active']), 'Regeneration active value')
    if additive:
        expected_website = json.loads(Path(__file__).with_name('regeneration-fixture.json').read_text())['website'] if phase == 'website' else None
        require(school['website'] == expected_website, 'Regeneration optional website must stay SQL NULL' if phase != 'website' else 'Regeneration reviewed website mismatch')
        _, nullable, default, primary = actual['column_metadata']['school_data']['website']
        require(nullable == 0 and default is None and primary == 0, 'Regeneration nullable website schema')
    for row in roots+schools:
        require(type(row['create_time']) is int and row['create_time'] > 0
            and type(row['update_time']) is int and row['update_time'] >= row['create_time'], 'Regeneration timestamp shape')
    if created is not None:
        require(actual['schema'] == created['schema'] and actual['allocator'] == created['allocator']
            and actual['column_metadata'] == created['column_metadata'], 'In-profile schema/allocator changed')
        for table in ['platform_data', 'school_type_data']:
            require(domain[table] == created['domain'][table], 'Regeneration changed an established seed')
        before = dict_rows(created['domain']['school_data'])[0]
        for field in COLUMNS['school_data']-{'address', 'version', 'update_time'}:
            require(school[field] == before[field], 'Regeneration changed unrelated School field: '+field)
        require(school['update_time'] >= before['update_time'], 'Regeneration update time moved backwards')
    return actual


def stable_business_values(actual):
    return {table: [{key: ('positive-millisecond' if key in {'create_time', 'update_time'} else value)
        for key, value in row.items() if key != 'website'} for row in dict_rows(data)]
        for table, data in actual['domain'].items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path); parser.add_argument('--profile', choices=['baseline', 'regenerated'], required=True)
    parser.add_argument('--phase', choices=['create', 'update', 'read', 'reject', 'missing', 'website'], required=True)
    parser.add_argument('--created', type=Path, required=True)
    args = parser.parse_args()
    try:
        check(args.database, json.loads(Path(__file__).with_name('school-fixture.json').read_text()),
            args.profile, args.phase, json.loads(args.created.read_text()))
    except RuntimeError as error:
        print('REGENERATION_ORACLE '+json.dumps({'status': 'FAIL', 'diagnostic': str(error)})); raise SystemExit(1)
    print('REGENERATION_ORACLE '+json.dumps({'status': 'PASS'}))
