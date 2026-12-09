"""Bounded School predicate groups from the retained source-rendered Assist."""
import argparse
import asyncio
import json
from pathlib import Path
from E import E
from Q import Q
from school_app import create_context, require
from school_directory import safe_sql

from copy import deepcopy
from teaql.core.expr import Expr


def group_schools(left, right, operator):
    if operator == "or":
        group = Expr.new_or(left.query.filter_expr, right.query.filter_expr)
    elif operator == "and":
        group = Expr.new_and(left.query.filter_expr, right.query.filter_expr)
    else:
        raise ValueError("operator must be 'and' or 'or'")
    request = Q.schools_minimal()
    request.query.and_filter(deepcopy(group))
    return request

async def inspect(context, tombstone):
    def a(): return Q.schools_minimal().which_are_not_active()
    def b(): return Q.schools_minimal().with_student_capacity_greater_than_or_equal_to(800)
    def c(): return Q.schools_minimal().with_name_is('Maple School')

    async def observe(request, label):
        context.enable_select_sql_log()
        rows=await (request.select_name().order_by_id_ascending().limit(10).count()
            .comment('Read the bounded synthetic School population for '+label)
            .purpose('Compare explicitly grouped business filters without changing stored data')
            .execute_for_list(context))
        return {'ids':[E.school(row).id().eval() for row in rows],
                'names':[E.school(row).name().eval() for row in rows],
                'total':rows.total_count,'sql':safe_sql(context)}

    left=await observe(group_schools(group_schools(a(),b(),'or'),c(),'and'),'(A OR B) AND C')
    right=await observe(group_schools(a(),group_schools(b(),c(),'and'),'or'),'A OR (B AND C)')
    union=await observe(group_schools(a(),b(),'or'),'A OR B')
    chain=await observe(a().with_student_capacity_greater_than_or_equal_to(800),'A AND B')
    require(left['ids']==[3] and left['total']==1,'Left grouping must select only Maple')
    expected_right=[3] if tombstone else [2,3]
    expected_union=[1,3] if tombstone else [1,2,3]
    require(right['ids']==expected_right and right['total']==len(expected_right),'Right grouping changed meaning')
    require(union['ids']==expected_union and union['total']==len(expected_union),'OR lost the live-row boundary')
    require(chain['ids']==[] and chain['total']==0,'Chained generated predicates must remain AND')
    branch=a();copied=group_schools(branch,b(),'or')
    branch.with_name_is('No such School')
    frozen=await observe(copied,'A OR B after editing the original branch')
    require(frozen['ids']==expected_union,'A later branch edit changed the already-built group')
    context.enable_select_sql_log()
    try:group_schools(a(),b(),'xor')
    except ValueError as error:
        require(not context.sql_logs(),'Invalid operator executed SQL')
        invalid={'type':type(error).__name__,'diagnostic':str(error),'sql':0}
    else:raise RuntimeError('Invalid operator was accepted')
    return {'left':left,'right':right,'union':union,'chained':chain,'copied':frozen,
            'invalidOperator':invalid,'tombstoneControl':tombstone}


async def run(options):
    context,service,audit=create_context(options.database);telemetry=context.runtime_telemetry()
    try:
        await context.ensure_schema()
        value=await inspect(context,options.tombstone_control)
    finally:
        await service.close();await asyncio.to_thread(telemetry.shutdown)
    print('SCHOOL_BOOLEAN_RESULT '+json.dumps({'status':'PASS','value':value},sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    p.add_argument('--tombstone-control',action='store_true')
    asyncio.run(run(p.parse_args()))
