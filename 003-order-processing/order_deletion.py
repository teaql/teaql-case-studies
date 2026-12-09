"""Audited soft-deletion intent for a loaded Order; no physical delete or recovery."""
import argparse
import asyncio
import json
from pathlib import Path
from E import E
from Q import Q
from teaql.core.request_intent import RequestIntentError
from order_app import create_context, require, safe_mutations, updates

NUMBER = "ORD-2026-1001"


async def lookup(context, number=NUMBER, deleted=False):
    query = Q.customer_orders()
    if deleted:
        query = query.deleted_rows_only()
    rows = await (query.with_order_number_is(number).limit(2)
        .comment("Load the current Order in the explicit live or deleted population")
        .purpose("Preserve identity and original optimistic version for deletion verification")
        .execute_for_list(context))
    require(len(rows) <= 1, "Order number must identify at most one current row")
    return rows[0] if rows else None


def describe(order):
    if order is None:
        return None
    view = E.customer_order(order)
    return {"id":view.id().eval(), "number":view.order_number().eval(),
            "note":view.order_note().eval(), "version":view.version().eval()}


async def delete_order(context, number=NUMBER):
    order = await lookup(context, number)
    if order is None:
        return False
    await (order.mark_for_deletion()
        .audit_as("Remove the abandoned synthetic Order while retaining its identity")
        .save(context))
    return True


async def exercise(context, audit):
    before = describe(await lookup(context));stale = await lookup(context)
    require(before is not None and before["version"] > 0, "Start with a live Order")
    pending = await lookup(context);count = audit.count
    context.enable_mutation_sql_log();pending.mark_for_deletion()
    require(not context.sql_logs() and audit.count == count, "Marking intent alone must not write or audit")
    require(describe(await lookup(context)) == before, "Unsaved deletion intent must not hide the stored Order")
    try:
        await pending.audit_as(" ").save(context)
    except RequestIntentError as error:
        require(str(error).startswith("REQUEST_COMMENT_REQUIRED:"), "Require the precise missing-audit rejection")
        blank = {"type":type(error).__name__, "diagnostic":str(error)}
        require(not context.sql_logs() and audit.count == count, "Blank audit must reject before SQL")
    else:
        raise RuntimeError("Blank deletion audit was accepted")
    require(await delete_order(context), "The current Order must be found")
    require(audit.count == count + 1, "One successful deletion must emit one actual committed audit")
    successful_sql = safe_mutations(context)
    require(len(updates(successful_sql, "customer_order_data", 1)) == 1, "Deletion must update the current versioned row")
    require(all(not entry["sql"].lstrip().upper().startswith("DELETE") for entry in successful_sql), "Never issue physical-delete SQL")
    require(await lookup(context) is None, "Normal queries must hide the tombstone")
    tombstone = describe(await lookup(context, deleted=True))
    require(tombstone is not None and tombstone["id"] == before["id"] and tombstone["version"] < 0,
            "Deleted population must retain the same identity with a negative version")
    require(tombstone["number"] == before["number"] and tombstone["note"] == before["note"], "Keep business values")
    stale.update_order_note("Stale live copy must not resurrect the deleted Order")
    count = audit.count;context.enable_mutation_sql_log()
    try:
        await stale.audit_as("Reject stale live work after the deletion committed").save(context)
    except Exception as error:
        evidence = safe_mutations(context)
        require(len(updates(evidence, "customer_order_data", 0)) == 1,
                "Require actual zero-row version SQL, not an unrelated exception")
        require(audit.count == count, "Stale work must emit no committed audit")
        conflict = {"type":type(error).__name__, "diagnostic":str(error), "mutationEvidence":evidence}
    else:
        raise RuntimeError("Stale update resurrected a deleted row")
    require(describe(await lookup(context, deleted=True)) == tombstone, "Failed stale write changed the tombstone")
    require(not await delete_order(context), "Already deleted live lookup must return false")
    require(not await delete_order(context, "ORD-NOT-PRESENT"), "Absent live Order must return false")
    return {"before":before, "tombstone":tombstone, "blankAudit":blank,
            "markOnlyMutationSql":0, "successfulDeletionAudits":1,
            "successfulMutationEvidence":successful_sql, "staleRejected":conflict,
            "alreadyDeletedFalse":True, "notFoundFalse":True}


async def run(options):
    context, service, audit = create_context(options.database);telemetry = context.runtime_telemetry()
    try:
        await context.ensure_schema()
        if options.phase == "delete":
            value = await exercise(context, audit)
        else:
            require(await lookup(context) is None, "New process live query must still hide the deleted Order")
            value = describe(await lookup(context, deleted=True))
            require(value is not None and value["version"] < 0, "New process must retain the tombstone")
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)
    print("ORDER_DELETION_RESULT " + json.dumps({"status":"PASS","phase":options.phase,"value":value},sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--phase",choices=["delete","restart"],required=True)
    asyncio.run(run(parser.parse_args()))
