<!-- ephemeral -->

# Python Assist — Query `Customer Order`

Use the exact generated `Q.customer_orders_minimal()` entry
point. Trusted runtime and policy state comes only from the context.

```python
from Q import Q
from models.customer_order import CustomerOrder
from teaql.core.list import SmartList


async def query_customer_order_by_id(context, entity_id: int) -> SmartList[CustomerOrder]:
    return await (
        Q.customer_orders_minimal()
        .with_id_is(entity_id)
        .order_by_id_ascending()
        .limit(20)
        .comment("what: load the requested Customer Order row")
        .purpose("why: serve the authorized Customer Order view")
        .execute_for_list(context)
    )
```

Compile and execute this source unchanged. Use only generated projection,
predicate, ordering, and relation-selection APIs. Missing or blank intent,
unknown fields, unbounded reads, and trusted-context inputs must fail. Use generated
relation loading rather than handwritten child-query loops; never guess a plural.

## Result shapes

After configuring a bounded request with non-empty comment and purpose, pass
exactly one context to the selected execution method:

| Operation | Result |
| --- | --- |
| execute_for_list(context) | Typed entity SmartList, with facets and total_count |
| execute_for_one(context) | One typed entity or None |
| execute_for_rows(context) | Raw row dictionaries; selected aggregate aliases remain keys, including None |
| execute_for_result(context) | Native query result with rows, facets and provider metadata |

For raw aggregates, test alias presence separately from its nullable value.
Do not replace a selected null SUM with zero unless the caller explicitly
requests a fallback. An entity document is not a query-result envelope.

## Raw grouped analytics

A minimal entity request initially selects ID/version. Those are ordinary
columns, not identities of a group. Before executing grouped raw rows, configure
the generated group and aggregate methods from used-field Assist, then prepare
the projection before purpose:

```python
def prepare_customer_orders_aggregate(request):
    if not request.query.group_by_items or not request.query.aggregates:
        raise ValueError("configure a group and aggregates before projection setup")
    request.query.projection.clear()
    return request
```

This uses the Python runtime SelectQuery protocol; it changes only the plain
projection on the application-owned request, never generated library files.
Filters, group keys, named aggregate aliases, bounds and intent are preserved.
Use the returned request's bounded `execute_for_rows(context)` terminal after
comment and purpose. Do not hydrate aggregate rows as entity objects.

The native row dictionaries include canonical group keys and requested aliases.
For a plain `group_by_...()` the key is the canonical field. A `group_by_..._as`
alias is additional; it does not remove that canonical group key. Use plain
grouping when a second name is unnecessary. Check the actual native key set,
selected-null versus missing alias, and zero values independently. Do not ignore
arbitrary entity ID/version columns in grouped SQL or treat them as group IDs.

## Facet results

Configure a Facet target request with `count_as(alias)` to expose its outer
membership count, then pass it to the field-specific `facet_by_..._as` API.
Read `result.facet(name)` (or `result.facets[name]`); every Facet is a SmartList
and can contain nested Facets. Missing count aliases are not zero.
`include_all_facets=True` includes target candidates with zero membership.
Counts use the full active filter, not the visible page's offset or limit.

After selecting `order_item_list`, read `entity.order_item_list()` to preserve
the loaded child SmartList and its Facets. Use generated E for loaded traversal.


## Field-specific Query Assist

Use the canonical KSML field name from this list. Do not substitute a language member name, JSON name, or database column.

| KSML field | Type | Field help |
| --- | --- | --- |
| `id` | `id` | `python-assist-query/customer_order.id` |
| `commerce_platform` | `relation<commerce_platform>` | `python-assist-query/customer_order.commerce_platform` |
| `order_status` | `relation<order_status>` | `python-assist-query/customer_order.order_status` |
| `order_number` | `string` | `python-assist-query/customer_order.order_number` |
| `buyer_reference` | `string` | `python-assist-query/customer_order.buyer_reference` |
| `currency_code` | `string` | `python-assist-query/customer_order.currency_code` |
| `total_minor` | `integer` | `python-assist-query/customer_order.total_minor` |
| `order_note` | `string` | `python-assist-query/customer_order.order_note` |
| `create_time` | `createTime` | `python-assist-query/customer_order.create_time` |
| `update_time` | `updateTime` | `python-assist-query/customer_order.update_time` |
| `version` | `version` | `python-assist-query/customer_order.version` |

Generated reverse relations are derived from referencing KSML fields. Use their exact generated location for relation selection and access:

| Generated reverse relation | Child entity | Field help |
| --- | --- | --- |
| `order_item_list` | `order_item` | `python-assist-query/customer_order.order_item_list` |


---

## TeaQL seven-language assist contract

Apply the verified Rust semantic ceiling while using only the exact PYTHON generated and
runtime APIs. Discover APIs through the generated application AGENTS.md and progressive
model-aware Assist. Do not inspect generated domain-library source.

- Do not create plurals by appending `s` or `es`; use the centralized generated plural.
- Human and non-human entities use different generated predicate vocabularies. Preserve
  forms such as “who are active” and “whose email is”; never infer them from English.
- Configure filters, projection, paging, and other query options before `purpose(...)`.
  Comment may appear anywhere in the chain. Purpose enters the executable stage; execution
  requires both values, but comment does not have to immediately precede purpose.
- Every execute/list/stream and every save accepts exactly one context argument:
  `UserContext`. Name that argument `context`, never `runtime`; data services and global
  policy are injected when the context is built. Reserve `runtime` for process-level
  runtime ownership, provider/pool setup, and module assembly.
- Tenant, merchant, identity, permissions, request policy, purpose policy, hard limit,
  and continuous-page cursor policy come only from trusted context, never dynamic JSON or TFP.
- If the required operation is absent after current entity/action and required field
  Assist, stop that path and report MISSING_ASSIST. Do not guess an API or search the
  generated library as a fallback.
- Create each application-owned source file once. After its first compile attempt,
  repair only the smallest block identified by the exact compiler or test diagnostic.
  Preserve unrelated code; do not rewrite the complete file as an error-recovery loop.
- Before a repair that would replace more than 25% of an existing application file,
  stop and report LARGE_REWRITE_REQUEST with the file, exact diagnostic, reason, and
  estimated scope. Initial creation and model-driven regeneration are not repairs.

Capability: `query`.

- Use generated projection, relation, predicate, sort, and aggregate APIs; never
  concatenate application SQL or silently ignore an unsupported filter.
- Rows, record count, facets, and aggregates must share the same active filter.
- Add negative tests for missing purpose/comment and forbidden dynamic fields.

### Optional per-parent Top-N optimization

- Configure `top_n_probe_parent_threshold(threshold)` on the nested child request before its intent/execution
  stage. Use the field-specific relation Assist for the exact generated selector.
- Give the child a per-parent limit and deterministic ordering with an ID tie-breaker;
  bound the parent query separately. A single-parent detail query is not batch Top-N.
- Server providers default to a window query (`threshold = 0`). A positive threshold
  permits bounded probes only when the already-loaded parent count is at or below it;
  above it, use the window plan. SQLite uses its internal AlwaysProbe policy by default.
- Measure before opting in. Do not infer a threshold from table size or execute COUNT
  or statistics queries to choose a plan. Keep an index on foreign key + sort + ID.
- Inspect selected-plan, parent-count, per-parent-limit and probe-count telemetry.
  Runtime-managed probes are not application-owned N+1 loops; neither strategy changes
  authorization, loaded-state semantics or the required comment/purpose.
