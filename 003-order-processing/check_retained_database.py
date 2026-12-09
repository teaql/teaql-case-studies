"""Independent read-only four-table oracle; no generated-domain imports."""
import argparse
import json
from pathlib import Path
import sqlite3


def require(ok,message):
    if not ok:raise RuntimeError(message)


def snapshot(database):
    with sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True) as connection:
        require(connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity')
        require(not connection.execute('PRAGMA foreign_key_check').fetchall(),'Foreign-key violation')
        return {table:{'columns':[row[1] for row in connection.execute('PRAGMA table_info('+table+')')],
            'rows':[list(row) for row in connection.execute('SELECT * FROM '+table+' ORDER BY id')]}
            for table in ['commerce_platform_data','order_status_data','customer_order_data','order_item_data']}


def check(database,baseline,fixture,changed=False):
    actual=snapshot(database)
    if not changed:
        require(actual==baseline,'Read/rejected input changed the complete stored graph')
        return actual
    for table in baseline:
        require(actual[table]['columns']==baseline[table]['columns'],'Schema columns changed: '+table)
        if table!='customer_order_data':
            require(actual[table]==baseline[table],'Unrelated domain table changed: '+table)
            continue
        columns=baseline[table]['columns'];old=[dict(zip(columns,row)) for row in baseline[table]['rows']]
        new=[dict(zip(columns,row)) for row in actual[table]['rows']]
        require(len(new)==len(old)+1,'Require exactly one inserted Order')
        for before,after in zip(old,new[:len(old)]):
            require(before['id']==after['id'],'Changed existing Order identity')
            for field in columns:
                if before['id']==1 and field=='order_note':require(after[field]==fixture['edited_note'],'Retained updated note mismatch')
                elif before['id']==1 and field=='version':require(after[field]==before[field]+1,'Retained edited version mismatch')
                elif before['id']==1 and field=='update_time':require(after[field]>=before[field],'Retained edit timestamp moved backward')
                else:require(after[field]==before[field],'Unexpected existing Order change: '+field)
        added=new[-1];data=fixture['orders'][0]
        wanted={name:data[name] for name in ['order_number','buyer_reference','currency_code','total_minor','order_note']}
        wanted.update(id=6,commerce_platform=1,order_status=1001,version=1)
        require(set(added)==set(wanted)|{'create_time','update_time'},'Check every inserted Order column')
        require(all(added[name]==value for name,value in wanted.items()),'Inserted Order value mismatch')
        require(type(added['create_time']) is int and added['create_time']>=old[0]['create_time']
            and added['update_time']>=added['create_time'],'Inserted Order millisecond instants')
    return actual


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('database',type=Path)
    p.add_argument('--baseline',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True)
    p.add_argument('--changed',action='store_true');options=p.parse_args()
    check(options.database,json.loads(options.baseline.read_text()),json.loads(options.fixture.read_text()),options.changed)
    print('PASS independent complete retained-page database oracle')
