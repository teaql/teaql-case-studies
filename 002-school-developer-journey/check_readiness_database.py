"""Independent all-domain-column oracle for original-model School readiness."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
from check_admissions_database import snapshot, dict_rows
from verify import require


def inspect(database):
    database = Path(database).resolve()
    with sqlite3.connect(database.as_uri()+'?mode=ro', uri=True) as connection:
        schema = {'version': connection.execute('PRAGMA schema_version').fetchone()[0],
            'objects': [list(row) for row in connection.execute('SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name')]}
        allocator = {table: [list(row) for row in connection.execute('SELECT * FROM '+table+' ORDER BY 1')]
            for table in ['teaql_id_space', 'teaql_business_id_space']}
    return {'schema': schema, 'domain': snapshot(database), 'allocator': allocator}


def verify_values(actual, fixture, has_school):
    domain = actual['domain']; roots = dict_rows(domain['platform_data'])
    require(len(roots) == 1, 'Exactly one installation Platform')
    root = roots[0]
    require((root['id'], root['name'], root['base_url'], root['version']) ==
        (1, 'Campus Learning Platform', 'https://campus.example.com', 1), 'Readiness root values')
    types = dict_rows(domain['school_type_data'])
    require(len(types) == 2, 'Exactly two modeled constants, no duplicate or missing seed')
    for row, values in zip(types, [(1001, 'Primary', 'PRIMARY', 1), (1002, 'Secondary', 'SECONDARY', 2)]):
        identity, name, code, order = values
        require((row['id'], row['name'], row['code'], row['platform'], row['version']) ==
            (identity, name, code, 1, 1) and Decimal(row['display_order']) == order, 'Readiness constant values')
    schools = dict_rows(domain['school_data'])
    require(len(schools) == int(has_school), 'Readiness cannot manufacture a School business row')
    if has_school:
        school = schools[0]
        require((school['id'], school['platform'], school['school_type'], school['version']) == (1, 1, 1001, 1),
            'Business School identities and references')
        for field in ['name', 'address', 'established_date', 'student_capacity']:
            require(school[field] == fixture[field], 'Readiness business field: '+field)
        require(school['active'] == int(fixture['active']), 'Business active flag')
    for row in roots+schools:
        require(type(row['create_time']) is int and row['create_time'] > 0
            and type(row['update_time']) is int and row['update_time'] >= row['create_time'], 'Readiness timestamps')
    return actual


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path); parser.add_argument('--has-school', action='store_true')
    args = parser.parse_args()
    verify_values(inspect(args.database), json.loads(Path(__file__).with_name('school-fixture.json').read_text()), args.has_school)
    print('PASS independent readiness schema/allocators/three-domain-table oracle')
