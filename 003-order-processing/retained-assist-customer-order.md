<!-- ephemeral -->

# Python Assist — List page `Customer Order`

Use the exact generated entry point and APIs below. The result is a typed SmartList
with exact filtered `total_count`; generated client code cannot override the
runtime's fixed 10,000-row materialization ceiling.

```python
from Q import Q
from models.customer_order import CustomerOrder
from teaql.core.list import SmartList

async def list_active_customer_order_page(
    context, offset: int, limit: int
) -> SmartList[CustomerOrder]:
    if offset < 0 or limit < 1 or limit > 10000:
        raise ValueError("invalid page bounds")
    return await (
        Q.customer_orders_minimal()
        .select_order_number()
        .select_buyer_reference()
        .select_currency_code()
        .select_total_minor()
        .select_order_note()
        .select_create_time()
        .select_update_time()
        .select_commerce_platform_with(Q.commerce_platforms_minimal())
        .select_order_status_with(Q.order_statuses_minimal())
        .select_order_item_list()
        .with_order_status_is_draft()
        .order_by_id_ascending()
        .offset(offset).limit(limit).count()
        .comment("what: list the active Customer Order page")
        .purpose("why: serve the authorized Customer Order directory")
        .execute_for_list(context)
    )
```

Compile and execute this source unchanged. Rows and count share the exact
generated and trusted-policy filters. Count excludes projection, relations,
ordering, offset, and limit. Reject negative offsets, limits outside
`1...10000`, unknown filters/sorts, missing intent, raw query dictionaries, and
every generated-client attempt to call `hard_limit`.

## Bounded scalar stream

The iterator yields typed entities, not chunks. A minimal request loads identity
and version only, not business fields or relation details. Use `aclosing` so an
early return or exception also releases the cursor. Consume/close it before
writing on the same provider connection.

```python
from contextlib import aclosing
from Q import Q

async def stream_customer_order_ids(context) -> list[int]:
    request = (Q.customer_orders_minimal().order_by_id_ascending().limit(100)
               .comment("Stream bounded Customer Order identities")
               .purpose("Process a small authorized batch"))
    ids = []
    async with aclosing(request.execute_for_stream(context, chunk_size=32)) as rows:
        async for row in rows:
            ids.append(row.id)
    return ids
```

## Retained-ID pages

Retain the complete ordered matching ID set for random page jumps when it fits
an explicit capacity. Install an application-owned store in trusted setup and
reuse that context/provider/store through the sequence:

```python
from teaql.runtime.context import InMemoryIdSetStore


def install_customer_order_id_store(context, trusted_actor, store=None):
    if not isinstance(trusted_actor, str) or not trusted_actor.strip():
        raise ValueError("a trusted actor is required")
    context.with_user_identifier(trusted_actor)
    if store is None:
        store = InMemoryIdSetStore(max_entries=16, max_bytes=1048576)
    context.set_id_set_store(store)
    return store


async def retained_customer_order_page(
    context, offset, limit, namespace, ttl_seconds, max_ids
):
    if (type(offset) is not int or offset < 0 or type(limit) is not int
            or not 1 <= limit <= 10000):
        raise ValueError("invalid retained page bounds")
    if (not isinstance(namespace, str) or not namespace.strip()
            or type(ttl_seconds) is not int or ttl_seconds <= 0
            or type(max_ids) is not int or max_ids <= 0):
        raise ValueError("invalid retained page configuration")
    page = await (Q.customer_orders_minimal().order_by_id_ascending()
        .offset(offset).limit(limit)
        .optimize_pagination_with_id_set_config(namespace, ttl_seconds, max_ids)
        .count()
        .comment("Read a bounded Customer Order page from its retained identities")
        .purpose("Browse the same matching ID set with explicit state lifetime")
        .execute_for_list(context))
    return page, context.id_set_plan(), context.id_set_count()
```

Configure business predicates, projection and stable ordering from the used-field
Assist before purpose. Keep an ID tie-breaker. The example's store holds at most
16 sets/1 MiB of ID arrays; `max_ids` limits identities per matching set, not
page size. `ttl_seconds` is a positive lifetime in seconds. Store methods are
synchronous: `get(query_key)`, `put(retained)` and `invalidate(query_key)`.
`put` receives a runtime RetainedIdSet with `query_key`, an `ids` array and
`expires_at` (Unix seconds). `get` returns that entry or None and removes expired
entries. Log a digest of a key when observing it, rather than exposing raw scope.
An observing adapter must delegate to the real store; do not replace native SQL
with a precomputed application list.

Read `id_set_count()` as `(count, accuracy)`, separately from `page.total_count`.
`ID_SET_BUILD` / `ID_SET_HIT` with `EXACT` describes retained membership. A capacity
fallback reports a `LOWER_BOUND` sentinel count, not an exact live matching total;
an explicitly requested provider COUNT can supply that separate total. Inspect
the selected runtime's actual post-request observation and retain failures rather
than inferring success from these labels. Unsupported shapes/store failures fall
back to the bounded provider path and need their own execution evidence.

This is not a row-value snapshot: later fetches can observe updated values and
retained IDs need not include later inserts. An expired or invalidated set builds
again. Memory stores do not persist across process/provider lifetimes. Cache keys
bind namespace, provider identity, trusted user, request-policy identity, active
root and normalized query. Namespaces are not authorization; actor/root/policy
state comes from trusted application assembly, never a JSON filter. Do not infer
tenant access enforcement or cross-process/distributed reuse from a cache hit.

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

Capability: `list-page`.

- Validate offset, page size, filters, deep paths, IN-list size, and sort against
  explicit allow-lists. Reject invalid input instead of widening the query.
- Use a stable unique ordering and retain the runtime hard limit. Continuous-page
  optimization is opt-in, browsing-only, local runtime policy and cannot cross TFP.
- Run count only when explicitly requested; otherwise use the returned list length.
