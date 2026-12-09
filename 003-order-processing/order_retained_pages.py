"""Real retained-ID page lifecycle; no generated library discovery or edits."""
import argparse
import asyncio
import json
from pathlib import Path
import time
from E import E
from Q import Q
from order_app import create_context,seed,require
from order_graph_queries import safe_reads
from retained_store import ObservedIds
from retained_setup import install_customer_order_id_store,retained_customer_order_page

NOTE=json.loads(Path(__file__).with_name('retained-change-fixture.json').read_text())['edited_note']


async def page(context,store,namespace,offset=0,limit=2,ttl=300,max_ids=20,buyer=None):
    context.enable_select_sql_log();start=len(store.events)
    request=(Q.customer_orders_minimal().select_order_number().select_total_minor().select_order_note()
        .with_currency_code_is('USD').order_by_total_minor_ascending().order_by_id_ascending()
        .offset(offset).limit(limit).optimize_pagination_with_id_set_config(namespace,ttl,max_ids))
    if buyer is not None:request=request.with_buyer_reference_is(buyer)
    values=await (request.count().comment('Read one bounded Order page with retained ID membership')
        .purpose('Verify explicit page jumps, cache lifetime and the limits of retained identities')
        .execute_for_list(context))
    retained_count,accuracy=context.id_set_count()
    result={'offset':offset,'ids':[E.customer_order(row).id().eval() for row in values],
        'rows':[{'id':E.customer_order(row).id().eval(),'number':E.customer_order(row).order_number().eval(),
            'amount':E.customer_order(row).total_minor().eval(),'note':E.customer_order(row).order_note().eval(),
            'version':E.customer_order(row).version().eval()} for row in values],
        'total':values.total_count,'plan':context.id_set_plan(),'retainedCount':retained_count,
        'accuracy':accuracy,'storeEvents':store.events[start:],'sql':safe_reads(context)}
    return result


def check_page(value,ids,total,plan):
    require(value['ids']==ids and value['total']==total and value['plan']==plan
        and value['retainedCount']==total and value['accuracy']=='EXACT',
        'Unexpected retained population/plan/accuracy: '+json.dumps(value,sort_keys=True))


async def jumps(context,store):
    values=[]
    for offset,ids in [(0,[4,5]),(4,[3]),(2,[1,2]),(0,[4,5]),(6,[])]:
        value=await page(context,store,'video-order-jumps',offset)
        check_page(value,ids,5,'ID_SET_BUILD' if not values else 'ID_SET_HIT');values.append(value)
    puts=[e for e in store.events if e['operation']=='put']
    require(len(puts)==1 and puts[0]['idCount']==5,'Retain the complete ID set once, not one visible page')
    require(all(not any('COUNT(' in sql['sql'] for sql in v['sql']) for v in values),
        'Exact retained membership should supply the explicitly requested total')
    require(not values[-1]['sql'],'An out-of-range retained hit should not fetch row data')
    return {'pages':values,'storedIdCount':5}


async def expiry(context,store):
    first=await page(context,store,'video-order-expiry',ttl=1);check_page(first,[4,5],5,'ID_SET_BUILD')
    started=time.monotonic();await asyncio.sleep(1.15);elapsed=time.monotonic()-started
    second=await page(context,store,'video-order-expiry',ttl=1);check_page(second,[4,5],5,'ID_SET_BUILD')
    puts=[e for e in store.events if e['operation']=='put']
    require(elapsed>=1.1 and len(puts)==2 and puts[0]['keySha256']==puts[1]['keySha256']
        and puts[1]['expiresAt']>puts[0]['expiresAt'],'Require a real expiry/rebuild under the same key')
    return {'pages':[first,second],'actualSleepSeconds':elapsed,'sameKeyRebuilt':True}


async def capacity(context,store):
    value=await page(context,store,'video-order-capacity',offset=2,max_ids=3)
    require(value['ids']==[1,2] and value['total']==5
        and value['plan']=='ID_SET_FALLBACK_LIMIT_EXCEEDED'
        and value['retainedCount']==4 and value['accuracy']=='LOWER_BOUND',
        'Capacity fallback must retain LOWER_BOUND 4 and exact provider total 5: '+json.dumps(value,sort_keys=True))
    require(not any(e['operation']=='put' for e in store.events),'An overflowing set must not be stored')
    require(any('COUNT(' in sql['sql'] for sql in value['sql']),'Require an actual provider COUNT for the separate total')
    return value


async def scope(context,store):
    values=[]
    for actor,buyer,ids,total,plan in [('reader-a',None,[4,5],5,'ID_SET_BUILD'),
        ('reader-b',None,[4,5],5,'ID_SET_BUILD'),('reader-a',None,[4,5],5,'ID_SET_HIT'),
        ('reader-a','BUYER-A',[1,2],2,'ID_SET_BUILD'),('reader-a',None,[4,5],5,'ID_SET_HIT')]:
        context.with_user_identifier(actor)
        value=await page(context,store,'video-order-scope',buyer=buyer);check_page(value,ids,total,plan)
        values.append({'trustedFixtureActor':actor,'buyer':buyer,'value':value})
    puts=[e for e in store.events if e['operation']=='put']
    require(len(puts)==3 and len({e['keySha256'] for e in puts})==3,'Bind actor and normalized predicate to distinct keys')
    return {'requests':values,'distinctBuiltKeys':3,
        'scope':'Trusted actor cache-key separation only; this is not a tenant permission or authorization test'}


async def empty(context,store):
    first=await page(context,store,'video-order-empty',buyer='NO-SUCH-BUYER');check_page(first,[],0,'ID_SET_BUILD')
    second=await page(context,store,'video-order-empty',buyer='NO-SUCH-BUYER');check_page(second,[],0,'ID_SET_HIT')
    require(not second['sql'],'An empty retained hit must not execute a row fetch')
    return {'pages':[first,second]}


async def guards(context,store):
    values=[]
    for offset,limit,namespace,ttl,max_ids in [(-1,2,'guard',300,20),(True,2,'guard',300,20),
        (0,0,'guard',300,20),(0,10001,'guard',300,20),(0,2,' ',300,20),
        (0,2,'guard',0,20),(0,2,'guard',300,0),(0,2,'guard',True,20)]:
        context.enable_select_sql_log();before=len(store.events)
        try:await retained_customer_order_page(context,offset,limit,namespace,ttl,max_ids)
        except ValueError as error:
            require(not context.sql_logs() and len(store.events)==before,'Invalid helper input reached provider/store')
            values.append({'diagnostic':str(error),'sql':0,'storeCalls':0})
        else:raise RuntimeError('Invalid retained configuration was accepted')
    return {'rejected':values,'scope':'Application-owned Assist helper input validation'}


async def consistency(context,store,audit):
    original=await page(context,store,'video-order-consistency',offset=2);check_page(original,[1,2],5,'ID_SET_BUILD')
    key=store.last_key
    order=await (Q.customer_orders().with_id_is(1).limit(1)
        .comment('Load one existing Order for a real post-retention note edit')
        .purpose('Show that retaining identities does not freeze their payloads').execute_for_one(context))
    require(order is not None,'Require Order 1');before=audit.count
    order.update_order_note(NOTE)
    await order.audit_as('Edit a note after retaining identities; do not invalidate membership implicitly').save(context)
    fixture=json.loads(Path(__file__).with_name('retained-change-fixture.json').read_text())
    await seed(context,fixture);require(audit.count==before+2,'Require two real committed root mutation audits')
    old=await page(context,store,'video-order-consistency',offset=2);check_page(old,[1,2],5,'ID_SET_HIT')
    require(old['rows'][0]['note']==NOTE and old['rows'][0]['version']==2,'Retained IDs must fetch current row values')
    fresh=await page(context,store,'video-order-fresh-membership',offset=2);check_page(fresh,[6,1],6,'ID_SET_BUILD')
    store.invalidate(key)
    invalidated=await page(context,store,'video-order-consistency',offset=2);check_page(invalidated,[6,1],6,'ID_SET_BUILD')
    return {'before':original,'retainedAfterWrites':old,'freshNamespace':fresh,'afterInvalidation':invalidated,
        'committedAudits':2,'limit':'Retained identities preserve membership until rebuild, not row values or revoked permissions'}


async def run(options):
    context,service,audit=create_context(options.database);telemetry=context.runtime_telemetry()
    try:
        await context.ensure_schema();store=ObservedIds();install_customer_order_id_store(context,'reader-a',store)
        functions={'jumps':jumps,'expiry':expiry,'capacity':capacity,'scope':scope,'empty':empty,'guards':guards}
        if options.phase=='consistency':value=await consistency(context,store,audit)
        elif options.phase=='restart':
            value=await page(context,store,'video-order-consistency');check_page(value,[4,5],6,'ID_SET_BUILD')
        else:value=await functions[options.phase](context,store)
    finally:
        try:await service.close()
        finally:await asyncio.to_thread(telemetry.shutdown)
    print('ORDER_RETAINED_RESULT '+json.dumps({'status':'PASS','phase':options.phase,'value':value},sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    p.add_argument('--phase',choices=['jumps','expiry','capacity','scope','empty','guards','consistency','restart'],required=True)
    asyncio.run(run(p.parse_args()))
