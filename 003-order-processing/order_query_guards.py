"""Reject invalid query intent/stage/arity before any provider SELECT."""
import argparse
import asyncio
import json
from pathlib import Path
from Q import Q
from order_app import create_context, require


async def run(options):
    context,service,audit=create_context(options.database);telemetry=context.runtime_telemetry()
    values=[]
    try:
        await context.ensure_schema()
        cases=[
            ('blank-comment','RequestIntentError',lambda:(Q.customer_orders_minimal().limit(1)
                .comment(' ').purpose('Reject a query lacking its concrete operation description')
                .execute_for_list(context))),
            ('blank-purpose','RequestIntentError',lambda:(Q.customer_orders_minimal().limit(1)
                .comment('Reject a query lacking its business purpose').purpose(' ')
                .execute_for_list(context))),
            ('premature-execute','AttributeError',lambda:Q.customer_orders_minimal().execute_for_list(context)),
            ('extra-execution-argument','TypeError',lambda:(Q.customer_orders_minimal().limit(1)
                .comment('Reject an extra provider execution argument').purpose('Keep dependency assembly in trusted context')
                .execute_for_list(context,service))),
        ]
        for name,error_type,operation in cases:
            context.enable_select_sql_log()
            try:await operation()
            except Exception as error:
                require(type(error).__name__==error_type,'Unexpected query rejection: '+name+': '+str(error))
                require(not context.sql_logs(),'Invalid query reached provider SELECT: '+name)
                values.append({'case':name,'type':error_type,'diagnostic':str(error),'selects':0})
            else:raise RuntimeError('Invalid query was accepted: '+name)
    finally:
        try:await service.close()
        finally:await asyncio.to_thread(telemetry.shutdown)
    print('ORDER_QUERY_GUARDS_RESULT '+json.dumps({'status':'PASS','cases':values},sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    asyncio.run(run(p.parse_args()))
