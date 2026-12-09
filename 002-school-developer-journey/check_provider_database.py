"""Verify the actual PostgreSQL School values independently of TeaQL."""
import argparse
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
from provider_postgres_fixture import snapshot,DATABASE
from verify import require


def postgres_instant(value):
    # PostgreSQL JSON trims trailing fractional zeroes. Python3.10's parser
    # accepts only some widths, so pad (never truncate) the native 0..6 digits.
    require(isinstance(value,str),'PostgreSQL native timestamp JSON text')
    match=re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?([+-]\d{2}:\d{2})',value)
    require(match is not None,'PostgreSQL TIMESTAMPTZ millisecond instants')
    base,fraction,offset=match.groups()
    parsed=datetime.fromisoformat(base+('.'+fraction.ljust(6,'0') if fraction else '')+offset)
    require(parsed.utcoffset()==timedelta(0) and parsed.microsecond%1000==0 and parsed.timestamp()>0,
        'PostgreSQL TIMESTAMPTZ millisecond instants')
    return parsed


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
    types={(v['table_name'],v['column_name']):v['data_type'] for v in actual['schema']}
    for table in ['platform_data','school_data']:
        for field in ['create_time','update_time']:
            require(types[table,field]=='timestamp with time zone','PostgreSQL native TIMESTAMPTZ schema')
    for row in [root,school]:
        require(isinstance(row['create_time'],str) and isinstance(row['update_time'],str),
            'PostgreSQL native timestamp JSON text')
        created,updated=[postgres_instant(row[k]) for k in ['create_time','update_time']]
        require(updated>=created,
            'PostgreSQL TIMESTAMPTZ millisecond instants')
    return actual


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--container',required=True)
    parser.add_argument('--database',default=DATABASE);args=parser.parse_args()
    try:check(args.container,args.database)
    except RuntimeError as error:
        print('PROVIDER_ORACLE '+json.dumps({'status':'FAIL','diagnostic':str(error)}));raise SystemExit(1)
    print('PROVIDER_ORACLE '+json.dumps({'status':'PASS'}))
