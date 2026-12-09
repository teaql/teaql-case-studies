#!/usr/bin/env python3
"""Verify actual stale School cache/invalidation and local lock process boundaries."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import sys
from regeneration_consumer import consumer
from cache_lock_assist import request
from check_cache_lock_database import check
from verify import CASE,require,sha

SOURCES=['model.xml','school_app.py','school-fixture.json','dependencies.txt','framework-rules-source.json',
    'verify.py','regeneration_consumer.py','school_readiness.py','check_readiness_database.py','check_admissions_database.py',
    'cache-lock-source.json','cache-lock-fixture.json','cache-lock-assist-source.json','cache-lock-assist-candidate.md',
    'cache_lock_recipe.py','school_cache_lock.py','check_cache_lock_database.py','cache_lock_assist.py','verify_cache_lock.py']
PHASES=['create','cache','locks','read']


def verify(options,report,evidence):
    report.update(source_sha256={n:sha(CASE/n)for n in SOURCES},profile_model='model.xml',model_source_sha256=sha(CASE/'model.xml'),profiles=[])
    p={};report['profiles'].append(p)
    try:
        with consumer(options,'cache-lock','model.xml',p,evidence,SOURCES)as(python,run):
            request(options,p,run)
            run('compile',[python,'-m','py_compile',CASE/'school_cache_lock.py',CASE/'cache_lock_recipe.py'])
            database=evidence/'school.sqlite';p.update(cases=[],independent_after={})
            for phase in PHASES:
                output=run(phase,[python,'-O',CASE/'school_cache_lock.py','--database',database,'--phase',phase])
                values=[json.loads(s.removeprefix('CACHE_LOCK_RESULT '))for s in output.splitlines()if s.startswith('CACHE_LOCK_RESULT ')]
                require(len(values)==1,'Exactly one actual parent result');result=values[0]
                require(result['status']=='PASS'and result['cleanup']==['provider-closed','telemetry-stopped'],'Actual native owner cleanup')
                require(result['committed_audits']=={'create':4,'cache':1,'locks':0,'read':0}[phase],'Exact committed business audit boundary')
                actual=check(database,phase!='create');p['independent_after'][phase]=actual;p['cases'].append(result)
                if phase=='cache':
                    require(result['cached_capacity']==800 and result['persisted_capacity']==result['refreshed_capacity']==900,'Actual stale view and confirmed refresh')
                    require(result['cache_key_trusted_scope']and result['other_scope_miss']and result['raw_cross_scope_read_possible']
                        and result['scope_rejections']==['scope','raw-key','bool-id','text-id','missing-trusted-scope'],
                        'Trusted scoped adapter versus ungoverned raw cache; five fail-closed input/setup guards')
                    child=result['child'];require(child['phase']=='child'and child['status']=='PASS'and child['parent_cache_visible']is False and child['same_local_lock_acquired']is True and child['school']['student_capacity']==900 and child['cleanup']==['provider-closed','telemetry-stopped']and child['committed_audits']==0,'Real child process has separate memory and reads the committed update')
                if phase in ['locks','read']:require(actual==p['independent_after']['cache'],'Local locks/fresh read cannot alter full schema, allocator or domain state')
                if phase=='locks':require(result['driver_connections']==result['driver_statements']==0 and result['missing_remote_provider_guard']=='REJECTED'and result['unconfigured_remote_fallback']is True and result['remote_exclusion_qualified']is False,'Zero-SQL local primitives and fail-closed remote guard, no fake distributed claim')
            run('oracle-optimized',[sys.executable,'-O',CASE/'check_cache_lock_database.py',database,'--updated'])
            p['negative_oracles']=[]
            for label,sql,diagnostic in [('capacity','UPDATE school_data SET student_capacity=7 WHERE id=1','Cache task business field: student_capacity'),
                ('constant',"UPDATE school_type_data SET name='Unexpected' WHERE id=1001",'Cache task constant values'),
                ('version','UPDATE school_data SET version=3 WHERE id=1','Cache task persisted optimistic version')]:
                damaged=evidence/('corrupted-'+label+'.sqlite')
                with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True)as source,sqlite3.connect(damaged)as target:source.backup(target)
                with sqlite3.connect(damaged)as target:target.execute(sql)
                output=run('oracle-negative-'+label,[sys.executable,'-O',CASE/'check_cache_lock_database.py',damaged,'--updated'],allowed=(1,))
                controls=[json.loads(s.removeprefix('CACHE_LOCK_ORACLE '))for s in output.splitlines()if s.startswith('CACHE_LOCK_ORACLE ')]
                require(controls==[{'status':'FAIL','diagnostic':diagnostic}],'Precise actual damaged-copy rejection')
                p['negative_oracles'].append(dict(control=label,status='REJECTED',original_exit_code=1,diagnostic=diagnostic,database_sha256=sha(damaged)))
            require(check(database,True)==p['independent_after']['cache'],'Retained original database unchanged by damaged-copy controls')
            require(all(sha(CASE/n)==h for n,h in report['source_sha256'].items()),'No source drift during native qualification')
        p['status']='PASS'
    finally:
        if '_scratch'in p:p['scratch_removed']=not Path(p.pop('_scratch')).exists()
    report.update(status='PASS',native_parent_processes=4,native_child_processes=1,native_processes=5,independent_oracle_processes=4,scope='Published Python0.7.0 immutable wheel / Linux / original School model / SQLite. Trusted-context scoped cache keys/five input or setup rejections versus raw ungoverned process cache; actual audited800->900 update, stale process-memory view, explicit invalidation/refill, positive and unset/nonpositive TTL, native same-process lock contention/ownership/lease/timeout, actual child cache miss and same-name local lock acquisition while parent still holds it. Source-rendered undeployed Assist candidate only, not deployed public help. No remote cache/lock, distributed exclusion/fencing, authentication, other runtime/provider/host or migration qualification.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--report',type=Path,required=True);parser.add_argument('--skill-dir',type=Path);options=parser.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists()or evidence.exists():parser.error('Protect original native receipts')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat()}
    try:verify(options,report,evidence)
    except Exception as error:report.update(error=str(error));print(error,file=sys.stderr)
    finally:
        report['scratch_removed']=bool(report.get('profiles'))and all(p.get('scratch_removed')for p in report['profiles'])
        if not report['scratch_removed']:report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS'else 1
if __name__=='__main__':raise SystemExit(main())
