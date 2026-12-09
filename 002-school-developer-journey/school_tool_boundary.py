"""Read a real School through trusted context and an explicitly allowed HTTP tool."""
import argparse
import asyncio
from collections.abc import Mapping, Sequence
from contextlib import asynccontextmanager
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch
import sqlite3
from Q import Q
from teaql.runtime import (ContextTools, HTTP_TOOL, HttpToolProvider,
    ToolDeniedError, ToolError, ToolPolicy, ToolUnavailableError)
from school_app import create_context, create_school, read_school, require
from tool_boundary_server import registry_server
from school_readiness import SQLiteTrace

GOVERNANCE_KEYS = frozenset({'tenant','trusted_tenant','provider','schema_provider',
    'data_service','request_policy','audit_sink','app_audit_sink','hard_limit','continuous_page'})


class BoundaryInputError(ValueError): pass
class BoundaryPolicyDenied(RuntimeError): pass
class BoundaryProbeFailure(RuntimeError): pass


def reject_governance_override(value):
    """Current runtime-custom Assist recipe, used at the application adapter."""
    if isinstance(value, Mapping):
        for key, nested in value.items():
            if key in GOVERNANCE_KEYS:
                raise BoundaryInputError('untrusted governance override: '+key)
            reject_governance_override(nested)
    elif isinstance(value, Sequence) and not isinstance(value,(str,bytes,bytearray)):
        for nested in value: reject_governance_override(nested)


def validate_school_lookup(payload):
    reject_governance_override(payload)
    if not isinstance(payload,dict) or set(payload) != {'school_name'}:
        raise BoundaryInputError('Only school_name is accepted by this adapter')
    name = payload['school_name']
    if not isinstance(name,str) or not name.strip() or len(name)>120:
        raise BoundaryInputError('school_name must be nonblank text up to 120 characters')
    return name


@asynccontextmanager
async def owned_context(database, cleanup):
    context, service, audit = create_context(database)
    telemetry = context.runtime_telemetry()
    context.insert_resource('trusted_tenant','campus-learning')
    cleanup.update(provider_close_calls=0,telemetry_shutdown_calls=0,events=[])
    try: yield context, audit
    finally:
        try:
            cleanup['events'].append('provider-close-start')
            await service.close(); cleanup['provider_close_calls'] += 1
            cleanup['events'].append('provider-closed')
        finally:
            cleanup['events'].append('telemetry-shutdown-start')
            await asyncio.to_thread(telemetry.shutdown); cleanup['telemetry_shutdown_calls'] += 1
            cleanup['events'].append('telemetry-stopped')


def transport_for(origin, observations):
    """Application-owned trusted transport; only its owned registry origin is allowed."""
    async def transport(method, url, body):
        require(url in {origin+'/school',origin+'/registration-checks',origin+'/failure'},
            'This application transport only permits its configured registry fixture')
        require(method in {'GET','POST'}, 'Only registered operations reach transport')
        observations.append({'method':method,'body_type':type(body).__name__})
        def fetch():
            request = Request(url,data=body,method=method,headers={'Content-Type':'application/json'})
            try:
                with urlopen(request,timeout=5) as response: return response.status,response.read()
            except HTTPError as error:
                with error: return error.code,error.read()
        return await asyncio.to_thread(fetch)
    return transport


async def load_school(context, fixture, payload):
    name = validate_school_lookup(payload)
    require(context.require_resource('trusted_tenant') == 'campus-learning', 'Startup owns trusted context state')
    require(name == fixture['name'], 'This bounded case serves its configured School only')
    return await read_school(context,fixture)


def allowed_tools(context, transport):
    return (ContextTools.builder(context).policy(ToolPolicy.allowing(HTTP_TOOL))
        .provider(HttpToolProvider(transport)).build())


def require_no_sql(trace):
    require(trace.connections==0 and not trace.sql,
        'Boundary must stop before any SQLite connection or SQL')


async def run(options, sqlite_trace):
    fixture = json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    result = {'phase':options.phase}; cleanup={}; server_state={}; observations=[]
    with registry_server(fixture,server_state) as (origin,calls):
        try:
            async with owned_context(options.database,cleanup) as (context,audit):
                if options.phase == 'create':
                    await context.ensure_schema(); seeds=audit.count
                    await context.ensure_schema(); require(audit.count == seeds == 3, 'Idempotent startup audits')
                    await create_school(context,fixture)
                    require(audit.count == 4, 'One committed School audit after three seed events')
                    result.update(outcome='created',school=await read_school(context,fixture))
                else:
                    context.enable_all_sql_log()
                    if options.phase == 'driver-control':
                        await context.ensure_schema()
                        try:require_no_sql(sqlite_trace)
                        except RuntimeError as error:
                            require(str(error)=='Boundary must stop before any SQLite connection or SQL'
                                and sqlite_trace.connections>0 and sqlite_trace.kinds()['ddl']>0,
                                'Reject the actual repeated-readiness SQL with the same strict boundary gate')
                            result.update(outcome='bad-readiness-detected',boundary_error=str(error))
                        else:raise RuntimeError('The boundary gate accepted actual readiness SQL')
                    elif options.phase == 'policy-deny':
                        decisions=[]
                        def deny(query):
                            decisions.append('denied-by-trusted-startup-policy')
                            raise BoundaryPolicyDenied('Synthetic configured application policy denied this query')
                        context.with_request_policy(deny)
                        try: await load_school(context,fixture,{'school_name':fixture['name']})
                        except BoundaryPolicyDenied:
                            require(decisions == ['denied-by-trusted-startup-policy'] and not context.sql_logs() and not calls,
                                'Configured native query policy must reject before SQL and external I/O')
                            result.update(outcome='policy-denied',policy_decisions=decisions)
                        else: raise RuntimeError('The configured request policy was bypassed')
                        require_no_sql(sqlite_trace)
                    elif options.phase == 'guards':
                        failures=[]
                        for label,payload in [
                            ('provider',{'school_name':fixture['name'],'provider':'untrusted'}),
                            ('nested-tenant',{'school_name':fixture['name'],'options':[{'trusted_tenant':'other'}]}),
                            ('policy',{'school_name':fixture['name'],'request_policy':{}}),
                            ('actor',{'school_name':fixture['name'],'actor':'untrusted'}),
                            ('tool-grant',{'school_name':fixture['name'],'allowed_tools':['http']}),
                            ('unknown-field',{'school_name':fixture['name'],'other':True}),
                            ('blank-name',{'school_name':' '})]:
                            try: await load_school(context,fixture,payload)
                            except BoundaryInputError as error: failures.append({'case':label,'type':type(error).__name__})
                            else: raise RuntimeError('Untrusted boundary input accepted: '+label)
                        require(not context.sql_logs() and not calls, 'Input guards run before SQL/HTTP')
                        transport=transport_for(origin,observations)
                        try: ContextTools.builder(context).provider(HttpToolProvider(transport)).build().get(HTTP_TOOL)
                        except ToolDeniedError as error: failures.append({'case':'default-tool-policy','type':type(error).__name__})
                        else: raise RuntimeError('External-resource HTTP token must be denied by default')
                        try: ContextTools.builder(context).policy(ToolPolicy.allowing(HTTP_TOOL)).build().get(HTTP_TOOL)
                        except ToolUnavailableError as error: failures.append({'case':'missing-provider','type':type(error).__name__})
                        else: raise RuntimeError('Allowed token without provider must fail')
                        tools=allowed_tools(context,transport); intent=tools.get(HTTP_TOOL).get(origin+'/school')
                        require(not callable(getattr(intent,'execute',None)), 'Intent stage must not expose execute')
                        try: await intent.purpose(' ').execute()
                        except ToolError as error: failures.append({'case':'blank-tool-intent','type':type(error).__name__})
                        else: raise RuntimeError('Blank intent must not execute HTTP')
                        require(not observations and not calls, 'Denied/missing/staged/blank cases perform zero HTTP calls')
                        try: await tools.get(HTTP_TOOL).get(origin+'/failure').purpose('Exercise the synthetic registry failure').execute()
                        except ToolError as error:
                            require(str(error) == 'HTTP tool failed: 503', 'Preserve precise native non-2xx tool failure')
                            failures.append({'case':'non-2xx','type':type(error).__name__,'diagnostic':str(error)})
                        else: raise RuntimeError('HTTP503 must not become an empty success')
                        require_no_sql(sqlite_trace)
                        result.update(outcome='guards-rejected',rejections=failures)
                    else:
                        school=await load_school(context,fixture,{'school_name':fixture['name']})
                        tools=allowed_tools(context,transport_for(origin,observations))
                        body = await (tools.get(HTTP_TOOL).get(origin+'/school')
                            .purpose('Confirm the saved School with the synthetic registry').execute())
                        require(isinstance(body,str), 'Document the native HTTP Tool result as str')
                        registry=json.loads(body)
                        require(registry == {'name':school['name'],'student_capacity':school['student_capacity'],'status':'registered'},
                            'Real registry response must match actual persisted School values')
                        result['native_sql_entries']=len(context.sql_logs())
                        if options.phase == 'fail':
                            require(audit.count == 0, 'The planned application failure follows read-only business work')
                            raise BoundaryProbeFailure('Planned application error after awaited SQL and HTTP')
                        acknowledgement = await (tools.get(HTTP_TOOL).post(origin+'/registration-checks',
                            {'school_name':school['name'],'status':registry['status']})
                            .audit_as('Record the synthetic School registration check').execute())
                        require(isinstance(acknowledgement,str) and json.loads(acknowledgement)=={'status':'accepted'},
                            'Actual POST returns its native str response')
                        result.update(outcome='confirmed',school_name=school['name'],registry_status=registry['status'],
                            native_http_result_type=type(body).__name__,post_result_type=type(acknowledgement).__name__)
                    require(audit.count == 0, 'Tool/read/rejection paths must not claim a database mutation audit')
                result['committed_audits']=audit.count
                result['native_sql_entries']=len(context.sql_logs())
        except BoundaryProbeFailure as error:
            require(options.phase == 'fail','Only the planned application failure is handled')
            result.update(outcome='expected-application-error',error_type=type(error).__name__,committed_audits=0)
    result.update(status='PASS',cleanup=cleanup,server=server_state,transport_observations=observations)
    result.update(driver_connections=sqlite_trace.connections,driver_statement_count=len(sqlite_trace.sql),
        driver_sql_kinds=sqlite_trace.kinds())
    print('TOOL_BOUNDARY_RESULT '+json.dumps(result,sort_keys=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',type=Path,required=True)
    parser.add_argument('--phase',choices=['create','positive','policy-deny','guards','fail','driver-control'],required=True)
    trace=SQLiteTrace()
    with patch('sqlite3.connect',trace.connect):
        asyncio.run(run(parser.parse_args(),trace))
