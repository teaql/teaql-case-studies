"""Compare list removal, unsaved child deletion intent, and an audited graph save."""
import argparse
import asyncio
import json
from pathlib import Path
from E import E
from Q import Q
from order_app import create_context, load_order, require, safe_mutations, updates


def item_value(item):
    view = E.order_item(item)
    return {"id":view.id().eval(),"sku":view.sku_code().eval(),"version":view.version().eval()}


async def run(options):
    context, service, audit = create_context(options.database);telemetry=context.runtime_telemetry()
    try:
        await context.ensure_schema();order=await load_order(context)
        items=order.order_item_list();target=next(v for v in items if E.order_item(v).sku_code().eval()=="SKU-NOTEBOOK") if options.phase!='restart' else None
        before=item_value(target) if target is not None else None;count=audit.count
        context.enable_mutation_sql_log()
        if options.phase=='remove-only':
            # Native collection removal, without recording any deletion intent.
            items.remove(target)
            require(len(items)==1,"Remove the child from this in-memory list")
            await order.audit_as("Verify list membership alone does not request deletion").save(context)
            require(not context.sql_logs() and audit.count==count,"List removal must not invent a write or audit")
            value={"removedFromMemory":before,"memoryItems":len(items),"mutationSql":0,"committedAudits":0}
        elif options.phase=='mark-only':
            target.mark_for_deletion()
            require(not context.sql_logs() and audit.count==count,"Marking without saving must not persist")
            value={"marked":before,"mutationSql":0,"committedAudits":0}
        elif options.phase=='save-child':
            target.mark_for_deletion()
            await order.audit_as("Remove the abandoned Notebook line through the composed Order graph").save(context)
            evidence=safe_mutations(context)
            require(len(updates(evidence,'order_item_data',1))==1,"The marked child must receive one successful version-guarded UPDATE")
            require(all(not row['sql'].lstrip().upper().startswith('DELETE') for row in evidence),"Never physically delete a row")
            committed=audit.count-count;require(committed>0,"The saved child requires a real committed audit")
            value={"before":before,"mutationEvidence":evidence,"committedAudits":committed}
        else:
            live=[item_value(v) for v in items]
            require(len(live)==1 and live[0]['sku']=='SKU-PEN',"New process must see exactly the remaining live Pen line")
            deleted=await (Q.order_items().deleted_rows_only().with_sku_code_is('SKU-NOTEBOOK').limit(2)
                .comment("Inspect the retained deleted Notebook line in the bounded synthetic fixture")
                .purpose("Verify saved deletion intent preserves the child identity across processes").execute_for_list(context))
            require(len(deleted)==1,"Exactly one child tombstone must be retained")
            tombstone=item_value(deleted[0]);require(tombstone['version']<0,"Retain a negative deleted version")
            value={"liveItems":live,"tombstone":tombstone}
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)
    print('ORDER_CHILD_DELETE_RESULT '+json.dumps({'status':'PASS','phase':options.phase,'value':value},sort_keys=True))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--database',type=Path,required=True)
    p.add_argument('--phase',choices=['remove-only','mark-only','save-child','restart'],required=True)
    asyncio.run(run(p.parse_args()))
