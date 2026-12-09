#!/usr/bin/env python3
"""Run trusted School context/tool policies through real SQLite and owned HTTP."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import sys
from regeneration_consumer import consumer
from check_tool_boundary_database import check
from tool_boundary_assist import request as request_assist
from verify import CASE,require,sha

SOURCES=['model.xml','school_app.py','school-fixture.json','dependencies.txt','framework-rules-source.json',
    'verify.py','regeneration_consumer.py','check_readiness_database.py','check_admissions_database.py',
    'tool_boundary_server.py','school_tool_boundary.py','tool_boundary_assist.py',
    'check_tool_boundary_database.py','verify_tool_boundary.py','school_readiness.py']
PHASES=['create','positive','policy-deny','guards','fail','driver-control']


def verify(options,report,evidence):
    report.update(source_sha256={n:sha(CASE/n) for n in SOURCES},profile_model='model.xml',
        model_source_sha256=sha(CASE/'model.xml'),profiles=[])
    current={};report['profiles'].append(current)
    try:
        with consumer(options,'tool-boundary','model.xml',current,evidence,SOURCES) as (python,run):
            request_assist(options,current,run)
            run('compile',[python,'-m','py_compile',CASE/'school_tool_boundary.py',CASE/'tool_boundary_server.py'])
            database=evidence/'school.sqlite';current.update(cases=[],independent_after={});baseline=None
            for phase in PHASES:
                output=run(phase,[python,'-O',CASE/'school_tool_boundary.py','--database',database,'--phase',phase])
                values=[json.loads(s.removeprefix('TOOL_BOUNDARY_RESULT ')) for s in output.splitlines() if s.startswith('TOOL_BOUNDARY_RESULT ')]
                require(len(values)==1 and values[0]['status']=='PASS','Exactly one actual business/control outcome')
                result=values[0];cleanup=result['cleanup']
                require(cleanup=={'provider_close_calls':1,'telemetry_shutdown_calls':1,
                    'events':['provider-close-start','provider-closed','telemetry-shutdown-start','telemetry-stopped']}
                    and result['server']['owned_server_closed'],'Actual awaited owner cleanup and joined HTTP fixture')
                require(result['committed_audits']==(4 if phase=='create' else 0),'Exact database mutation audit boundary')
                calls=result['server']['calls'];observations=result['transport_observations']
                require(len(calls)==len(observations)=={'create':0,'positive':2,'policy-deny':0,'guards':1,'fail':1,'driver-control':0}[phase],
                    'Actual network I/O counts, not a fake transport')
                if phase=='positive':
                    require(result['outcome']=='confirmed' and result['registry_status']=='registered'
                        and result['native_http_result_type']==result['post_result_type']=='str'
                        and calls==[{'method':'GET','path':'/school','body':None},
                            {'method':'POST','path':'/registration-checks','body':{'school_name':'Riverside Primary School','status':'registered'}}],
                        'Native GET/POST response and actual compact JSON body')
                elif phase=='guards':
                    require(result['outcome']=='guards-rejected' and len(result['rejections'])==11
                        and calls==[{'method':'GET','path':'/failure','body':None}]
                        and result['native_sql_entries']==0,'Eleven guards, no SQL and only intentional HTTP503 call')
                elif phase=='policy-deny':require(result['outcome']=='policy-denied' and result['native_sql_entries']==0,'Real native request-policy rejection before SQL')
                elif phase=='fail':require(result['outcome']=='expected-application-error' and result['error_type']=='BoundaryProbeFailure','Only planned application error is handled')
                elif phase=='driver-control':require(result['outcome']=='bad-readiness-detected'
                    and result['driver_connections']>0 and result['driver_sql_kinds']['ddl']>0,'Same strict gate rejects actual readiness SQL')
                if phase in ['policy-deny','guards']:
                    require(result['driver_connections']==result['driver_statement_count']==0,
                        'Zero SQL means zero actual delegated-driver connections/statements, not only empty retention')
                elif phase in ['positive','fail']:
                    require(result['driver_sql_kinds']['ddl']==result['driver_sql_kinds']['mutations']==0
                        and result['driver_sql_kinds']['selects']>=1,'Actual ordinary driver reads without DDL/mutations')
                actual=check(database)
                if phase=='create':baseline=actual
                else:require(actual==baseline,'Tool/read/policy/input/failure phase changed complete stored state')
                current['cases'].append(result);current['independent_after'][phase]=actual
            run('oracle-optimized',[sys.executable,'-O',CASE/'check_tool_boundary_database.py',database])
            current['negative_oracles']=[]
            for label,sql,diagnostic in [('capacity','UPDATE school_data SET student_capacity=7 WHERE id=1','Readiness business field: student_capacity'),
                ('constant',"UPDATE school_type_data SET name='Unexpected' WHERE id=1001",'Readiness constant values')]:
                damaged=evidence/('corrupted-'+label+'.sqlite')
                with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as source,sqlite3.connect(damaged) as target:source.backup(target)
                with sqlite3.connect(damaged) as target:target.execute(sql)
                output=run('oracle-negative-'+label,[sys.executable,'-O',CASE/'check_tool_boundary_database.py',damaged],allowed=(1,))
                records=[json.loads(s.removeprefix('TOOL_BOUNDARY_ORACLE ')) for s in output.splitlines() if s.startswith('TOOL_BOUNDARY_ORACLE ')]
                require(records==[{'status':'FAIL','diagnostic':diagnostic}],'Precise optimized damaged-copy rejection')
                current['negative_oracles'].append({'control':label,'status':'REJECTED','original_exit_code':1,'diagnostic':diagnostic,'database_sha256':sha(damaged)})
            require(all(sha(CASE/n)==digest for n,digest in report['source_sha256'].items()),'Source drift during verification')
            current['database_sha256']=sha(database)
        current['status']='PASS'
    finally:
        if '_scratch' in current:current['scratch_removed']=not Path(current.pop('_scratch')).exists()
    report.update(status='PASS',native_business_processes=5,native_driver_negative_controls=1,independent_oracle_processes=3,
        scope='Immutable public Python0.7.0 wheel / Linux / original School model / file SQLite / real owned loopback HTTP. Application startup owns context, provider, global query policy and tool policy. No authentication, role/row/tenant authorization, other provider/host/runtime, real remote service or durable message delivery qualification.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--skill-dir',type=Path);options=parser.parse_args();options.report=options.report.resolve();evidence=options.report.with_suffix('.evidence')
    if options.report.exists() or evidence.exists():parser.error('Protect previous native evidence')
    evidence.mkdir(parents=True);report={'status':'FAIL','observed_at':datetime.now(timezone.utc).isoformat()}
    try:verify(options,report,evidence)
    except Exception as error:report.update(status='FAIL',error=str(error));print(error,file=sys.stderr)
    finally:
        report['scratch_removed']=bool(report.get('profiles')) and all(p.get('scratch_removed') for p in report['profiles'])
        if not report['scratch_removed']:report['status']='FAIL'
        options.report.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'status':report['status'],'scratch_removed':report['scratch_removed']}),flush=True)
    return 0 if report['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
