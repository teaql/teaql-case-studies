"""Explicit School relations, nullable state, exact values and separate identities."""
import argparse
import asyncio
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
from E import E
from Q import Q
from teaql.runtime.i18n import CheckException
from school_app import create_context, require

BUDGET = Decimal('12345.6700001')
CODE = 'CAMPUS-0042'


def not_loaded(operation, field, context):
    before=len(context.sql_logs())
    try:
        operation()
    except Exception as error:
        require(type(error).__name__=='TeaQLNotLoadedError','Require exact NotLoaded error')
        wire=error.to_wire()
        require(field in json.dumps(wire),'Require canonical missing field diagnostic')
        require(len(context.sql_logs())==before,'Expression evaluation must perform no SQL')
        return {'type':type(error).__name__,'wire':wire,'additionalSql':0}
    raise RuntimeError('Unselected field was treated as a loaded value: '+field)


async def platform_with_schools(context):
    child=(Q.schools_minimal().select_name().select_website()
        .order_by_id_ascending().limit(3)
        .comment('Select at most three Schools for the platform value-state lesson'))
    entity=await (Q.platforms_minimal().with_id_is(1)
        .select_school_list_with(child).limit(1)
        .comment('Load one Platform and explicitly select its bounded School relation')
        .purpose('Distinguish an unloaded relation from an observed empty or populated collection')
        .execute_for_one(context))
    require(entity is not None,'The installation Platform must exist')
    return entity


async def inspect_relations(context, expected_size):
    context.enable_select_sql_log()
    partial=await (Q.platforms_minimal().with_id_is(1).limit(1)
        .comment('Load Platform without selecting its reverse School relation')
        .purpose('Keep absence of a selection visible rather than inventing an empty result')
        .execute_for_one(context))
    require(partial is not None,'Require Platform')
    missing=not_loaded(lambda:E.platform(partial).school_list().size().eval(),
                       'school_list',context)
    loaded=await platform_with_schools(context)
    before=len(context.sql_logs());size=E.platform(loaded).school_list().size().eval()
    require(size==expected_size,'Bounded relation returned the wrong observed membership')
    children=list(loaded.school_list())
    require(len(children)==size,'Loaded relation wrapper must retain the same membership')
    require(len(context.sql_logs())==before,'Reading a loaded collection must perform no SQL')
    result={'unselected':missing,'selectedSize':size,'projectionReadAdditionalSql':0}
    if children:
        school=children[0];view=E.school(school)
        result['child']={'id':view.id().eval(),'name':view.name().eval(),
                         'website':view.website().eval()}
    return result


async def current(context):
    rows=await (Q.schools().with_campus_code_is(CODE).order_by_id_ascending().limit(2)
        .comment('Load the complete current School selected by this synthetic campus label')
        .purpose('Retain identity, complete scalar state and original optimistic version for changes')
        .execute_for_list(context))
    require(len(rows)==1,'Require exactly one fixture School; no uniqueness policy inferred')
    return rows[0]


def describe(entity):
    view=E.school(entity);budget=view.annual_budget().eval()
    established=view.established_date().eval();created=view.create_time().eval()
    require(isinstance(budget,Decimal) and budget==BUDGET,'Exact Decimal carrier/value required')
    require(type(established) is date and established==date(1995,9,1),'Calendar date must remain a calendar date')
    require(type(created) is datetime and created.utcoffset()==timedelta(0)
            and created.microsecond%1000==0,'Creation instant must retain UTC and millisecond precision')
    return {'id':view.id().eval(),'code':view.campus_code().eval(),
            'website':view.website().eval(),'budget':str(budget),
            'budgetType':type(budget).__name__,'establishedDate':established.isoformat(),
            'dateType':type(established).__name__,'created':str(created),
            'createdType':type(created).__name__,'version':view.version().eval()}


async def create(context, audit, fixture):
    platform=await (Q.platforms_minimal().with_id_is(1).limit(1)
        .comment('Load the seeded installation Platform')
        .purpose('Associate the synthetic School with its trusted installation')
        .execute_for_one(context))
    require(platform is not None,'Require Platform')
    entity=await (Q.schools().comment('Initialize the School value-state example')
        .purpose('Create one School with an optional website and exact budget')
        .new_entity(context))
    reserved=E.school(entity).id().eval();require(reserved>0,'Creation must reserve a positive identity')
    entity.update_platform(platform);entity.update_school_type_to_primary()
    entity.update_name(fixture['name']);entity.update_address(fixture['address'])
    entity.update_established_date(date.fromisoformat(fixture['established_date']))
    entity.update_student_capacity(fixture['student_capacity']);entity.update_active(fixture['active'])
    entity.update_website(None);entity.update_annual_budget(BUDGET);entity.update_campus_code(CODE)
    before=audit.count
    await entity.audit_as('Create the School with a nullable website and exact budget').save(context)
    require(audit.count==before+1,'Creation must commit exactly one mutation audit')
    loaded=await current(context);value=describe(loaded)
    require(value['id']==reserved and value['code']==CODE and value['website'] is None,
            'Retain allocated identity separately from the supplied business label and nullable value')
    return {'reservedId':reserved,'school':value,'committedAudits':1}


async def inspect(context):
    result=await inspect_relations(context,1)
    partial=await (Q.schools_minimal().with_campus_code_is(CODE).limit(2)
        .comment('Load a minimal School with website deliberately unselected')
        .purpose('Distinguish absent projection state from a selected SQL NULL')
        .execute_for_one(context))
    require(partial is not None,'Require saved School')
    result['unselectedWebsite']=not_loaded(lambda:E.school(partial).website().eval(),'website',context)
    result['unselectedNullFallback']=not_loaded(
        lambda:E.school(partial).website().or_if_null('fallback'),'website',context)
    complete=await current(context);view=E.school(complete)
    require(view.website().eval() is None and view.website().or_if_null('fallback')=='fallback',
            'Explicitly selected NULL has a null-only fallback')
    root=(Q.platforms_minimal().select_name().with_id_is(1).limit(1)
          .comment('Select the installation label for one School forward reference'))
    forward=await (Q.schools_minimal().with_campus_code_is(CODE).select_platform_with(root).limit(2)
        .comment('Load the School forward Platform reference explicitly')
        .purpose('Verify modeled forward and reverse references without implicit fetching')
        .execute_for_one(context))
    before=len(context.sql_logs())
    result['forwardPlatformName']=E.school(forward).platform().name().eval()
    require(len(context.sql_logs())==before,'Forward expression traversal must perform no SQL')
    result['forwardReadAdditionalSql']=0
    result['school']=describe(complete)
    return result


async def edit(context,audit,website):
    entity=await current(context);before=describe(entity);count=audit.count
    context.enable_mutation_sql_log();entity.update_website(website)
    await entity.audit_as('Record the deliberate optional website value without changing identity').save(context)
    mutations=[{'sql':e.sql,'affectedRows':e.affected_rows,'parameterCount':len(e.params)}
               for e in context.sql_logs() if e.affected_rows is not None]
    require(len(mutations)==1 and mutations[0]['affectedRows']==1
            and 'WHERE id = ? AND version = ?' in mutations[0]['sql'],
            'Require one actual version-guarded update')
    after=describe(await current(context));require(after['id']==before['id'] and after['code']==CODE
        and after['version']==before['version']+1 and after['website']==website,
        'Only the intended optional value and version may advance')
    require(audit.count==count+1,'Require one actual committed audit')
    return {'before':before,'school':after,'mutations':mutations,'committedAudits':1}


async def reject_required(context,audit):
    entity=await current(context);before=describe(entity);count=audit.count
    context.enable_mutation_sql_log();entity.update_name(None)
    try:
        await entity.audit_as('Reject a missing required School name while preserving optionality').save(context)
    except CheckException as error:
        require(any(v.rule_id=='required' and 'name' in v.location.model_path for v in error.violations),
                'Require the generated required-name rule at the actual field')
        require(not context.sql_logs() and audit.count==count,'Reject before mutation SQL and audit')
        require(describe(await current(context))==before,'Rejected edit changed stored state')
        return {'type':type(error).__name__,'wire':[v.to_wire() for v in error.violations],
                'mutationSql':0,'committedAudits':0,'school':before}
    raise RuntimeError('Missing required name was accepted')


async def run(options):
    context,service,audit=create_context(options.database);telemetry=context.runtime_telemetry()
    fixture=json.loads(Path(__file__).with_name('school-fixture.json').read_text())
    try:
        await context.ensure_schema()
        if options.phase=='empty':value=await inspect_relations(context,0)
        elif options.phase=='create':value=await create(context,audit,fixture)
        elif options.phase=='inspect':value=await inspect(context)
        elif options.phase=='empty-string':value=await edit(context,audit,'')
        elif options.phase=='clear':value=await edit(context,audit,None)
        elif options.phase=='required':value=await reject_required(context,audit)
        else:value=describe(await current(context))
    finally:
        await service.close();await asyncio.to_thread(telemetry.shutdown)
    print('SCHOOL_VALUE_STATES_RESULT '+json.dumps({'status':'PASS','phase':options.phase,'value':value},sort_keys=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',type=Path,required=True)
    parser.add_argument('--phase',choices=['empty','create','inspect','empty-string','clear','required','restart'],required=True)
    asyncio.run(run(parser.parse_args()))
