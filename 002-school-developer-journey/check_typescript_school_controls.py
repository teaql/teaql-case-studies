#!/usr/bin/env python3
"""Retain damaged copies and require exact Node SQL-oracle failures in both Python modes."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from check_java_school_database import register_decimal
from java_source_support import clean_env, require, run, sha, write_json
CASE=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--native',type=Path,required=True);p.add_argument('--report',type=Path,required=True);o=p.parse_args();o.native=o.native.resolve();o.report=o.report.resolve();evidence=o.report.with_suffix('.evidence')
    if o.report.exists()or evidence.exists():p.error('Preserve prior control evidence')
    evidence.mkdir(parents=True,mode=0o700);report={'status':'FAIL','commands':[],'negative_controls':[]}
    try:
        native=json.loads(o.native.read_text());require(native['status']=='PASS_NATIVE_AND_SQL','Actual full native and independent SQL required')
        database=o.native.with_suffix('.evidence')/'school.sqlite';window=o.native.with_suffix('.evidence')/'time-window-read-after.json'
        original=sha(database);require(original==native['database_sha256'],'Original native database changed')
        for suffix,flags in [('normal',[]),('optimized',['-O'])]:
            run(report,evidence,'positive-'+suffix,[sys.executable,*flags,CASE/'check_typescript_school_database.py',database,'--phase','updated','--time-window',window],CASE,clean_env())
        controls=[
            ('orphan-platform','UPDATE school_data SET platform=999 WHERE id=1','No orphan School references'),
            ('orphan-school-type','UPDATE school_data SET school_type=999 WHERE id=1','No orphan School references'),
            ('orphan-constant','UPDATE school_type_data SET platform=999 WHERE id=1002','No orphan constant Platform references'),
            ('capacity','UPDATE school_data SET student_capacity=801 WHERE id=1','School field: student_capacity'),
            ('cross-platform','UPDATE school_data SET platform=2 WHERE id=2','Exact School identities/owner/constant'),
            ('address',"UPDATE school_data SET address='Wrong address' WHERE id=1",'Exact address'),
            ('version','UPDATE school_data SET version=3 WHERE id=1','Exact optimistic version'),
            ('constant',"UPDATE school_type_data SET display_order='99' WHERE id=1001",'Complete constant rows'),
            ('allocator',"UPDATE teaql_id_space SET current_level=3 WHERE type_name='School'",'Exact observed Node allocator state'),
            ('schema','ALTER TABLE school_data RENAME COLUMN active TO hidden_active','Exact Node schema/nullability: school_data'),
            ('fractional-time','UPDATE school_data SET update_time=1796873784627.5 WHERE id=1','Exact storage class: school_data.update_time'),
            ('time-outside-execution','UPDATE school_data SET create_time=1,update_time=1 WHERE id=2','Timestamp outside actual seed'),
            ('time-regression','UPDATE school_data SET update_time=create_time-1 WHERE id=1','Timestamp outside actual update'),
            ('invalid-bool','UPDATE school_data SET active=2 WHERE id=2','School boolean/date'),
            ('allocator-key',"UPDATE teaql_id_space SET type_name='different_slot' WHERE type_name='SchoolType'",'Exact observed Node allocator state')]
        for name,sql,diagnostic in controls:
            damaged=evidence/('damaged-'+name+'.sqlite')
            with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True))as source:
                with closing(sqlite3.connect(damaged))as target:
                    source.backup(target);register_decimal(target);target.execute(sql);target.commit()
            damaged.chmod(0o600);results=[]
            for suffix,flags in [('normal',[]),('optimized',['-O'])]:
                label=name+'-'+suffix
                args=[sys.executable,*flags,str(CASE/'check_typescript_school_database.py'),str(damaged),'--phase','updated','--time-window',str(window)]
                child=subprocess.run(args,text=True,capture_output=True,timeout=30,env=clean_env())
                for extension,content in [('stdout',child.stdout),('stderr',child.stderr)]:
                    path=evidence/(label+'.'+extension);path.write_text(content);path.chmod(0o600)
                require(child.returncode==1,'Damaged fixture must retain exit1: '+label)
                value=json.loads(next(line.removeprefix('SCHOOL_TYPESCRIPT_SQL ')for line in child.stdout.splitlines()if line.startswith('SCHOOL_TYPESCRIPT_SQL ')))
                require(value['status']=='FAIL'and diagnostic in value['diagnostic'],'Precise semantic rejection required: '+label)
                results.append({'mode':suffix,'original_exit_code':child.returncode,'diagnostic':value['diagnostic'],'stdout_sha256':sha(evidence/(label+'.stdout'))})
            report['negative_controls'].append({'name':name,'database':damaged.name,'database_sha256':sha(damaged),'rejections':results})
        require(sha(database)==original,'Controls changed original database')
        report.update(status='PASS',native_receipt_sha256=sha(o.native),original_database_sha256=original,
            time_window_sha256=sha(window),independent_positive_processes=2,damaged_databases=15,rejected_processes=30,
            scope='Independent read-only SQL positives and retained damaged copies in normal/optimized Python; no additional native/auth/TFP or provider execution.')
    except Exception as error:report['error']=str(error)
    finally:
        write_json(o.report,report);print(json.dumps({k:report.get(k)for k in ['status','error','damaged_databases','rejected_processes']}),flush=True)
    return 0 if report['status']=='PASS'else 1


if __name__=='__main__':sys.exit(main())
