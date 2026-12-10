#!/usr/bin/env python3
"""Independent read-only Swift School oracle, including immutable row-audit storage."""
import argparse
from contextlib import closing
from datetime import date,datetime,timedelta,timezone
import json
from pathlib import Path
import sqlite3
import sys
from check_java_school_database import register_decimal,digest,require
CASE=Path(__file__).resolve().parent
EPOCH=datetime(1970,1,1,tzinfo=timezone.utc)


def check(database,phase,window):
    require(database.is_file()and phase in ['initial','updated'],'Retained database and exact phase required')
    before=digest(database);fixture=json.loads((CASE/'school-java-fixture.json').read_text())
    require('seed'in window and('update'in window if phase=='updated'else True),'Executed caller time windows required')
    for value in window.values():require(type(value['before_ms'])is int and type(value['after_ms'])is int
        and value['before_ms']<=value['after_ms'],'Actual ordered wall-clock bounds required')
    def in_window(value,label):
        require(type(value)is int and 0<value<=253402300799999,'UTC integer millisecond timestamp required')
        require(window[label]['before_ms']<=value<=window[label]['after_ms'],'Managed timestamp outside actual '+label+' execution')
    schema={
        'platform_data':[('id','INTEGER',1),('name','TEXT',1),('base_url','TEXT',1),('create_time','INTEGER',1),('update_time','INTEGER',1),('version','INTEGER',1)],
        'school_data':[('id','INTEGER',1),('platform','INTEGER',1),('school_type','INTEGER',1),('name','TEXT',1),('address','TEXT',1),('established_date','TEXT',1),('student_capacity','INTEGER',1),('active','INTEGER',1),('create_time','INTEGER',1),('update_time','INTEGER',1),('version','INTEGER',1)],
        'school_type_data':[('platform','INTEGER',1),('id','INTEGER',1),('name','TEXT',1),('code','TEXT',1),('display_order','DECIMAL_TEXT',1),('version','INTEGER',1)],
        'teaql_id_space':[('type_name','TEXT',1),('current_level','INTEGER',1)],
        'teaql_row_audit_event':[('id','INTEGER',0),('entity_type','TEXT',1),('entity_id','TEXT',0),('operation','TEXT',1),('reason','TEXT',1),('actor','TEXT',0),('category','TEXT',0),('occurred_at','TEXT',1)],
        'sqlite_sequence':[('name','',0),('seq','',0)]}
    tables={}
    with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True))as c:
        c.execute('PRAGMA query_only=ON');register_decimal(c)
        require(c.execute('PRAGMA integrity_check').fetchone()==('ok',),'SQLite integrity and real Decimal constraint')
        require(not c.execute('PRAGMA foreign_key_check').fetchall(),'Foreign-key integrity')
        inventory=sorted(v[0]for v in c.execute("SELECT name FROM sqlite_master WHERE type='table'"))
        require(inventory==sorted(schema),'Complete Swift-profile table inventory')
        for name,expected in schema.items():
            columns=list(c.execute('PRAGMA table_info("'+name+'")'))
            require([(v[1],v[2],v[3])for v in columns]==expected,'Swift schema/nullability: '+name)
            key='type_name'if name=='teaql_id_space'else'name'if name=='sqlite_sequence'else'id'
            require([v[1]for v in columns if v[5]]==([]if name=='sqlite_sequence'else[key]),'Exact primary key')
            require(not c.execute('PRAGMA foreign_key_list("'+name+'")').fetchall(),'No physical foreign key declared: '+name)
            if name=='school_type_data':
                ddl=c.execute('SELECT sql FROM sqlite_schema WHERE name=?',(name,)).fetchone()[0]
                require('"display_order" DECIMAL_TEXT COLLATE TEAQL_DECIMAL CHECK ("display_order" IS NULL OR teaql_decimal_valid("display_order")) NOT NULL'in ddl,'Exact physical Decimal collation and validation constraint')
            names=[v[1]for v in columns];rows=list(c.execute('SELECT * FROM "'+name+'" ORDER BY "'+key+'"'))
            kinds=list(c.execute('SELECT '+','.join('typeof("'+v+'")'for v in names)+' FROM "'+name+'" ORDER BY "'+key+'"'))
            for row,types in zip(rows,kinds):
                for column,value,kind in zip(names,row,types):
                    integer=column in ['id','version','platform','school_type','student_capacity','active','current_level','create_time','update_time','seq']
                    expected_type='null'if name=='teaql_row_audit_event'and column=='category'and value is None else'integer'if integer else'text'
                    require(kind==expected_type,'Swift SQLite storage class: '+name+'.'+column)
            tables[name]={'columns':names,'rows':[dict(zip(names,row))for row in rows],'storage_types':kinds}
        require(not c.execute('SELECT s.id FROM school_data s LEFT JOIN platform_data p ON s.platform=p.id LEFT JOIN school_type_data t ON s.school_type=t.id WHERE p.id IS NULL OR t.id IS NULL').fetchall(),'No orphan School references')
        require(not c.execute('SELECT t.id FROM school_type_data t LEFT JOIN platform_data p ON t.platform=p.id WHERE p.id IS NULL').fetchall(),'No orphan constant Platform references')
        platforms=tables['platform_data']['rows'];require(len(platforms)==3,'Bootstrap and two explicit Platforms')
        for i,(row,expected)in enumerate(zip(platforms,[fixture['platforms'][0],*fixture['platforms']]),1):
            require(row['id']==i and row['version']==1 and row['name']==expected['name']and row['base_url']==expected['base_url'],'Complete Platform values')
            in_window(row['create_time'],'seed');require(row['create_time']==row['update_time'],'Unchanged Platform timestamps')
        require(tables['school_type_data']['rows']==[
            {'id':1001,'name':'Primary','code':'PRIMARY','display_order':'1','version':1,'platform':1},
            {'id':1002,'name':'Secondary','code':'SECONDARY','display_order':'2','version':1,'platform':1}],'Complete immutable SchoolType values')
        schools=tables['school_data']['rows'];require(len(schools)==2,'Exactly two School rows')
        for i,(row,expected)in enumerate(zip(schools,fixture['schools'])):
            require(row['id']==i+1 and row['platform']==i+2 and row['school_type']==1001,'School identity and explicit Platform relation')
            for field in ['name','established_date','student_capacity']:require(row[field]==expected[field],'School business field: '+field)
            require(row['active']==int(expected['active'])and date.fromisoformat(row['established_date']),'School bool/date')
            updated=phase=='updated'and i==0
            require(row['address']==expected['updated_address'if updated else'address'],'Exact School address')
            require(row['version']==(2 if updated else 1),'Exact optimistic version')
            in_window(row['create_time'],'seed');in_window(row['update_time'],'update'if updated else'seed')
            require(row['update_time']>row['create_time']if updated else row['update_time']==row['create_time'],'Exact timestamp progression')
        require(tables['teaql_id_space']['rows']==[{'type_name':'Platform','current_level':3},
            {'type_name':'School','current_level':2},{'type_name':'SchoolType','current_level':1002}],'Exact observed Swift allocator state')
        audit=tables['teaql_row_audit_event']['rows'];count=8 if phase=='updated'else 7
        require(len(audit)==count and tables['sqlite_sequence']['rows']==[{'name':'teaql_row_audit_event','seq':count}],'Exact immutable row audit count/sequence')
        expected=[('Platform','1','create','create generated Domain Root Platform'),('SchoolType','1001','create','create model constant SchoolType(1001)'),('SchoolType','1002','create','create model constant SchoolType(1002)'),
            ('Platform','2','create','Create the synthetic School fixture Platform'),('Platform','3','create','Create the synthetic School fixture Platform'),
            ('School','1','create','Create the synthetic complete School fixture'),('School','2','create','Create the synthetic complete School fixture')]
        if phase=='updated':expected.append(('School','1','update','Correct Riverside School address after operator review'))
        for i,(row,values)in enumerate(zip(audit,expected),1):
            require(row['id']==i and tuple(row[k]for k in ['entity_type','entity_id','operation','reason'])==values,'Exact immutable row audit identity/reason')
            require(row['actor']==('teaql-generated-bootstrap'if i<=3 else'case002-swift-local-operator')
                and row['category']==('runtime-bootstrap'if i<=3 else None),'Exact bootstrap/business row audit actor/category')
            instant=datetime.strptime(row['occurred_at'],'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
            seconds=int((instant-EPOCH).total_seconds());label='update'if i==8 else'seed'
            require(window[label]['before_ms']//1000<=seconds<=window[label]['after_ms']//1000,'Row audit seconds outside actual execution')
    require(digest(database)==before,'Independent SQL must preserve original database bytes')
    return{'status':'PASS','phase':phase,'database_sha256':before,'temporal_window_checked':True,'physical_foreign_keys_declared':False,'reference_integrity_checked':True,'tables':tables}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('database',type=Path);p.add_argument('--phase',choices=['initial','updated'],required=True);p.add_argument('--time-window',type=Path,required=True);o=p.parse_args()
    try:result=check(o.database,o.phase,json.loads(o.time_window.read_text()))
    except Exception as error:print('SCHOOL_SWIFT_SQL '+json.dumps({'status':'FAIL','diagnostic':str(error)}));return 1
    print('SCHOOL_SWIFT_SQL '+json.dumps(result));return 0


if __name__=='__main__':sys.exit(main())
