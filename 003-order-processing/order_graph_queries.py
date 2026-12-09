"""Read bounded Order graphs and native analytics through current Assist APIs."""
import argparse
import asyncio
import json
from pathlib import Path
from E import E
from Q import Q
from order_app import create_context, require
from order_aggregate_projection import prepare_customer_orders_aggregate


def safe_reads(context):
    return [{'sql':entry.sql,'parameterCount':len(entry.params),'resultCount':entry.result_count,
        'comment':entry.comment,'purpose':entry.purpose,
        'traceChain':[str(node) for node in entry.trace_chain],
        'tracePath':[str(node) for node in entry.trace_path]}
        for entry in context.sql_logs()]


def item_request(limit):
    return (Q.order_items_minimal().select_sku_code().select_quantity().select_line_total_minor()
        .order_by_line_total_minor_descending().order_by_id_ascending().limit(limit)
        .comment('Select bounded Order items by amount with an identity tie-breaker'))


def items_view(order):
    return [{'id':E.order_item(item).id().eval(),'sku':E.order_item(item).sku_code().eval(),
        'quantity':E.order_item(item).quantity().eval(),'amount':E.order_item(item).line_total_minor().eval()}
        for item in order.order_item_list()]


async def deep_graph(context):
    context.enable_select_sql_log()
    orders=(Q.customer_orders_minimal().select_order_number().select_total_minor()
        .order_by_id_ascending().limit(6)
        .select_order_item_list_with(item_request(3))
        .comment('Load the bounded Orders under the installation root'))
    roots=await (Q.commerce_platforms_minimal().select_name().with_id_is(1).limit(1)
        .select_customer_order_list_with(orders)
        .comment('Read Commerce Platform with two explicitly selected relation levels')
        .purpose('Render the small Order graph without guessed or implicit relation loads')
        .execute_for_list(context))
    require(len(roots)==1,'Require one installation root');before=len(context.sql_logs())
    root=roots[0];loaded=root.customer_order_list();require(len(loaded)==5,'Require every fixture Order')
    values=[{'id':E.customer_order(order).id().eval(),'number':E.customer_order(order).order_number().eval(),
        'total':E.customer_order(order).total_minor().eval(),'items':items_view(order)} for order in loaded]
    require([len(v['items']) for v in values]==[2,2,2,0,1],'Deep graph lost child lineage or empty list')
    require(E.commerce_platform(root).customer_order_list().get(3).order_item_list().size().eval()==0,
        'Explicitly selected empty list must remain loaded')
    require(len(context.sql_logs())==before,'Generated expression traversal executed extra SQL')
    for order in values:require(sum(item['amount'] for item in order['items'])==order['total'],'Graph amount mismatch')
    return {'platform':E.commerce_platform(root).name().eval(),'orders':values,'traversalAdditionalSql':0,
        'sql':safe_reads(context)}


async def top_per_parent(context):
    context.enable_select_sql_log()
    rows=await (Q.customer_orders_minimal().select_order_number().order_by_id_ascending().limit(6)
        .select_order_item_list_with(item_request(1).top_n_probe_parent_threshold(0))
        .comment('Read one highest-value item for each bounded fixture Order')
        .purpose('Compare a per-parent preview with a single global item limit').execute_for_list(context))
    actual=[{'orderId':E.customer_order(order).id().eval(),'items':items_view(order)} for order in rows]
    require([len(v['items']) for v in actual]==[1,1,1,0,1],'Nested limit must apply to each parent')
    require([v['items'][0]['id'] for v in actual if v['items']]==[1,3,5,7],'Top item identity/parent mismatch')
    nested_sql=safe_reads(context);context.enable_select_sql_log()
    global_rows=await (item_request(1).comment('Read only one item across the whole fixture')
        .purpose('Show that a global limit is a different business population').execute_for_list(context))
    require([E.order_item(item).id().eval() for item in global_rows]==[1],'Deterministic global tie-breaker')
    return {'perParent':actual,'perParentSql':nested_sql,'globalIds':[1],'globalSql':safe_reads(context),
        'scope':'Explicit threshold zero: actual SQLite partition/window SQL; no other-provider strategy qualification'}


async def n_plus_one(context):
    context.enable_select_sql_log()
    orders=await (Q.customer_orders().order_by_id_ascending().limit(6)
        .comment('Read fixture Orders before the deliberate application lookup loop')
        .purpose('Observe a repeated status lookup pattern for one screen').execute_for_list(context))
    repeated=[]
    for order in orders:
        status=await (Q.order_statuses_minimal().select_name()
            .with_id_is(E.customer_order(order).order_status_id().eval()).limit(1)
            .comment('Load status again inside the deliberate per-Order application loop')
            .purpose('Retain a concrete N plus one diagnostic control').execute_for_one(context))
        require(status is not None,'Require the persisted status')
        # The selected target is typed; its native expression is not an alias accessor.
        repeated.append(E.order_status(status).name().eval())
    loop_sql=safe_reads(context);context.enable_select_sql_log()
    batch=await (Q.customer_orders_minimal().select_order_number().order_by_id_ascending().limit(6)
        .select_order_status_with(Q.order_statuses_minimal().select_name().limit(3).top_n_probe_parent_threshold(0)
            .comment('Select distinct related status details for the bounded screen'))
        .comment('Read the same screen with generated relation selection')
        .purpose('Keep repeated related lookups inside the runtime relation plan').execute_for_list(context))
    names=[E.customer_order(order).order_status().name().eval() for order in batch]
    batch_sql=safe_reads(context)
    count=lambda entries:sum('FROM order_status_data' in entry['sql'] for entry in entries)
    require(repeated==names==['Draft']*5,'Both reads must return the same five status values')
    require(count(loop_sql)==5 and count(batch_sql)==1,
        'Require actual repeated versus batched target SELECTs: '+json.dumps({'loop':loop_sql,'batch':batch_sql},sort_keys=True))
    return {'statusNames':names,'applicationLoopTargetSelects':5,'generatedBatchTargetSelects':1,
        'applicationLoopSql':loop_sql,'generatedBatchSql':batch_sql,
        'scope':'Application-owned repeated forward lookups; not runtime-managed SQLite per-parent TopN probes'}


def statistic_branch(label, filtered=False):
    request=Q.order_items_minimal().order_by_id_ascending().limit(10).comment(label)
    return request.with_quantity_greater_than_or_equal_to(3) if filtered else request


async def relation_statistics(context):
    context.enable_select_sql_log()
    rows=await (Q.customer_orders_minimal().select_order_number().order_by_id_ascending().limit(6)
        .count_order_items_as('line_count')
        .count_order_items_with('large_quantity_count',statistic_branch('Count items with quantity at least three',True))
        .sum_line_total_minor_of_order_items_as('line_sum',statistic_branch('Sum all persisted line amounts'))
        .sum_line_total_minor_of_order_items_as('large_quantity_sum',statistic_branch('Sum only quantity-qualified lines',True))
        .comment('Read related counts and sums without selecting item details')
        .purpose('Show complete related populations with empty and genuine zero controls').execute_for_list(context))
    before=len(context.sql_logs());values=[]
    for order in rows:
        values.append({'orderId':E.customer_order(order).id().eval(),
            **{name:order.get_dynamic_property(name) for name in
               ('line_count','large_quantity_count','line_sum','large_quantity_sum','not_selected')}})
        try:E.customer_order(order).order_item_list().size().eval()
        except Exception as error:require(type(error).__name__=='TeaQLNotLoadedError','Require actual omitted relation diagnostic')
        else:raise RuntimeError('Statistics unexpectedly selected the child collection')
    require(len(context.sql_logs())==before,'Projection/E reads executed additional SQL')
    for row in values[:3]:require((row['line_count'],row['large_quantity_count'],row['line_sum'],row['large_quantity_sum'])==(2,1,3850,1350),'Scoped related statistics changed')
    require((values[3]['line_count'],values[3]['line_sum'])==(0,None),'Empty SUM must be selected null')
    require((values[4]['line_count'],values[4]['line_sum'])==(1,0),'Genuine zero SUM must stay zero')
    require(all(v['not_selected'] is None for v in values),'Missing aliases are not implicit zero')
    return {'orders':values,'projectionAdditionalSql':0,'childrenSelected':False,'sql':safe_reads(context),
        'aliasContract':'Known selected aliases come from the request; None alone cannot distinguish absent alias from selected-null SUM'}


async def grouped_amounts(context):
    context.enable_select_sql_log()
    request=(Q.customer_orders_minimal().with_currency_code_is('USD')
        .group_by_buyer_reference().sum_total_minor_as('amount').count_as('orders')
        .order_by_buyer_reference_ascending().limit(10)
        .comment('Group the USD fixture Orders by buyer before computing SUM and count'))
    rows=await (prepare_customer_orders_aggregate(request)
        .purpose('Summarize a declared currency population without mixing monetary units').execute_for_rows(context))
    native=[dict(row) for row in rows]
    require(native==[{'buyer_reference':'BUYER-A','amount':7700,'orders':2},
        {'buyer_reference':'BUYER-B','amount':3850,'orders':2},{'buyer_reference':'BUYER-C','amount':0,'orders':1}],
        'Aggregate-only native rows must have exactly canonical group key and aggregate aliases: '+json.dumps(native))
    actual=[{'buyer':row['buyer_reference'],'amount':row['amount'],'orders':row['orders']} for row in native]
    require(actual==[{'buyer':'BUYER-A','amount':7700,'orders':2},
        {'buyer':'BUYER-B','amount':3850,'orders':2},{'buyer':'BUYER-C','amount':0,'orders':1}],
        'Business grouped rows must preserve buyer/amount/orders values and numeric zero: '+
        json.dumps({'rows':actual,'sql':safe_reads(context)},sort_keys=True))
    sql=safe_reads(context)
    require(sql[0]['sql'].split(' FROM ',1)[0]==
        'SELECT buyer_reference, SUM(total_minor) AS amount, COUNT(id) AS orders',
        'Aggregate SELECT must not contain arbitrary entity ID/version')
    return {'currency':'USD','rows':actual,'nativeRows':native,'sql':sql}


async def facets(context):
    values=[]
    for buyer,include_all in [('BUYER-A',False),('BUYER-A',True),('NO-SUCH-BUYER',False),('NO-SUCH-BUYER',True)]:
        context.enable_select_sql_log()
        target=(Q.order_statuses_minimal().select_name().select_code().order_by_id_ascending().limit(3)
            .count_as('orders').comment('Count outer Order membership for each status candidate'))
        result=await (Q.customer_orders_minimal().select_order_number().with_buyer_reference_is(buyer)
            .order_by_id_ascending().limit(1).count().facet_by_order_status_as('statuses',target,include_all)
            .comment('Read a one-Order page and its whole-population status Facet')
            .purpose('Distinguish visible page size from Facet membership and zero candidates')
            .execute_for_list(context))
        buckets=[dict(row) for row in result.facet('statuses')]
        pairs=[(row['id'],row['orders']) for row in buckets]
        expected=[(1001,2),(1002,0),(1003,0)] if include_all and buyer=='BUYER-A' else (
            [(1001,0),(1002,0),(1003,0)] if include_all else ([(1001,2)] if buyer=='BUYER-A' else []))
        require(pairs==expected,'Facet must count the complete filtered outer population')
        require(len(result)==(1 if buyer=='BUYER-A' else 0) and result.total_count==(2 if buyer=='BUYER-A' else 0),
            'Visible page and matching total must remain distinct')
        require(all(type(row['orders']) is int for row in buckets),'Missing count aliases are not zero')
        values.append({'buyer':buyer,'includeAll':include_all,'visibleOrderIds':[E.customer_order(row).id().eval() for row in result],
            'total':result.total_count,'buckets':buckets,'sql':safe_reads(context)})
    return {'controls':values}


async def run(options):
    context,service,audit=create_context(options.database);telemetry=context.runtime_telemetry()
    try:
        await context.ensure_schema()
        operations={'deep':deep_graph,'top':top_per_parent,'n-plus-one':n_plus_one,
            'statistics':relation_statistics,'grouped':grouped_amounts,'facets':facets}
        value=await operations[options.phase](context)
    finally:
        try:await service.close()
        finally:await asyncio.to_thread(telemetry.shutdown)
    print('ORDER_GRAPH_QUERY_RESULT '+json.dumps({'status':'PASS','phase':options.phase,'value':value},sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    p.add_argument('--phase',choices=['deep','top','n-plus-one','statistics','grouped','facets'],required=True)
    asyncio.run(run(p.parse_args()))
