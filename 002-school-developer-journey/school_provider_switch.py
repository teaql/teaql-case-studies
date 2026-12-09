"""Reuse the School business functions with explicitly composed PostgreSQL."""
import argparse
import asyncio
import json
from pathlib import Path
from urllib.parse import quote
from runtime_module import GENERATED_RUNTIME_MODULE
from teaql.provider.postgres import create_postgres_service
from teaql.runtime import UserContext
from school_app import AuditCounter, create_school, read_school, require


async def run(options):
    # This credential-free configuration belongs to the owned loopback fixture.
    settings=json.loads(options.settings.read_text())
    require(set(settings)=={'host','port','user','database'} and settings['host']=='127.0.0.1'
        and isinstance(settings['port'],int) and 0<settings['port']<65536,
        'Use only the trusted owned loopback fixture settings')
    url='postgresql://'+quote(settings['user'],safe='')+'@127.0.0.1:'+str(settings['port'])+'/'+quote(settings['database'],safe='')+'?sslmode=disable'
    context=UserContext.new().install(GENERATED_RUNTIME_MODULE)
    service=create_postgres_service(url);audit=AuditCounter()
    context.insert_resource('dataService',service).with_app_audit_event_sink(audit)
    context.disable_sql_log();telemetry=context.runtime_telemetry()
    fixture=json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    result={'phase':options.phase,'provider':'postgres'};cleanup=[]
    try:
        require(audit.count==0,'Passive assembly cannot emit seed audits')
        if options.phase=='passive':result['outcome']='passive'
        elif options.phase=='create':
            await context.ensure_schema();seeds=audit.count
            await context.ensure_schema();require(audit.count==seeds==3,'Three seeds, no repeat seed audits')
            await create_school(context,fixture)
            require(audit.count==4,'One committed School after three modeled seed events')
            result.update(outcome='created',school=await read_school(context,fixture),seed_audits=seeds)
        else:
            context.enable_all_sql_log()
            result.update(outcome='read',school=await read_school(context,fixture))
            entries=context.sql_logs()
            require(entries and all(e.operation.is_select() for e in entries) and audit.count==0,
                'The ordinary PostgreSQL read must retain actual SELECT evidence and no mutation audit')
            result['sql']=[{'sql':e.sql,'parameter_count':len(e.params),'rows':e.result_count,
                'provider_path':[{'kind':n.kind,'name':n.name} for n in e.trace_path]}for e in entries]
        result['committed_audits']=audit.count
    finally:
        try:await service.close();cleanup.append('provider-closed')
        finally:await asyncio.to_thread(telemetry.shutdown);cleanup.append('telemetry-stopped')
    result.update(status='PASS',cleanup=cleanup)
    print('PROVIDER_SWITCH_RESULT '+json.dumps(result,sort_keys=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--settings',type=Path,required=True)
    parser.add_argument('--provider',choices=['postgres'],required=True)
    parser.add_argument('--phase',choices=['passive','create','read'],required=True)
    asyncio.run(run(parser.parse_args()))
