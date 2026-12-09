"""Typed bounded School directory reads; application allowlist and live offset pages."""
import argparse
import asyncio
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
from E import E
from Q import Q
from school_app import create_context, require
from school_value_states import not_loaded


async def create_school(context,audit,fixture):
    platform=await (Q.platforms_minimal().with_id_is(1).limit(1)
        .comment('Load installation Platform for the synthetic directory fixture')
        .purpose('Associate each School with its trusted application installation')
        .execute_for_one(context))
    require(platform is not None,'Require Platform')
    school=await (Q.schools().comment('Initialize a synthetic directory School')
        .purpose('Populate a small real directory for query verification').new_entity(context))
    school.update_platform(platform);school.update_school_type_to_primary()
    school.update_name(fixture['name']);school.update_address(fixture['address'])
    school.update_established_date(date.fromisoformat(fixture['established_date']))
    school.update_student_capacity(fixture['student_capacity']);school.update_active(fixture['active'])
    school.update_website(fixture['website']);school.update_annual_budget(Decimal(fixture['annual_budget']))
    school.update_campus_code(fixture['campus_code']);before=audit.count
    await school.audit_as('Create one synthetic School for the bounded directory exercise').save(context)
    require(audit.count==before+1,'Each fixture save must commit exactly one audit')
    return E.school(school).id().eval()


def page_request(offset,limit):
    if type(offset) is not int or type(limit) is not int or offset<0 or not 1<=limit<=10000:
        raise ValueError('invalid page bounds')
    return (Q.schools_minimal().select_name().select_student_capacity()
        .order_by_student_capacity_ascending().order_by_id_ascending()
        .offset(offset).limit(limit))


def allowed_request(payload):
    if type(payload) is not dict or set(payload)-{'active','minimum_capacity'}:
        raise ValueError('unknown directory filter')
    if 'active' in payload and type(payload['active']) is not bool:
        raise ValueError('active must be a boolean')
    if 'minimum_capacity' in payload and (type(payload['minimum_capacity']) is not int
            or not 0<=payload['minimum_capacity']<=100000):
        raise ValueError('minimum_capacity must be a bounded integer')
    request=page_request(0,2)
    if 'active' in payload:
        request=request.which_are_active() if payload['active'] else request.which_are_not_active()
    if 'minimum_capacity' in payload:
        request=request.with_student_capacity_greater_than_or_equal_to(payload['minimum_capacity'])
    return request


def safe_sql(context):
    return [{'sql':e.sql,'resultCount':e.result_count,'parameterCount':len(e.params)}
            for e in context.sql_logs()]


def view(rows):
    return [{'id':E.school(v).id().eval(),'name':E.school(v).name().eval(),
             'capacity':E.school(v).student_capacity().eval()} for v in rows]


async def inspect(context):
    context.enable_select_sql_log()
    typed=await (page_request(0,10).with_student_capacity_greater_than_or_equal_to(800)
        .comment('Filter the small School directory through its generated capacity predicate')
        .purpose('Return only Schools meeting the requested capacity threshold').execute_for_list(context))
    require([v['id'] for v in view(typed)]==[1,3],'Typed capacity predicate must retain the correct population')
    page=await (page_request(0,2).which_are_active().count()
        .comment('Read the first stable active School page with its exact filtered count')
        .purpose('Show visible rows and total membership from the same active population')
        .execute_for_list(context))
    require([v['id'] for v in view(page)]==[4,1] and page.total_count==3,
            'Page length and filtered total must remain distinct')
    count_sql=safe_sql(context);context.enable_select_sql_log()
    allowed=await (allowed_request({'active':True,'minimum_capacity':400}).count()
        .comment('Apply validated application filters to the generated School request')
        .purpose('Accept a small filter vocabulary without reflecting arbitrary input')
        .execute_for_list(context))
    require([v['id'] for v in view(allowed)]==[4,1] and allowed.total_count==3,'Allowlisted typed filters changed meaning')
    invalid=[{'merchant_id':7},{'context':{}},{'sort':'raw_sql'},{'minimum_capacity':True},
             {'minimum_capacity':-1},{'minimum_capacity':100001},{'active':'true'}]
    rejected=[]
    for payload in invalid:
        context.enable_select_sql_log()
        try:allowed_request(payload)
        except ValueError as error:
            require(not context.sql_logs(),'Invalid input must reject before execution')
            rejected.append({'input':payload,'type':type(error).__name__,'diagnostic':str(error),'sql':0})
        else:raise RuntimeError('Unknown or invalid directory input was accepted')
    invalid_bounds=[]
    for offset,limit in [(-1,2),(0,0),(0,10001),(True,2)]:
        try:page_request(offset,limit)
        except ValueError:
            require(not context.sql_logs(),'Invalid bounds must reject before execution')
            invalid_bounds.append({'offset':offset,'limit':limit,'sql':0})
        else:raise RuntimeError('Invalid page bounds were accepted')
    projected=await (Q.schools_minimal().select_name().with_id_is(1).limit(1)
        .comment('Select only the School name for a focused response')
        .purpose('Preserve the difference between requested fields and unselected details')
        .execute_for_one(context))
    require(projected is not None,'Require fixture School')
    missing=not_loaded(lambda:E.school(projected).address().eval(),'address',context)
    first=await (page_request(0,2).comment('Read the first live offset directory page')
        .purpose('Retain an observed page before another process inserts a preceding row')
        .execute_for_list(context))
    require([v['id'] for v in view(first)]==[2,4],'Tie-break School IDs after capacity ordering')
    return {'typed':view(typed),'activePage':view(page),'activeTotal':page.total_count,
            'countSql':count_sql,'allowlisted':view(allowed),'allowlistedTotal':allowed.total_count,
            'rejected':rejected,'invalidBounds':invalid_bounds,
            'projection':{'id':E.school(projected).id().eval(),'name':E.school(projected).name().eval(),
                          'unselectedAddress':missing},'offsetFirst':view(first)}


async def after_insert(context):
    page=await (page_request(2,2).count().comment('Read the next offset after another process inserted a preceding School')
        .purpose('Show the consistency limit of a live offset directory rather than promise a snapshot')
        .execute_for_list(context))
    actual=view(page);require([v['id'] for v in actual]==[4,1] and page.total_count==5,
                             'The inserted leading row must move the next offset population')
    return {'offsetNext':actual,'currentTotal':page.total_count,
            'retainedEarlierPageIds':[2,4],'duplicateAcrossPages':[v['id'] for v in actual if v['id'] in [2,4]]}


async def run(options):
    fixture=json.loads(Path(__file__).with_name('directory-fixture.json').read_text())
    context,service,audit=create_context(options.database);telemetry=context.runtime_telemetry()
    try:
        await context.ensure_schema()
        if options.phase=='seed':value={'createdIds':[await create_school(context,audit,row) for row in fixture['initial']]}
        elif options.phase=='inspect':value=await inspect(context)
        elif options.phase=='insert':value={'createdId':await create_school(context,audit,fixture['between_pages'])}
        else:value=await after_insert(context)
    finally:
        await service.close();await asyncio.to_thread(telemetry.shutdown)
    print('SCHOOL_DIRECTORY_RESULT '+json.dumps({'status':'PASS','phase':options.phase,'value':value},sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    p.add_argument('--phase',choices=['seed','inspect','insert','after'],required=True)
    asyncio.run(run(p.parse_args()))
