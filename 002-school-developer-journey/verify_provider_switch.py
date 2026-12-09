#!/usr/bin/env python3
"""Qualify a real PostgreSQL path independently of the established SQLite task."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
from regeneration_consumer import consumer
from provider_postgres_fixture import postgres,query,snapshot,DATABASE
from check_provider_database import check
from verify import CASE,require,sha

SOURCES=['model.xml','model-postgres.xml','school_app.py','school-fixture.json','dependencies.txt',
    'framework-rules-source.json','provider-switch-source.json','provider-time-fixture.json','verify.py','regeneration_consumer.py','school_provider_switch.py',
    'provider_postgres_fixture.py','check_provider_database.py','verify_provider_switch.py']


def verify(options,report,evidence):
    report.update(source_sha256={n:sha(CASE/n) for n in SOURCES},profile_model='model-postgres.xml',
        model_source_sha256=sha(CASE/'model-postgres.xml'),profiles=[])
    current={};report['profiles'].append(current)
    from check_provider_database import postgres_instant
    fixture=json.loads((CASE/'provider-time-fixture.json').read_text());controls=[]
    for text in fixture['accepted']:
        postgres_instant(text);controls.append({'value':text,'status':'ACCEPTED'})
    for text in fixture['rejected']:
        try:postgres_instant(text)
        except RuntimeError:controls.append({'value':text,'status':'REJECTED'})
        else:raise RuntimeError('Unsupported timestamp accepted by independent oracle')
    report['timestamp_parser_controls']=controls
    try:
        with consumer(options,'provider-postgres','model-postgres.xml',current,evidence,SOURCES) as (python,run):
            run('compile',[python,'-m','py_compile',CASE/'school_provider_switch.py'])
            with postgres(run,current,evidence,current['_scratch']) as (container,settings):
                require(snapshot(container)['schema']==[],'Fresh owned PostgreSQL public schema before application assembly')
                current.update(cases=[],independent_after={})
                for phase in ['passive','create','read']:
                    output=run(phase,[python,'-O',CASE/'school_provider_switch.py','--settings',settings,'--provider','postgres','--phase',phase])
                    values=[json.loads(s.removeprefix('PROVIDER_SWITCH_RESULT ')) for s in output.splitlines() if s.startswith('PROVIDER_SWITCH_RESULT ')]
                    require(len(values)==1 and values[0]['status']=='PASS' and values[0]['cleanup']==['provider-closed','telemetry-stopped'],
                        'Actual PostgreSQL business result and awaited owner cleanup')
                    actual=snapshot(container)
                    (evidence/('state-'+phase+'.json')).write_text(json.dumps(actual,indent=2)+'\n')
                    if phase=='passive':require(actual=={'schema':[],'tables':{}},'Passive generated module/provider setup must not reconcile schema')
                    else:
                        require(check(container)==actual,'Independent complete PostgreSQL model values')
                        if phase=='read':require(actual==current['independent_after']['create'],'Ordinary read cannot change schema, allocator or business values')
                    current['cases'].append(values[0]);current['independent_after'][phase]=actual
                output=run('unregistered-provider',[python,'-O',CASE/'school_provider_switch.py','--settings',settings,'--provider','unregistered','--phase','read'],allowed=(2,))
                require("invalid choice: 'unregistered'" in (evidence/'provider-postgres-unregistered-provider.log').read_text(),'Exact trusted startup provider-choice rejection')
                require(snapshot(container)==current['independent_after']['create'],'Invalid provider selection changed stored data')
                run('oracle-optimized',[sys.executable,'-O',CASE/'check_provider_database.py','--container',container])
                current['negative_oracles']=[]
                for label,sql,expected in [('capacity','UPDATE school_data SET student_capacity=7 WHERE id=1','PostgreSQL business field: student_capacity'),
                    ('constant',"UPDATE school_type_data SET name='Unexpected' WHERE id=1001",'PostgreSQL constant fields'),
                    ('timestamp',"UPDATE school_data SET update_time=update_time+interval '1 microsecond' WHERE id=1",'PostgreSQL TIMESTAMPTZ millisecond instants')]:
                    name='corrupted_'+label
                    query(container,'postgres','CREATE DATABASE '+name+' WITH TEMPLATE '+DATABASE)
                    query(container,name,sql)
                    output=run('oracle-negative-'+label,[sys.executable,'-O',CASE/'check_provider_database.py','--container',container,'--database',name],allowed=(1,))
                    records=[json.loads(s.removeprefix('PROVIDER_ORACLE ')) for s in output.splitlines() if s.startswith('PROVIDER_ORACLE ')]
                    require(records==[{'status':'FAIL','diagnostic':expected}],'Precise real copied-PostgreSQL rejection')
                    current['negative_oracles'].append({'control':label,'status':'REJECTED','original_exit_code':1,'diagnostic':expected,'retained_database':name})
                require(snapshot(container)==current['independent_after']['create'],'Damaged-copy controls must preserve the original PostgreSQL database')
            require(current['owned_postgres_removed'] and current['database_directory_retained'],'Owned server removal must retain databases')
            require(all(sha(CASE/n)==digest for n,digest in report['source_sha256'].items()),'Source changed during provider qualification')
        current['status']='PASS'
    finally:
        if '_scratch' in current:current['scratch_removed']=not Path(current.pop('_scratch')).exists()
    report.update(status='PASS',native_business_processes=3,startup_choice_guard_processes=1,independent_oracle_processes=4,
        scope='Public Python0.7.0 / Linux / immutable PostgreSQL16 image / fresh model1.0.6 database. Same School business functions; passive assembly, audited create, new-process bounded read. Loopback trust-auth fixture, no TLS/production authentication, provider parity, migration, other runtime, exporter or deployment qualification.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--skill-dir',type=Path);options=parser.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():parser.error('Protect original provider evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat()}
    try:verify(options,report,evidence)
    except Exception as error:report.update(status='FAIL',error=str(error));print(error,file=sys.stderr)
    finally:
        report['scratch_removed']=bool(report.get('profiles')) and all(p.get('scratch_removed') for p in report['profiles'])
        if not report['scratch_removed']:report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
