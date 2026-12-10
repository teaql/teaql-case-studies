#!/usr/bin/env python3
"""Independent read-only .NET-profile School oracle; no runtime package imported."""
import argparse
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import sys
from check_java_school_database import register_decimal, digest, require
CASE=Path(__file__).resolve().parent
EPOCH=datetime(1970,1,1,tzinfo=timezone.utc)


def milliseconds(value):
    require(type(value)is int and 0<value<=253402300799999,'UTC integer millisecond timestamp required')
    return EPOCH+timedelta(milliseconds=value)


def check(database,phase,window):
    require(database.is_file()and phase in ['initial','updated'],'Retained database and exact phase required')
    before=digest(database);fixture=json.loads((CASE/'school-java-fixture.json').read_text())
    require('seed'in window and ('update'in window if phase=='updated'else True),'Executed caller time windows required')
    for value in window.values():require(type(value['before_ms'])is int and type(value['after_ms'])is int
        and value['before_ms']<=value['after_ms'],'Actual ordered wall-clock bounds required')
    def in_window(value,label):
        milliseconds(value);require(window[label]['before_ms']<=value<=window[label]['after_ms'],'Managed timestamp outside actual '+label+' execution')
    schema={
        'platform_data':[('id','INTEGER',1),('name','VARCHAR(255)',1),('base_url','VARCHAR(255)',1),('create_time','TIMESTAMP',1),('update_time','TIMESTAMP',1),('version','INTEGER',1)],
        'school_data':[('id','INTEGER',1),('platform','INTEGER',1),('school_type','INTEGER',1),('name','VARCHAR(255)',1),('address','VARCHAR(255)',1),('established_date','DATE',1),('student_capacity','INTEGER',1),('active','INTEGER',1),('create_time','TIMESTAMP',1),('update_time','TIMESTAMP',1),('version','INTEGER',1)],
        'school_type_data':[('platform','INTEGER',1),('id','INTEGER',1),('name','VARCHAR(255)',1),('code','VARCHAR(255)',1),('display_order','TEAQL_DECIMAL_TEXT',1),('version','INTEGER',1)],
        'teaql_id_space':[('type_name','VARCHAR(255)',1),('current_level','BIGINT',1)],
        'teaql_business_id_space':[('scope_key','VARCHAR(512)',1),('current_value','BIGINT',1),('version','BIGINT',1),('updated_at','BIGINT',1)]}
    foreign={name:[]for name in schema}
    tables={}
    with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True))as c:
        c.execute('PRAGMA query_only=ON');register_decimal(c)
        require(c.execute('PRAGMA integrity_check').fetchone()==('ok',),'SQLite integrity and real Decimal constraint')
        require(not c.execute('PRAGMA foreign_key_check').fetchall(),'Foreign-key integrity')
        inventory=sorted(row[0]for row in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        require(inventory==sorted(schema),'Complete .NET-profile table inventory')
        for name,expected in schema.items():
            columns=list(c.execute('PRAGMA table_info("'+name+'")'))
            require([(v[1],v[2],v[3])for v in columns]==expected,'.NET schema/nullability: '+name)
            require([v[1]for v in columns if v[5]]==['type_name'if name=='teaql_id_space'else'scope_key'if name=='teaql_business_id_space'else'id'],'Exact primary key')
            require(sorted((v[2],v[3],v[4])for v in c.execute('PRAGMA foreign_key_list("'+name+'")'))==foreign[name],'Declared model references: '+name)
            if name=='school_type_data':
                ddl=c.execute('SELECT sql FROM sqlite_schema WHERE name=?',(name,)).fetchone()[0]
                require("display_order TEAQL_DECIMAL_TEXT COLLATE TEAQL_DECIMAL CHECK (display_order IS NULL OR (typeof(display_order) = 'text' AND teaql_decimal_valid(display_order))) NOT NULL"in ddl,'Exact physical Decimal collation and validation constraint')
            names=[v[1]for v in columns];order='type_name'if name=='teaql_id_space'else'scope_key'if name=='teaql_business_id_space'else'id'
            rows=list(c.execute('SELECT * FROM "'+name+'" ORDER BY "'+order+'"'))
            kinds=list(c.execute('SELECT '+','.join('typeof("'+v+'")'for v in names)+' FROM "'+name+'" ORDER BY "'+order+'"'))
            for row,types in zip(rows,kinds):
                for column,value,kind in zip(names,row,types):
                    integer=column in ['id','version','platform','school_type','student_capacity','active','current_level','create_time','update_time','current_value','updated_at']
                    require(kind==('integer'if integer else'text'),'.NET SQLite storage class: '+name+'.'+column)
            tables[name]={'columns':names,'rows':[dict(zip(names,row))for row in rows],'storage_types':kinds}
        require(not c.execute('SELECT s.id FROM school_data s LEFT JOIN platform_data p ON s.platform=p.id LEFT JOIN school_type_data t ON s.school_type=t.id WHERE p.id IS NULL OR t.id IS NULL').fetchall(),'No orphan School references')
        require(not c.execute('SELECT t.id FROM school_type_data t LEFT JOIN platform_data p ON t.platform=p.id WHERE p.id IS NULL').fetchall(),'No orphan constant Platform references')
        require(not tables['teaql_business_id_space']['rows'],'Business ID allocator must remain empty in this task')
        platforms=tables['platform_data']['rows'];require(len(platforms)==3,'Bootstrap and two explicit Platforms')
        for i,(row,expected)in enumerate(zip(platforms,[fixture['platforms'][0],*fixture['platforms']]),1):
            require(row['id']==i and row['version']==1 and row['name']==expected['name']and row['base_url']==expected['base_url'],'Complete Platform values')
            in_window(row['create_time'],'seed');require(row['create_time']==row['update_time'],'Unchanged Platform timestamps')
        require(tables['school_type_data']['rows']==[
            {'id':1001,'name':'Primary','code':'PRIMARY','display_order':'1','version':1,'platform':1},
            {'id':1002,'name':'Secondary','code':'SECONDARY','display_order':'2','version':1,'platform':1}], 'Complete immutable SchoolType values')
        schools=tables['school_data']['rows'];require(len(schools)==2,'Exactly two School rows')
        for i,(row,expected)in enumerate(zip(schools,fixture['schools'])):
            require(row['id']==i+1 and row['platform']==i+2 and row['school_type']==1001,'School identity and explicit Platform relation')
            for field in ['name','established_date','student_capacity']:
                require(row[field]==expected[field],'School business field: '+field)
            require(row['active']==int(expected['active']) and date.fromisoformat(row['established_date']),'School bool/date')
            updated=phase=='updated'and i==0
            require(row['address']==expected['updated_address'if updated else'address'],'Exact School address')
            require(row['version']==(2 if updated else 1),'Exact optimistic version')
            in_window(row['create_time'],'seed');in_window(row['update_time'],'update'if updated else'seed')
            require(row['update_time']>row['create_time']if updated else row['update_time']==row['create_time'],'Exact timestamp progression')
        # Physical allocator names are an observed .NET provider projection, not
        # canonical wire entity names or cross-runtime database compatibility.
        require(tables['teaql_id_space']['rows']==[{'type_name':'Platform','current_level':3},
            {'type_name':'School','current_level':2},{'type_name':'SchoolType','current_level':1002}], 'Exact observed .NET allocator state')
    require(digest(database)==before,'Independent SQL must preserve original database bytes')
    return {'status':'PASS','phase':phase,'database_sha256':before,'temporal_window_checked':True,'physical_foreign_keys_declared':False,'reference_integrity_checked':True,'tables':tables}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('database',type=Path);p.add_argument('--phase',choices=['initial','updated'],required=True);p.add_argument('--time-window',type=Path,required=True);o=p.parse_args()
    try:result=check(o.database,o.phase,json.loads(o.time_window.read_text()))
    except Exception as error:
        print('SCHOOL_DOTNET_SQL '+json.dumps({'status':'FAIL','diagnostic':str(error)}));return 1
    print('SCHOOL_DOTNET_SQL '+json.dumps(result));return 0


if __name__=='__main__':sys.exit(main())
