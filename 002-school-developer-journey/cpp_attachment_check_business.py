"""Read-only all-column oracle for the complete optional-key School attachment fixture."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3


PREFIX='school/1/alice/'
STATES={
 'seed':(1,PREFIX+'contract-v1.pdf',PREFIX+'cover.png',('contract-v1.pdf','cover.png')),
 'replace':(2,PREFIX+'contract-v2.pdf',PREFIX+'cover.png',('contract-v1.pdf','contract-v2.pdf','cover.png')),
 'clear':(3,PREFIX+'contract-v2.pdf',None,('contract-v1.pdf','contract-v2.pdf')),
 'audit-failure':(4,PREFIX+'contract-v3.pdf',None,('contract-v1.pdf','contract-v2.pdf','contract-v3.pdf')),
 'cleanup-old':(4,PREFIX+'contract-v3.pdf',None,('contract-v3.pdf',)),
}

SCHEMA = {
 'platform_data':[('id','INTEGER',1,1),('name','VARCHAR(100)',1,0),('base_url','VARCHAR(100)',1,0),('create_time','TIMESTAMP',1,0),('update_time','TIMESTAMP',1,0),('version','INTEGER',1,0)],
 'school_data':[('id','INTEGER',1,1),('name','VARCHAR(100)',1,0),('address','VARCHAR(100)',1,0),('established_date','DATE',1,0),('student_capacity','INTEGER',1,0),('active','BOOLEAN',1,0),('create_time','TIMESTAMP',1,0),('update_time','TIMESTAMP',1,0),('contract_key','VARCHAR(100)',0,0),('cover_key','VARCHAR(100)',0,0),('version','INTEGER',1,0),('platform','INTEGER',1,0),('school_type','INTEGER',1,0)],
 'school_type_data':[('id','INTEGER',1,1),('name','VARCHAR(100)',1,0),('code','VARCHAR(100)',1,0),('display_order','DECIMAL_TEXT(19,7)',1,0),('version','INTEGER',1,0),('platform','INTEGER',1,0)],
 'teaql_id_space':[('type_name','VARCHAR(100)',0,1),('current_level','BIGINT',1,0)],
}
def require(ok, message):
 if not ok: raise ValueError(message)

def inspect(database, state, before=None, unchanged=False):
 require(state in STATES,'Unknown expected state')
 require(database.is_file(),'Missing retained database')
 connection=sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True);connection.row_factory=sqlite3.Row
 try:
  require(connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity failure')
  require(not connection.execute('PRAGMA foreign_key_check').fetchall(),'Foreign-key violation')
  names=[r[0] for r in connection.execute("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name")]
  require(names==sorted(SCHEMA),'Missing or extra physical table')
  tables={};types={}
  for name,columns in SCHEMA.items():
   info=[dict(r) for r in connection.execute('PRAGMA table_info("'+name+'")')]
   require([(r['name'],r['type'],r['notnull'],r['pk']) for r in info]==columns,'Exact schema/nullability mismatch: '+name)
   require(all(r['dflt_value'] is None for r in info),'Unexpected SQL default')
   ordered='type_name' if name=='teaql_id_space' else 'id'
   tables[name]=[dict(r) for r in connection.execute('SELECT * FROM "'+name+'" ORDER BY '+ordered)]
   type_sql=','.join('typeof("'+c[0]+'") AS "'+c[0]+'"' for c in columns)
   types[name]=[dict(r) for r in connection.execute('SELECT '+type_sql+' FROM "'+name+'" ORDER BY '+ordered)]
  require([len(tables[n]) for n in ['platform_data','school_data','school_type_data','teaql_id_space']]==[1,1,2,3],'Physical population mismatch')
  platform=tables['platform_data'][0];school=tables['school_data'][0]
  root_static={k:v for k,v in platform.items() if k not in ['create_time','update_time']}
  require(root_static=={'id':1,'name':'Campus Learning Platform','base_url':'https://campus.example.com','version':1},'Root identity/business state changed')
  require(type(platform['create_time']) is int and platform['create_time']>0 and platform['update_time']==platform['create_time'],'Root timestamps invalid')
  require(tables['school_type_data']==[{'id':1001,'name':'Primary','code':'PRIMARY','display_order':'1','version':1,'platform':1},{'id':1002,'name':'Secondary','code':'SECONDARY','display_order':'2','version':1,'platform':1}],'Every constant field must remain exact')
  require(tables['teaql_id_space']==[{'type_name':'platform','current_level':1},{'type_name':'school','current_level':1},{'type_name':'school_type','current_level':1002}],'Exact per-entity ID floors changed')
  expected={'id':1,'name':'School attachment fixture','address':'12 River Road, Springfield','established_date':'1995-09-01','student_capacity':800,'active':1,'contract_key':STATES[state][1],'cover_key':STATES[state][2],'version':STATES[state][0],'platform':1,'school_type':1001}
  require({k:v for k,v in school.items() if k not in ['create_time','update_time']}==expected,'Every original scalar and both required string keys must match')
  require(type(school['create_time']) is int and school['create_time']>0 and school['update_time']>=school['create_time'] and (state!='seed' or school['update_time']==school['create_time']),'Seed business timestamps invalid')
  for name, rows in tables.items():
   for row, storage in zip(rows,types[name]):
    for key,value in row.items():
     expected_type='null' if value is None else 'integer' if type(value) is int else 'text'
     require(storage[key]==expected_type,'Physical SQLite storage class mismatch: '+name+'.'+key)
  result={'status':'PASS','state':state,'tables':tables,'storageTypes':types,'databaseSha256':hashlib.sha256(database.read_bytes()).hexdigest()}
  if before:
   if unchanged:require(result==before,'Read-only operation changed database bytes or values')
   else:
    require(before['tables']['platform_data']==tables['platform_data'],'Mutation rewrote root')
    require(before['tables']['school_type_data']==tables['school_type_data'],'Mutation rewrote constants')
    require(before['tables']['teaql_id_space']==tables['teaql_id_space'],'Mutation advanced ID floors')
    old=before['tables']['school_data'][0]
    require(old['create_time']==school['create_time'],'Mutation rewrote original create time')
    require(old['version']+(0 if state=='cleanup-old' else 1)==school['version'],'Mutation did not advance exactly one version')
    require(old['update_time']<=school['update_time'],'Mutation moved update time backwards in this host run')
  return result
 finally:connection.close()

def inspect_store(catalog, objects, inputs, state):
 import re,stat
 require(catalog.is_file() and objects.is_dir(),'Missing retained catalog or physical objects')
 connection=sqlite3.connect(catalog.resolve().as_uri()+'?mode=ro',uri=True)
 connection.row_factory=sqlite3.Row
 try:
  require(connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Catalog integrity failure')
  require([r[0] for r in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")]==['objects'],'Exact catalog table set')
  expected=[('object_key','TEXT',1,1),('file_name','TEXT',1,0),('size','INTEGER',1,0),('content_type','TEXT',0,0),('metadata','TEXT',1,0)]
  info=list(connection.execute('PRAGMA table_info(objects)'))
  require([(r['name'],r['type'],r['notnull'],r['pk']) for r in info]==expected and all(r['dflt_value'] is None for r in info),'Exact catalog schema/nullability')
  unique=[]
  for index in connection.execute('PRAGMA index_list(objects)'):
   if index['unique']:unique.append([r['name'] for r in connection.execute('PRAGMA index_info("'+index['name']+'")')])
  require(sorted(unique)==[['file_name'],['object_key']],'Key and physical filename must each be unique')
  rows=[dict(r) for r in connection.execute('SELECT * FROM objects ORDER BY object_key')]
  require([r['object_key'] for r in rows]==[PREFIX+n for n in STATES[state][3]],'Exact object set; reject stale and orphan catalog entries')
  physical={};catalog_files=set()
  for row in rows:
   name=row['object_key'][len(PREFIX):];source=inputs/name
   require(source.is_file(),'Missing immutable input fixture')
   require(type(row['size']) is int and row['size']==source.stat().st_size,'Actual catalog byte count')
   require(row['content_type']==('image/png' if name=='cover.png' else 'application/pdf'),'Persisted declared content type')
   def unique_pairs(pairs):
    output={}
    for key,value in pairs:
     require(key not in output,'Duplicate JSON metadata key');output[key]=value
    return output
   require(type(row['metadata']) is str and json.loads(row['metadata'],object_pairs_hook=unique_pairs)=={'fixture':'synthetic'},'Exact custom metadata JSON')
   filename=row['file_name'];require(type(filename) is str and re.fullmatch(r'upload-[A-Za-z0-9]{6}',filename) is not None,'Safe opaque physical filename')
   target=objects/filename
   require(target.is_file() and not target.is_symlink(),'Missing, nonregular or symlinked object')
   require(stat.S_IMODE(target.stat().st_mode)==0o600,'Private physical object mode')
   require(target.read_bytes()==source.read_bytes(),'Exact original physical bytes, including same-size corruption')
   catalog_files.add(filename);physical[filename]={'size':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
  require({p.name for p in objects.iterdir()}==catalog_files,'Unexpected physical object/staging file')
  return {'status':'PASS','state':state,'rows':rows,'physical':physical,'catalogSha256':hashlib.sha256(catalog.read_bytes()).hexdigest()}
 finally:connection.close()

def inspect_all(database,catalog,objects,inputs,state,before=None):
 business=inspect(database,state,before['business'] if before else None)
 storage=inspect_store(catalog,objects,inputs,state)
 return {'status':'PASS','state':state,'business':business,'storage':storage}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('database',type=Path);p.add_argument('catalog',type=Path);p.add_argument('objects',type=Path);p.add_argument('inputs',type=Path);p.add_argument('state',choices=STATES);p.add_argument('--before',type=Path);args=p.parse_args()
 before=json.loads(args.before.read_text()) if args.before else None
 print(json.dumps(inspect_all(args.database,args.catalog,args.objects,args.inputs,args.state,before),indent=2))
