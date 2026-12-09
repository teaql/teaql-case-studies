# Write Assist for `customer_order`

<!-- ephemeral -->

Prepare the changes required by the business operation, then persist them through the generated audited save API. For one mutation graph, prepare all changes and save the audited root once with the same UserContext.

## Prepare a new entity

Use the exact generated `Q.customer_orders()` entry point. Trusted actor,
tenant, policy, provider, initialization, and audit infrastructure belong to
`UserContext`, never to business input.

```python
from Q import Q


async def create_customer_order(
    commerce_platform,
    order_status,
    order_number,
    buyer_reference,
    currency_code,
    total_minor,
    order_note,
    context,
):
    entity = await (
        Q.customer_orders()
        .comment("what: initialize Customer Order")
        .purpose("why: create Customer Order")
        .new_entity(context)
    )

    entity.update_commerce_platform(commerce_platform)
    entity.update_order_status(order_status)
    entity.update_order_number(order_number)
    entity.update_buyer_reference(buyer_reference)
    entity.update_currency_code(currency_code)
    entity.update_total_minor(total_minor)
    entity.update_order_note(order_note)

    await entity.audit_as(
        "Create Customer Order for the requested business operation"
    ).save(context)
    return entity
```

Only the generated updater methods above are writable. Constant candidates,
when present, use these exact allow-listed public methods:
- `update_order_status_to_draft()`
- `update_order_status_to_confirmed()`
- `update_order_status_to_cancelled()`


Creation awaits the Context-selected ID allocator before any initializer runs.
A returned entity has a positive identity and an independent mutation ledger.
Never call an entity constructor directly or use JSON hydration to create one.
Allocation failures propagate without fallback. Saving persists the reserved ID;
it does not allocate a replacement.

Compile and execute the source unchanged. Verify persistence and query-back.
Missing/blank intent, missing/blank audit reason, unknown fields, and attempted
trusted-context overrides must fail. Do not edit generated sources.
## Compose a graph before one audited save

Creation awaits the context-selected allocator and returns a nonzero ID before
any save. Allocation errors propagate; do not retry with another allocator.
Create children through their generated `await Q...new_entity(context)`, populate their
required fields using the child’s Write Assist, then append them to these exact lists:

- `entity.order_item_list().append(child)` — generated `OrderItem` child; use `python-assist-write/order_item`


For a branch-local reason call `child.audit_as("non-blank local reason")` before
appending. An unannotated child inherits its parent's lineage. Save the composed
root once with `entity.audit_as("root reason").save(context)`. Do not separately
save children or override their comments with the root's comment. Deletion is
`child.mark_for_deletion()` followed by saving the composed root.

## Load and edit an existing entity

Load the current generated entity so its stored ID and original version
participate in optimistic locking. Never reconstruct it from untrusted JSON.

An entity update is not a partial DTO patch. Load every scalar field before
modification so checker rules can validate the complete business state. Never
use the `_minimal()` request or a reduced projection for an entity that will be saved.

```python
from Q import Q

async def update_customer_order(
        context,
        entity_id,
        order_number,
        buyer_reference,
        currency_code,
        total_minor,
        order_note,
        throw_if_missing=False):
    entity = await (Q.customer_orders()
        .with_id_is(entity_id)

        .comment("what: load current Customer Order for update")
        .purpose("why: preserve original version for optimistic locking")
        .execute_for_one(context))
    if entity is None:
        if throw_if_missing:
            raise LookupError("Customer Order not found: " + str(entity_id))
        return None

    entity.update_order_number(order_number)
    entity.update_buyer_reference(buyer_reference)
    entity.update_currency_code(currency_code)
    entity.update_total_minor(total_minor)
    entity.update_order_note(order_note)

    await entity.audit_as(
        "Update Customer Order for the requested business operation").save(context)
    return entity
```

Compile and execute this source unchanged. Prove persistence and query-back, a
conflict from an independently loaded stale copy, None and throwing not-found
behavior, missing/blank audit rejection, and failure for unknown or trusted
fields. Constant and relation changes require an explicitly selected generated
method; do not guess one.
## Transaction outcomes and completion delivery

For a provider supporting explicit transactions, save through the callback's
transaction-bound context. The application still owns the loaded entity,
validated business edit and audit reason. Classify native completion failures
before deciding what work may be repeated:

```python
from teaql.runtime import GraphCommittedError, TransactionOutcomeUnknown


async def save_customer_order_in_transaction(context, entity, audit_reason):
    async def work(transaction_context):
        return await entity.audit_as(audit_reason).save(transaction_context)
    return await context.transaction(work)


def classify_customer_order_save_failure(error):
    if isinstance(error, GraphCommittedError):
        return "committed_delivery_failed"
    if isinstance(error, TransactionOutcomeUnknown):
        return "unknown_reload"
    return "operation_failed_verify_rollback"
```

A normal failure is not a universal retry signal. For a confirmed rollback,
verify stored rows/versions through an independent context and verify which
prepared edits remain on the original objects before retrying validated intent.
Do not treat a generic provider exception as proof that nothing committed.

`TransactionOutcomeUnknown` means the provider did not confirm the outcome.
Affected entity ledgers are fenced: do not reuse them for saving. Reload and
reconcile current state before deciding whether the business intent still needs
to run. An uncertain acknowledgement can accompany either committed or rolled
back data. Never retry the mutation automatically based only on this error.

`GraphCommittedError.committed` is true: the database commit succeeded, but
completion delivery or cleanup failed. Its `failures` tuple retains the actual
failures. Do not replay the business mutation. Handle the failed completion
separately under the application's delivery policy. An in-process App Audit
Sink callback is not a durable Outbox and does not promise delivery after exit.

Verify the selected runtime/provider with real transactions. If acknowledgement
loss or rollback failure is injected in a test adapter, label the injection and
separate the real database outcome from the runtime's safe unknown-outcome
classification. This recipe does not qualify other providers or runtimes.

## Mark an entity for soft deletion

Load the current row and its original optimistic version. Delete is audited,
version-aware soft deletion; never reconstruct an entity from client-supplied
ID/version or issue physical-delete SQL.

```python
from Q import Q

async def delete_customer_order(context, entity_id) -> bool:
    entity = await (Q.customer_orders()
        .with_id_is(entity_id)

        .comment("what: load current Customer Order for deletion")
        .purpose("why: preserve original version for optimistic locking")
        .execute_for_one(context))
    if entity is None:
        return False

    await (entity.mark_for_deletion()
        .audit_as("Delete Customer Order for the requested business operation")
        .save(context))
    return True
```

Compile the source unchanged. Prove retained negative-version persistence,
normal-query hiding, `deleted_rows_only()` visibility, stale-copy rejection,
not-found false, audit enforcement, and absence of physical-delete APIs.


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

Capability: `write`.

- Allow-list writable modeled fields. Create new entities through the generated
  API. For edits and deletions, load the policy-scoped current entity and retain
  its original version for optimistic locking.
- Mark an entity for soft deletion, then use audited save with the same UserContext.
  Do not invent a physical-delete API. Every write requires a non-empty audit reason.
  For a composed graph use one audited root save through the supported graph API.
  Return the native save result.
- Test missing audit and stale versions as explicit failures. Confirm that a
  failed graph save leaves the entire graph unchanged.

### Multiple audited saves in one transaction

- For a business operation spanning several saves, use `await context.transaction(work)` with a runtime and
  provider that expose this API. Keep each business method’s UserContext argument and
  pass the callback’s transaction-bound Context to every query and save.
- Each save retains its audit reason. The runtime commits once at the end and rolls
  back the whole transaction when a save fails, even if the callback catches the failure.
- Test a failure after the first write. Read both entities through an independent
  Context to confirm the original rows and versions, and verify no committed audit.
