"""Independent complete original-model School state at create and version2 update."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
from check_readiness_database import inspect
from check_admissions_database import dict_rows
from verify import require


def check(database,updated):
    actual=inspect(database);domain=actual['domain'];fixture=json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    if updated:fixture['student_capacity']=json.loads(Path(__file__).with_name('cache-lock-fixture.json').read_text())['updated_capacity']
    roots=dict_rows(domain['platform_data']);types=dict_rows(domain['school_type_data']);schools=dict_rows(domain['school_data'])
    require(len(roots)==1 and len(types)==2 and len(schools)==1,'Cache task exact domain row counts')
    root=roots[0];require((root['id'],root['name'],root['base_url'],root['version'])==(1,'Campus Learning Platform','https://campus.example.com',1),'Cache task Platform values')
    for row,expected in zip(types,[(1001,'Primary','PRIMARY',1),(1002,'Secondary','SECONDARY',2)]):
        identity,name,code,order=expected
        require((row['id'],row['name'],row['code'],row['platform'],row['version'])==(identity,name,code,1,1)and Decimal(row['display_order'])==order,'Cache task constant values')
    school=schools[0];require((school['id'],school['platform'],school['school_type'])==(1,1,1001),'Cache task School references')
    require(school['version']==(2 if updated else 1),'Cache task persisted optimistic version')
    for field in ['name','address','established_date','student_capacity']:require(school[field]==fixture[field],'Cache task business field: '+field)
    require(school['active']==int(fixture['active']),'Cache task active flag')
    for row in roots+schools:
        require(type(row['create_time'])is int and row['create_time']>0 and type(row['update_time'])is int and row['update_time']>=row['create_time'],'Cache task millisecond timestamps')
    return actual


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('database',type=Path);parser.add_argument('--updated',action='store_true');args=parser.parse_args()
    try:check(args.database,args.updated)
    except RuntimeError as error:print('CACHE_LOCK_ORACLE '+json.dumps({'status':'FAIL','diagnostic':str(error)}));raise SystemExit(1)
    print('CACHE_LOCK_ORACLE '+json.dumps({'status':'PASS'}))
