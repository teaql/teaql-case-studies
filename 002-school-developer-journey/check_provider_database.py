"""Verify the actual PostgreSQL School values independently of TeaQL."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
from provider_postgres_fixture import snapshot,DATABASE
from verify import require


def check(container,database=DATABASE):
    actual=snapshot(container,database);tables=actual['tables']
    require({'platform_data','school_type_data','school_data'}<=set(tables),'Actual PostgreSQL generated domain tables')
    root,=tables['platform_data'];require((root['id'],root['name'],root['base_url'],root['version'])==
        (1,'Campus Learning Platform','https://campus.example.com',1),'PostgreSQL root values')
    require(len(tables['school_type_data'])==2,'PostgreSQL modeled constants')
    for row,(identity,name,code,order) in zip(tables['school_type_data'],[(1001,'Primary','PRIMARY',1),(1002,'Secondary','SECONDARY',2)]):
        require((row['id'],row['name'],row['code'],row['platform'],row['version'])==(identity,name,code,1,1)
            and Decimal(str(row['display_order']))==order,'PostgreSQL constant fields')
    school,=tables['school_data'];fixture=json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    require((school['id'],school['version'],school['platform'],school['school_type'])==(1,1,1,1001),'PostgreSQL School identities')
    for field in ['name','address','established_date','student_capacity','active']:
        require(school[field]==fixture[field],'PostgreSQL business field: '+field)
    for row in [root,school]:
        require(type(row['create_time']) is int and row['create_time']>0 and type(row['update_time']) is int
            and row['update_time']>=row['create_time'],'PostgreSQL millisecond instants')
    return actual


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--container',required=True)
    parser.add_argument('--database',default=DATABASE);args=parser.parse_args()
    try:check(args.container,args.database)
    except RuntimeError as error:
        print('PROVIDER_ORACLE '+json.dumps({'status':'FAIL','diagnostic':str(error)}));raise SystemExit(1)
    print('PROVIDER_ORACLE '+json.dumps({'status':'PASS'}))
