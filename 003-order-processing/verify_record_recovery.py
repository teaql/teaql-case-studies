#!/usr/bin/env python3
"""Verify a current-public-generator Order record recovery example end to end."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import sys
from public_rust_consumer import consumer
from verify import CASE,sha
from check_database import require


def snapshot(database):
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as connection:
        names={r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require('order_status_data' not in names and 'order_item_data' not in names,'The independent minimal profile must not inherit status/item tables')
        result={}
        for table in ['commerce_platform_data','customer_order_data']:
            cursor=connection.execute('SELECT * FROM '+table+' ORDER BY id');columns=[v[0] for v in cursor.description]
            result[table]=[dict(zip(columns,row)) for row in cursor.fetchall()]
        return result


def verify(options,report,evidence):
    with consumer(options,report,evidence) as (binary,run):
        database=evidence/'record-recovery.sqlite';report['cases']=[];initial=None;deleted=None;recovered=None
        for phase in ['seed','delete','mark-only','recover','restart']:
            output=run(phase,[binary,database,phase]);values=[json.loads(v.removeprefix('ORDER_RUST_RECOVERY_RESULT ')) for v in output.splitlines() if v.startswith('ORDER_RUST_RECOVERY_RESULT ')]
            require(len(values)==1 and values[0]['status']=='PASS','Require one complete native result');report['cases'].append(values[0]);current=snapshot(database)
            require(len(current['commerce_platform_data'])==len(current['customer_order_data'])==1,'Exactly one physical root and Order must remain')
            root=current['commerce_platform_data'][0];row=current['customer_order_data'][0]
            require(set(row)=={'id','order_number','buyer_reference','currency_code','total_minor','order_note','create_time','update_time','version','commerce_platform'},'Check every declared/system Order column')
            if phase=='seed':
                require(root['name']=='Example Order Platform' and root['version']==1,'Initialize the exact trusted root')
                for key,value in {'commerce_platform':root['id'],'order_number':'ORD-RECOVERY-1001','buyer_reference':'BUYER-RECOVERY','currency_code':'USD','total_minor':0,'order_note':'Retain this original Order','version':1}.items():require(row[key]==value,'Independent initial value: '+key)
                require(type(row['id']) is int and row['id']>0 and str(row['id'])==values[0]['value']['id'],'Native identity must match actual storage')
                require(all(type(row[k]) is int and row[k]>0 for k in ['create_time','update_time']),'Actual SQLite timestamp carriers must be positive milliseconds')
                initial=current
            else:
                require(current['commerce_platform_data']==initial['commerce_platform_data'],'Recovery must not alter the trusted root')
                original=initial['customer_order_data'][0]
                for key,value in original.items():
                    if key=='version':require(row[key]==(-2 if phase in ['delete','mark-only'] else 3),'Preserve exact authoritative version lifecycle')
                    elif key=='order_note' and phase in ['recover','restart']:require(row[key]=='Recovered original Order','Persist recovery correction')
                    elif key=='update_time' and phase in ['recover','restart']:require(type(row[key]) is int and row[key]>=value,'Update time must not go backward')
                    else:require(row[key]==value,'Retained Order field changed: '+key)
                if phase=='delete':deleted=current
                elif phase=='mark-only':require(current==deleted,'Recovery intent without save changed storage')
                elif phase=='recover':recovered=current
                else:require(current==recovered,'New process changed the committed recovery')
            report.setdefault('independent_snapshots',{})[phase]=current
        report['database_sha256']=sha(database)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path,required=True);p.add_argument('--skill-dir',type=Path);p.add_argument('--target-dir',type=Path,default=CASE/'.case-runs/rust-target-8.3.0-debug0');options=p.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():p.error('Choose fresh report/evidence paths')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat(),'scope':'Current public generator and Rust 8.3.0 registry packages / Linux / SQLite; independent two-entity Order record model; no full Order status/item graph or other-runtime qualification','commands':[]}
    try:verify(options,report,evidence);report['status']='PASS'
    except (OSError,RuntimeError,ValueError) as error:report['error']=str(error);print(str(error),file=sys.stderr)
    finally:
        if '_scratch' in report:report['scratch_removed']=not Path(report.pop('_scratch')).exists()
        if not report.get('scratch_removed'):report['status']='FAIL'
        report['stable_runtime_dependency_target_retained']=str(options.target_dir.resolve())
        options.report.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'status':report['status'],'report':str(options.report),'scratch_removed':report.get('scratch_removed')}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
