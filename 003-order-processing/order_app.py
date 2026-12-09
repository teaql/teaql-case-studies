"""Owned Order graph task, discovered through current model-aware Assist."""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
import re
from E import E
from Q import Q
from runtime_module import GENERATED_RUNTIME_MODULE
from teaql.provider.sqlite import create_sqlite_service
from teaql.runtime import UserContext


def require(value, message):
    if not value:
        raise RuntimeError(message)


class InvalidQuantity(ValueError):
    pass


class AuditCounter:
    def __init__(self):
        self.count = 0

    async def on_safe_event(self, context, event):
        self.count += 1


def create_context(database):
    context = UserContext.new().install(GENERATED_RUNTIME_MODULE)
    service = create_sqlite_service(str(database))
    audit = AuditCounter()
    context.insert_resource("dataService", service).with_app_audit_event_sink(audit)
    context.disable_sql_log()
    return context, service, audit


async def load_order(context, number="ORD-2026-1001"):
    rows = await (Q.customer_orders().with_order_number_is(number)
        .select_order_item_list_with(Q.order_items().order_by_sku_code_ascending().order_by_id_ascending().limit(101))
        .limit(2).comment("Load one complete Order and its bounded current items")
        .purpose("Validate complete state before an audited Order edit").execute_for_list(context))
    require(len(rows) == 1, "Exactly one business Order must be present")
    require(len(rows[0].order_item_list()) <= 100, "Refuse to total a truncated item population")
    return rows[0]


async def graph(context):
    orders = await (Q.customer_orders().order_by_order_number_ascending().order_by_id_ascending().limit(10)
        .select_order_item_list_with(Q.order_items().order_by_sku_code_ascending().order_by_id_ascending().limit(101))
        .comment("Read the bounded Order fixture with explicitly selected item graphs")
        .purpose("Verify each Order and its persisted line values").execute_for_list(context))
    result = []
    for order in orders:
        require(len(order.order_item_list()) <= 100, "Graph exceeded item limit")
        view = E.customer_order(order)
        items = []
        for item in order.order_item_list():
            value = E.order_item(item)
            items.append({"sku": value.sku_code().eval(), "productName": value.product_name().eval(),
                          "quantity": value.quantity().eval(), "unitPriceMinor": value.unit_price_minor().eval(),
                          "lineTotalMinor": value.line_total_minor().eval(), "version": value.version().eval()})
        result.append({"orderNumber": view.order_number().eval(), "totalMinor": view.total_minor().eval(),
                       "note": view.order_note().eval(), "version": view.version().eval(), "items": items})
    return result


async def seed(context, fixture):
    roots = await (Q.commerce_platforms_minimal().limit(2)
        .comment("Load the initialized commerce root")
        .purpose("Associate synthetic Orders with this learning application").execute_for_list(context))
    require(len(roots) == 1, "Exactly one initialized root is required")
    for data in fixture["orders"]:
        order = await (Q.customer_orders().comment("Initialize one synthetic Order")
            .purpose("Create the reproducible Order fixture graph").new_entity(context))
        order.update_commerce_platform(roots[0])
        order.update_order_status_to_draft()
        order.update_order_number(data["order_number"])
        order.update_buyer_reference(data["buyer_reference"])
        order.update_currency_code(data["currency_code"])
        order.update_total_minor(data["total_minor"])
        order.update_order_note(data["order_note"])
        for line in data["items"]:
            child = await (Q.order_items().comment("Initialize an item in the fixture Order")
                .purpose("Compose the Order graph before its single audited save").new_entity(context))
            child.update_customer_order(order)
            child.update_sku_code(line["sku_code"])
            child.update_product_name(line["product_name"])
            child.update_quantity(line["quantity"])
            child.update_unit_price_minor(line["unit_price_minor"])
            child.update_line_total_minor(line["line_total_minor"])
            order.order_item_list().append(child)
        await order.audit_as("Create the synthetic Order and its complete item graph").save(context)


def validate_quantity(quantity, limits):
    if type(quantity) is not int or not 1 <= quantity <= limits["maxQuantity"]:
        raise InvalidQuantity("Quantity must be an integer in the configured application range")


def prepare_edit(order, quantity, fixture):
    limits = fixture["limits"]
    validate_quantity(quantity, limits)
    require(E.customer_order(order).order_status_id().eval() == 1001, "Only DRAFT is editable")
    require(E.customer_order(order).currency_code().eval() == "USD", "Money uses integer USD cents")
    items = order.order_item_list()
    require(len(items) <= limits["maxItems"], "Never total a truncated child preview")
    matches = [item for item in items if E.order_item(item).sku_code().eval() == "SKU-NOTEBOOK"]
    require(len(matches) == 1, "Exactly one target SKU is required")
    changed, total = matches[0], 0
    for item in items:
        expression = E.order_item(item)
        price, units = expression.unit_price_minor().eval(), expression.quantity().eval()
        require(type(price) is int and 0 <= price <= limits["maxUnitPriceMinor"], "Invalid price")
        validate_quantity(units, limits)
        require(expression.line_total_minor().eval() == price * units, "Stored line arithmetic disagrees")
        total += price * (quantity if item is changed else units)
    require(total <= limits["maxTotalMinor"], "Order total exceeded application range")
    changed.update_quantity(quantity)
    changed.update_line_total_minor(quantity * E.order_item(changed).unit_price_minor().eval())
    order.update_total_minor(total)
    return changed


async def edit_order(context, quantity, fixture):
    order = await load_order(context)
    prepare_edit(order, quantity, fixture)
    await order.audit_as("Correct Notebook quantity and recompute the complete Order total").save(context)


def safe_mutations(context):
    # Exact Debug Assist shape; parameters/debug SQL remain inside the trusted boundary.
    return [{"sql": entry.sql, "affectedRows": entry.affected_rows,
             "parameterCount": len(entry.params), "traceChain": [str(n) for n in entry.trace_chain],
             "tracePath": [str(n) for n in entry.trace_path]}
            for entry in context.sql_logs() if entry.affected_rows is not None]


def updates(evidence, table, affected):
    return [i for i, entry in enumerate(evidence)
            if re.search(r'UPDATE\s+["`]?'+table+r'["`]?\b', entry["sql"], re.I)
            and "version" in entry["sql"].lower() and entry["affectedRows"] == affected]


async def conflict_probe(context, audit, fixture, child=False):
    stale = await load_order(context)
    if child:
        winner_order = await load_order(context)
        winner = next(item for item in winner_order.order_item_list() if E.order_item(item).sku_code().eval() == "SKU-NOTEBOOK")
        winner.update_product_name("Notebook (concurrent winner)")
        await winner.audit_as("Preserve an independently committed item winner").save(context)
        prepare_edit(stale, 3, fixture)
    else:
        winner = await load_order(context)
        winner.update_order_note("Reviewed winner")
        await winner.audit_as("Commit the independently reviewed Order note first").save(context)
        stale.update_order_note("Stale request must not persist")
    before = audit.count
    context.enable_mutation_sql_log()
    try:
        await stale.audit_as("Attempt the independently loaded stale Order graph").save(context)
    except Exception as error:
        evidence = safe_mutations(context)
        table = "order_item_data" if child else "customer_order_data"
        zero = updates(evidence, table, 0)
        require(len(zero) == 1, "Require one actual version-guarded zero-row UPDATE, not a generic exception: "+str(error))
        if child:
            first = updates(evidence, "customer_order_data", 1)
            require(len(first) == 1 and first[0] < zero[0], "Order UPDATE must succeed before the stale child, then roll back")
        require(audit.count == before, "A rolled-back graph must emit no committed audits")
        return {"rejected": True, "nativeErrorType": type(error).__name__, "nativeError": str(error),
                "zeroRowVersionGuardObserved": True, "mutationEvidence": evidence, "committedAuditsFromFailedGraph": 0}
    raise RuntimeError("Stale graph was incorrectly accepted")


async def missing_note(context):
    row = await (Q.customer_orders_minimal().select_order_number().with_order_number_is("ORD-2026-1001").limit(2)
        .comment("Deliberately omit Order note from this projection")
        .purpose("Distinguish NotLoaded from a selected SQL NULL").execute_for_one(context))
    require(row is not None, "Projection requires the saved Order")
    expression = E.customer_order(row).order_note()
    errors = []
    for operation in (expression.eval, lambda: expression.or_if_null("No note")):
        try:
            operation()
        except Exception as error:
            require(type(error).__name__ == "TeaQLNotLoadedError", "Reject only the actual NotLoaded diagnostic")
            wire = error.to_wire()
            require("order_note" in json.dumps(wire), "NotLoaded must identify the missing canonical field")
            errors.append({"type": type(error).__name__, "wire": wire})
        else:
            raise RuntimeError("Missing note was incorrectly treated as NULL")
    return errors


async def run(options):
    fixture = json.loads(options.fixture.read_text())
    context, service, audit = create_context(options.database)
    telemetry = context.runtime_telemetry()
    try:
        await context.ensure_schema()
        seeds = audit.count
        await context.ensure_schema()
        require(audit.count == seeds, "Repeated readiness duplicated seed writes")
        value = None
        if options.phase == "seed":
            await seed(context, fixture)
        elif options.phase in ("draft-graph", "restart-readback", "bootstrap"):
            pass
        elif options.phase in ("note-value", "note-null", "note-empty"):
            number = {"note-value":"ORD-2026-1001", "note-null":"ORD-2026-1002", "note-empty":"ORD-2026-1003"}[options.phase]
            order = await (Q.customer_orders_minimal().select_order_note().with_order_number_is(number).limit(2)
                .comment("Select the nullable note for one saved Order")
                .purpose("Verify value, SQL NULL and empty text separately").execute_for_one(context))
            require(order is not None, "The note control requires its Order")
            expression = E.customer_order(order).order_note()
            value = {"value":expression.eval(), "fallback":expression.or_if_null("No note")}
        elif options.phase == "note-not-loaded":
            value = await missing_note(context)
        elif options.phase == "invalid-quantity":
            value = []
            for quantity in (0, -1, 1.5, 101, True):
                try:
                    await edit_order(context, quantity, fixture)
                except InvalidQuantity:
                    value.append({"quantity":quantity,"rejected":True})
                else:
                    raise RuntimeError("Invalid quantity accepted")
        elif options.phase == "draft-edit":
            await edit_order(context, 3, fixture)
        elif options.phase in ("stale-order", "rollback-probe"):
            value = await conflict_probe(context, audit, fixture, child=options.phase=="rollback-probe")
        else:
            raise ValueError("Unknown operation")
        result = {"status":"PASS","phase":options.phase,"value":value,"graph":await graph(context),
                  "seedAudits":seeds,"committedAudits":audit.count,"repeatSeedAudits":0}
    finally:
        await service.close()
        await asyncio.to_thread(telemetry.shutdown)
    print("ORDER_RESULT "+json.dumps(result,sort_keys=True))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--fixture",type=Path,default=Path(__file__).with_name("fixture.json"))
    parser.add_argument("--phase",required=True)
    asyncio.run(run(parser.parse_args()))
