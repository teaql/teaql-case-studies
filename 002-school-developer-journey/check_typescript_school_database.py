#!/usr/bin/env python3
"""Independent read-only oracle for the observed public Node/SQLite projection."""
import argparse
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import sqlite3
import sys
from check_java_school_database import digest, require
from check_rust_school_database import milliseconds
CASE = Path(__file__).resolve().parent


def check(database, phase, window):
    require(database.is_file() and phase in ['initial', 'updated'], 'Retained DB and exact phase required')
    before = digest(database); fixture = json.loads((CASE/'school-java-fixture.json').read_text())
    require('seed' in window and ('update' in window if phase == 'updated' else True), 'Actual caller windows required')
    for value in window.values():
        require(type(value['before_ms']) is int and type(value['after_ms']) is int
                and value['before_ms'] <= value['after_ms'], 'Ordered integer caller time bounds')

    def in_window(value, label):
        milliseconds(value)
        require(window[label]['before_ms'] <= value <= window[label]['after_ms'], 'Timestamp outside actual '+label)

    schema = {
        'platform_data': [('id','INTEGER',0), ('version','INTEGER',1), ('name','TEXT',1), ('base_url','TEXT',1), ('create_time','INTEGER',1), ('update_time','INTEGER',1)],
        'school_data': [('id','INTEGER',0), ('version','INTEGER',1), ('platform','INTEGER',1), ('school_type','INTEGER',1), ('name','TEXT',1), ('address','TEXT',1), ('established_date','TEXT',1), ('student_capacity','INTEGER',1), ('active','INTEGER',1), ('create_time','INTEGER',1), ('update_time','INTEGER',1)],
        'school_type_data': [('id','INTEGER',0), ('version','INTEGER',1), ('platform','INTEGER',1), ('name','TEXT',1), ('code','TEXT',1), ('display_order','TEXT',1)],
        'teaql_id_space': [('type_name','TEXT',0), ('current_level','INTEGER',1)],
    }
    tables = {}
    with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro', uri=True)) as connection:
        connection.execute('PRAGMA query_only=ON')
        require(connection.execute('PRAGMA integrity_check').fetchone() == ('ok',), 'SQLite integrity')
        inventory = sorted(row[0] for row in connection.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        require(inventory == sorted(schema), 'Complete Node SQLite table inventory')
        for name, expected in schema.items():
            columns = list(connection.execute('PRAGMA table_info("'+name+'")'))
            require([(v[1],v[2],v[3]) for v in columns] == expected, 'Exact Node schema/nullability: '+name)
            require([v[1] for v in columns if v[5]] == ['type_name' if name == 'teaql_id_space' else 'id'], 'Exact primary key')
            # This public provider does not emit physical FOREIGN KEY constraints.
            # Verify that observed fact separately from application reference integrity.
            require(not connection.execute('PRAGMA foreign_key_list("'+name+'")').fetchall(), 'Observed Node FK projection changed')
            names = [v[1] for v in columns]; order = 'type_name' if name == 'teaql_id_space' else 'id'
            rows = list(connection.execute('SELECT * FROM "'+name+'" ORDER BY "'+order+'"'))
            kinds = list(connection.execute('SELECT '+','.join('typeof("'+v+'")' for v in names)+' FROM "'+name+'" ORDER BY "'+order+'"'))
            for row, types in zip(rows, kinds):
                for column, value, kind in zip(names, row, types):
                    integer = column in ['id','version','platform','school_type','student_capacity','active','current_level','create_time','update_time']
                    require(kind == ('integer' if integer else 'text'), 'Exact storage class: '+name+'.'+column)
            tables[name] = {'columns': names, 'rows': [dict(zip(names,row)) for row in rows], 'storage_types': kinds}
        require(not connection.execute('SELECT s.id FROM school_data s LEFT JOIN platform_data p ON s.platform=p.id LEFT JOIN school_type_data t ON s.school_type=t.id WHERE p.id IS NULL OR t.id IS NULL').fetchall(), 'No orphan School references')
        require(not connection.execute('SELECT t.id FROM school_type_data t LEFT JOIN platform_data p ON t.platform=p.id WHERE p.id IS NULL').fetchall(), 'No orphan constant Platform references')
        platforms = tables['platform_data']['rows']; require(len(platforms) == 3, 'Default root and two explicit Platforms')
        for i, (row, expected) in enumerate(zip(platforms,[fixture['platforms'][0],*fixture['platforms']]),1):
            require(row['id'] == i and row['version'] == 1 and row['name'] == expected['name']
                    and row['base_url'] == expected['base_url'], 'Complete Platform values')
            in_window(row['create_time'], 'seed'); require(row['create_time'] == row['update_time'], 'Platform timestamps unchanged')
        require(tables['school_type_data']['rows'] == [
            {'id':1001,'version':1,'platform':1,'name':'Primary','code':'PRIMARY','display_order':'1'},
            {'id':1002,'version':1,'platform':1,'name':'Secondary','code':'SECONDARY','display_order':'2'}], 'Complete constant rows')
        schools = tables['school_data']['rows']; require(len(schools) == 2, 'Exactly two School rows')
        for i, (row, expected) in enumerate(zip(schools, fixture['schools'])):
            require(row['id'] == i+1 and row['platform'] == i+2 and row['school_type'] == 1001, 'Exact School identities/owner/constant')
            for field in ['name','established_date','student_capacity']: require(row[field] == expected[field], 'School field: '+field)
            require(row['active'] == int(expected['active']) and date.fromisoformat(row['established_date']), 'School boolean/date')
            updated = phase == 'updated' and i == 0
            require(row['address'] == expected['updated_address' if updated else 'address'], 'Exact address')
            require(row['version'] == (2 if updated else 1), 'Exact optimistic version')
            in_window(row['create_time'], 'seed'); in_window(row['update_time'], 'update' if updated else 'seed')
            require(row['update_time'] > row['create_time'] if updated else row['update_time'] == row['create_time'], 'Managed timestamp progression')
        require(tables['teaql_id_space']['rows'] == [
            {'type_name':'Platform','current_level':3}, {'type_name':'School','current_level':2},
            {'type_name':'SchoolType','current_level':1002}], 'Exact observed Node allocator state')
    require(digest(database) == before, 'Independent SQL must preserve original bytes')
    return {'status':'PASS', 'phase':phase, 'database_sha256':before, 'temporal_window_checked':True,
            'physical_foreign_keys_declared':False, 'reference_integrity_checked':True, 'tables':tables}


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('database', type=Path)
    p.add_argument('--phase', choices=['initial','updated'], required=True)
    p.add_argument('--time-window', type=Path, required=True); o = p.parse_args()
    try: result = check(o.database, o.phase, json.loads(o.time_window.read_text()))
    except Exception as error:
        print('SCHOOL_TYPESCRIPT_SQL '+json.dumps({'status':'FAIL','diagnostic':str(error)})); return 1
    print('SCHOOL_TYPESCRIPT_SQL '+json.dumps(result)); return 0


if __name__ == '__main__': sys.exit(main())
